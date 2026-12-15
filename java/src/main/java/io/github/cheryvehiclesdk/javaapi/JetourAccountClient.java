package io.github.cheryvehiclesdk.javaapi;

import org.json.JSONObject;

/** Uses the current Jetour app login profile. The client language does not change the wire profile. */
public final class JetourAccountClient {
    private final io.github.cheryvehiclesdk.internal.JetourAccountClient core;
    public JetourAccountClient(String stableDeviceId) { this(stableDeviceId, SdkOptions.builder().build()); }
    public JetourAccountClient(String stableDeviceId, SdkOptions options) {
        core = Bridge.call(() -> new io.github.cheryvehiclesdk.internal.JetourAccountClient(
                stableDeviceId, Bridge.transport(options), options.timeoutMillis, "app"));
    }
    public void sendSMS(String phone) { sendSMS(phone, null); }
    public void sendSMS(String phone, JSONObject manualVerification) { Bridge.run(() -> core.sendSMS(phone, manualVerification)); }
    public JetourSession login(String phone, String password) { return login(phone, password, null); }
    public JetourSession login(String phone, String password, JSONObject manualVerification) {
        return Bridge.call(() -> JetourSession.fromJson(core.login(phone, password, manualVerification).toString()));
    }
    public JetourSession loginSMS(String phone, String code) { return loginSMS(phone, code, null); }
    public JetourSession loginSMS(String phone, String code, JSONObject manualVerification) {
        return Bridge.call(() -> JetourSession.fromJson(core.loginSMS(phone, code, manualVerification).toString()));
    }
    @Override public String toString() { return "JetourAccountClient(<redacted>)"; }
}
