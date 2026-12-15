package io.github.cheryvehiclesdk.javaapi;

/** Credential-bearing Zhiyun snapshot. */
public final class ZhiyunSession {
    private final String json;
    private ZhiyunSession(String value) { json = value; }
    public static ZhiyunSession withDeviceId(String stableDeviceId) {
        return new ZhiyunSession(new io.github.cheryvehiclesdk.internal.ZhiyunSession(stableDeviceId, "").toJson());
    }
    public static ZhiyunSession fromJson(String value) {
        return Bridge.call(() -> fromCore(io.github.cheryvehiclesdk.internal.ZhiyunSession.Companion.fromJson(value)));
    }
    public String toJson() { return json; }
    io.github.cheryvehiclesdk.internal.ZhiyunSession core() {
        return io.github.cheryvehiclesdk.internal.ZhiyunSession.Companion.fromJson(json);
    }
    static ZhiyunSession fromCore(io.github.cheryvehiclesdk.internal.ZhiyunSession value) { return new ZhiyunSession(value.toJson()); }
    @Override public String toString() { return "ZhiyunSession(<redacted>)"; }
}
