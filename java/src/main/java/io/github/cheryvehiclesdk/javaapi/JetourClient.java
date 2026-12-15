package io.github.cheryvehiclesdk.javaapi;

import java.time.Duration;
import java.util.List;
import org.json.JSONObject;

/** Jetour cloud client. NTSP and STSP methods preserve their existing protocol boundaries. */
public final class JetourClient implements AutoCloseable {
    private final io.github.cheryvehiclesdk.internal.JetourSTSPClient core;
    private final BeforeSubmit beforeSubmit;
    public JetourClient(String sdkToken, String stableDeviceId) { this(sdkToken, stableDeviceId, SdkOptions.builder().build()); }
    public JetourClient(String sdkToken, String stableDeviceId, SdkOptions options) {
        this(sdkToken, stableDeviceId, "", options);
    }
    private JetourClient(String sdkToken, String stableDeviceId, String pcodeToken, SdkOptions options) {
        core = Bridge.call(() -> new io.github.cheryvehiclesdk.internal.JetourSTSPClient(
                options.config.core, sdkToken, stableDeviceId, Bridge.transport(options), options.timeoutMillis, pcodeToken));
        beforeSubmit = options.beforeSubmit;
    }
    public static JetourClient fromSession(JetourSession session) { return fromSession(session, SdkOptions.builder().build()); }
    public static JetourClient fromSession(JetourSession session, SdkOptions options) {
        return Bridge.call(() -> {
            JSONObject value = session.core();
            return new JetourClient(value.getString("sdk_token"), value.getString("device_id"), value.optString("pwd_token", ""), options);
        });
    }
    private CommandTicket ticket(Bridge.Call<io.github.cheryvehiclesdk.internal.CommandTicket> action) {
        return Bridge.call(() -> CommandTicket.fromCore(action.run()));
    }
    public JSONObject sdkAuth() { return Bridge.call(core::sdkAuth); }
    public List<JSONObject> vehicles() { return Bridge.call(core::vehicles); }
    public void updateCredentials(String sdkToken, String stableDeviceId) { Bridge.run(() -> core.updateCredentials(sdkToken, stableDeviceId)); }
    public JSONObject state(String vin) { return state(vin, null); }
    public JSONObject state(String vin, Boolean ev) { return Bridge.call(() -> core.state(vin, ev)); }
    public JSONObject permissions(String vin) { return Bridge.call(() -> core.permissions(vin)); }
    public JSONObject scenes(String vin) { return Bridge.call(() -> core.scenes(vin)); }
    public void setControlCredential(String opaquePcodeToken) { Bridge.run(() -> core.setControlCredential(opaquePcodeToken)); }
    public void setNTSPControlCredential(String opaqueToken, Duration lifetime) {
        Bridge.run(() -> core.setNTSPControlCredential(opaqueToken, lifetime.toMillis()));
    }
    public JSONObject verifyNTSPControlPassword(String vin, String password) {
        return Bridge.call(() -> core.verifyNTSPControlPassword(vin, password));
    }
    public CommandTicket submitNTSPControl(String vin, String action) {
        return ticket(() -> core.submitNTSPControl(vin, action, Bridge.callback(beforeSubmit)));
    }
    public CommandTicket submitNTSPCommand(String vin, String action, JSONObject parameters) {
        return ticket(() -> core.submitNTSPCommand(vin, action, parameters, Bridge.callback(beforeSubmit)));
    }
    public ControlAPI ntspControls() {
        return new ControlAPI((action, parameters, vin, allow) -> {
            if (!allow) throw new IllegalArgumentException("Explicit control opt-in is required");
            return submitNTSPCommand(vin, action, parameters);
        });
    }
    public CommandTicket submitControl(String vin, String action, JSONObject parameters, String modelCode, String pcode) {
        return ticket(() -> core.submitControl(vin, action, parameters, modelCode, pcode, Bridge.callback(beforeSubmit)));
    }
    public CommandTicket submitFeature(String vin, String feature, JSONObject parameters, String modelCode, String pcode) {
        return ticket(() -> core.submitFeature(vin, feature, parameters, modelCode, pcode, Bridge.callback(beforeSubmit)));
    }
    public CommandTicket submitCommand(String vin, JSONObject command, String modelCode, String pcode) {
        return ticket(() -> core.submitCommand(vin, command, modelCode, pcode, "command", Bridge.callback(beforeSubmit)));
    }
    public CommandResult commandResult(CommandTicket ticket) { return Bridge.call(() -> CommandResult.fromCore(core.commandResult(ticket.core()))); }
    public CommandResult waitForCommand(CommandTicket ticket) { return waitForCommand(ticket, Duration.ofSeconds(50), Duration.ofSeconds(3)); }
    public CommandResult waitForCommand(CommandTicket ticket, Duration timeout, Duration interval) {
        return Bridge.call(() -> CommandResult.fromCore(core.waitForCommand(ticket.core(), timeout.toMillis(), interval.toMillis())));
    }
    @Override public void close() { Bridge.run(core::close); }
    @Override public String toString() { return "JetourClient(<redacted>)"; }
}
