package io.github.cheryvehiclesdk.javaapi;

import org.json.JSONObject;

/** Credential-bearing snapshot. Encrypt toJson() output in application-owned storage. */
public final class Session {
    private final String json;
    private Session(String text) { json = text; }
    public static Session fromJson(String text) {
        return Bridge.call(() -> {
            JSONObject value = new JSONObject(text);
            if (value.getInt("version") != 1) throw new IllegalArgumentException("Unsupported session version");
            return fromCore(io.github.cheryvehiclesdk.internal.Session.Companion.fromJson(value.toString()));
        });
    }
    public static Session withDeviceId(String deviceId) {
        return fromCore(new io.github.cheryvehiclesdk.internal.Session("", deviceId, new JSONObject(), new JSONObject()));
    }
    public String toJson() { return json; }
    io.github.cheryvehiclesdk.internal.Session core() {
        return io.github.cheryvehiclesdk.internal.Session.Companion.fromJson(json);
    }
    static Session fromCore(io.github.cheryvehiclesdk.internal.Session value) { return new Session(value.toJson()); }
    @Override public String toString() { return "Session(<redacted>)"; }
}
