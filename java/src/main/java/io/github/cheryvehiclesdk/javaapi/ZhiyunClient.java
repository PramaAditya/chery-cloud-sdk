package io.github.cheryvehiclesdk.javaapi;

import java.time.Duration;
import org.json.JSONArray;
import org.json.JSONObject;

/** Independent Zhiyun session and outstanding-command handling. */
public final class ZhiyunClient {
    private final io.github.cheryvehiclesdk.internal.ZhiyunClient core;
    public ZhiyunClient(ZhiyunSession session) { this(session, SdkOptions.builder().build()); }
    public ZhiyunClient(ZhiyunSession session, SdkOptions options) {
        if (options.beforeSubmit != null) throw new IllegalArgumentException("Zhiyun uses outstandingTicket/restoreTicket instead of BeforeSubmit");
        io.github.cheryvehiclesdk.internal.HTTPTransport transport = Bridge.transport(options);
        core = Bridge.call(() -> new io.github.cheryvehiclesdk.internal.ZhiyunClient(session.core(),
                (method, url, headers, body, timeout) -> transport.request(method, url, headers, body, Math.min(timeout, options.timeoutMillis))));
    }
    public ZhiyunSession exportSession() { return Bridge.call(() -> ZhiyunSession.fromCore(core.exportSession())); }
    public void sendLoginCode(String phone) { Bridge.run(() -> core.sendLoginCode(phone)); }
    public void sendDeviceCode(String phone) { Bridge.run(() -> core.sendDeviceCode(phone)); }
    public void verifyDevice(String phone, String code) { Bridge.run(() -> core.verifyDevice(phone, code)); }
    public void login(String phone, String code) { Bridge.run(() -> core.login(phone, code)); }
    public JSONArray vehicles() { return Bridge.call(core::vehicles); }
    public JSONObject state(String vin) { return Bridge.call(() -> core.vehicleState(vin)); }
    public JSONObject normalizedState(String vin) {
        return Bridge.call(() -> io.github.cheryvehiclesdk.internal.ZhiyunResponsesKt.normalizedVehicleState(core, vin));
    }
    public JSONObject permissions(String vin) { return Bridge.call(() -> core.permissions(vin)); }
    public JSONObject tripRecords(String vin) { return tripRecords(vin, ""); }
    public JSONObject tripRecords(String vin, String searchDateId) { return Bridge.call(() -> core.tripRecords(vin, searchDateId)); }
    public ZhiyunTicket submit(ZhiyunCommand command, String vin, String credentialMode, String pin) {
        return Bridge.call(() -> ZhiyunTicket.fromCore(core.submit(command.core(), vin, credentialMode, pin)));
    }
    public ZhiyunTicket outstandingTicket() {
        return Bridge.call(() -> {
            var value = core.outstandingTicket();
            return value == null ? null : ZhiyunTicket.fromCore(value);
        });
    }
    public void restoreTicket(ZhiyunTicket ticket) { Bridge.run(() -> core.restoreTicket(ticket.core())); }
    /** Call only after the user has physically checked an unresolved operation. */
    public void acknowledgeVehicleChecked() { Bridge.run(core::acknowledgeVehicleChecked); }
    public ZhiyunReceipt commandResult(ZhiyunTicket ticket) { return Bridge.call(() -> ZhiyunReceipt.fromCore(core.receipt(ticket.core()))); }
    public ZhiyunReceipt waitForCommand(ZhiyunTicket ticket) { return waitForCommand(ticket, Duration.ofSeconds(65), Duration.ofSeconds(5)); }
    public ZhiyunReceipt waitForCommand(ZhiyunTicket ticket, Duration timeout, Duration interval) {
        return Bridge.call(() -> ZhiyunReceipt.fromCore(core.waitForReceipt(ticket.core(), timeout.toMillis(), interval.toMillis())));
    }
    @Override public String toString() { return "ZhiyunClient(<redacted>)"; }
}
