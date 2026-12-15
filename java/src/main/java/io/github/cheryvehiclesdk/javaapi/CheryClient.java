package io.github.cheryvehiclesdk.javaapi;

import java.time.Duration;
import java.util.List;
import java.util.Objects;
import org.json.JSONObject;

/** Synchronous Chery/QQ cloud client. Each explicit control call submits once. */
public final class CheryClient implements AutoCloseable {
    private final io.github.cheryvehiclesdk.internal.CheryClient core;
    private volatile boolean closed;

    public CheryClient() { this(SdkOptions.builder().build()); }
    public CheryClient(SdkOptions options) {
        Objects.requireNonNull(options);
        core = Bridge.call(() -> new io.github.cheryvehiclesdk.internal.CheryClient(
                options.config.core, Bridge.transport(options), options.timeoutMillis, Bridge.callback(options.beforeSubmit)));
    }
    private <T> T call(Bridge.Call<T> action) {
        if (closed) throw new IllegalStateException("Client is closed");
        return Bridge.call(action);
    }
    private void run(Bridge.Action action) { call(() -> { action.run(); return null; }); }
    private CommandTicket ticket(Bridge.Call<io.github.cheryvehiclesdk.internal.CommandTicket> action) {
        return call(() -> CommandTicket.fromCore(action.run()));
    }
    public void importSession(Session value) { run(() -> core.importSession(value.core())); }
    public Session exportSession() { return call(() -> Session.fromCore(core.exportSession())); }
    public void clearSession() { run(core::clearSession); }
    public void login(String phone, String password) { run(() -> core.login(phone, password)); }
    public Object sendSmsCode(String phone) { return sendSmsCode(phone, (JSONObject) null); }
    public Object sendSmsCode(String phone, JSONObject manualVerification) { return call(() -> core.sendSmsCode(phone, manualVerification)); }
    public Object sendSmsCodeWithSlider(String phone, SliderSession manualVerification) {
        return call(() -> core.sendSmsCodeWithSlider(phone, manualVerification.core));
    }
    public void loginSms(String phone, String code) { loginSms(phone, code, "Google"); }
    public void loginSms(String phone, String code, String deviceModel) { run(() -> core.loginSms(phone, code, deviceModel)); }
    public void refreshAppToken() { run(core::refreshAppToken); }
    public void refreshSDKToken() { run(core::refreshSDKToken); }
    public List<JSONObject> vehicles() { return call(core::vehicles); }
    public JSONObject state(String vin) { return call(() -> core.state(vin)); }
    public Object permissions(String vin) { return call(() -> core.permissions(vin)); }
    public Object tripRecordState(String vin) { return call(() -> core.tripRecordState(vin)); }
    public Object tripRecords(String vin) { return call(() -> core.tripRecords(vin)); }
    public Object lastTrip(String vin) { return call(() -> core.lastTrip(vin)); }
    public Object lastTripDetail(String vin) { return call(() -> core.lastTripDetail(vin)); }
    public Object query(String path, JSONObject parameters, String vin) { return call(() -> core.query(path, parameters, vin)); }
    public Object queryNtspVehicle(String vin, String path, JSONObject parameters) { return call(() -> core.queryNtspVehicle(vin, path, parameters)); }
    public JSONObject readNtspState(String vin) { return call(() -> core.readNtspState(vin)); }
    public String qqImageChallenge(String phone) { return call(() -> core.qqImageChallenge(phone)); }
    public void sendQQSMS(String phone, String manuallyEnteredImageCode) { run(() -> core.sendQQSMS(phone, manuallyEnteredImageCode)); }
    public void loginQQSMS(String phone, String smsCode) { run(() -> core.loginQQSMS(phone, smsCode)); }
    public List<JSONObject> qqVehicles() { return call(core::qqVehicles); }
    public CommandTicket qqControl(String vin, String action) { return ticket(() -> core.qqControl(vin, action)); }
    public Object qqChargeSchedule(String vin) { return call(() -> core.qqChargeSchedule(vin)); }
    public CommandTicket setQQChargeSchedule(String vin, String start, String end, List<Integer> weekdays,
                                             boolean enabled, boolean planEnabled) {
        return ticket(() -> core.setQQChargeSchedule(vin, start, end, weekdays, enabled, planEnabled));
    }
    public CommandTicket controlQQCharging(String vin, boolean enabled, boolean allowUnverified) {
        return ticket(() -> core.controlQQCharging(vin, enabled, allowUnverified));
    }
    public void setControlCredential(String opaqueCredential) { run(() -> core.setControlCredential(opaqueCredential)); }
    public CommandTicket lock(String vin) { return ticket(() -> core.lock(vin)); }
    public CommandTicket unlock(String vin, boolean allowUnverified) { return ticket(() -> core.unlock(vin, allowUnverified)); }
    public CommandTicket startEngine(int minutes, String vin) { return ticket(() -> core.startEngine(minutes, vin)); }
    public CommandTicket stopEngine(String vin, boolean allowUnverified) { return ticket(() -> core.stopEngine(vin, allowUnverified)); }
    public CommandTicket controlWindows(String mode, String vin) { return ticket(() -> core.controlWindows(mode, vin)); }
    public CommandTicket controlTailgate(String mode, String vin, boolean allowUnverified) {
        return ticket(() -> core.controlTailgate(mode, vin, allowUnverified));
    }
    public CommandTicket submitUnverified(String action, JSONObject parameters, String vin, boolean allowUnverified) {
        return ticket(() -> core.submitUnverified(action, parameters, vin, allowUnverified));
    }
    public ControlAPI controls() { return new ControlAPI(this::submitUnverified); }
    public CommandTicket submitSTSPFeature(String vin, String feature, JSONObject parameters, String modelCode, String pcode) {
        return ticket(() -> core.submitSTSPFeature(vin, feature, parameters, modelCode, pcode));
    }
    public CommandTicket submitSTSPCommand(String vin, JSONObject command, String modelCode, String pcode) {
        return ticket(() -> core.submitSTSPCommand(vin, command, modelCode, pcode));
    }
    public CommandResult commandResult(CommandTicket ticket) {
        return call(() -> CommandResult.fromCore(core.commandResult(ticket.core())));
    }
    public CommandResult waitForCommand(CommandTicket ticket) { return waitForCommand(ticket, Duration.ofSeconds(50), Duration.ofSeconds(3)); }
    public CommandResult waitForCommand(CommandTicket ticket, Duration timeout, Duration interval) {
        return call(() -> CommandResult.fromCore(core.waitForCommand(ticket.core(), timeout.toMillis(), interval.toMillis())));
    }
    @Override public void close() { if (!closed) { core.clearSession(); closed = true; } }
    @Override public String toString() { return "CheryClient(<redacted>)"; }
}
