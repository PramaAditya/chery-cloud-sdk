package io.github.cheryvehiclesdk.javaapi;

import org.json.JSONObject;

/** Host-managed manual verification. The JVM library does not open an Android dialog. */
public final class SliderSession {
    final io.github.cheryvehiclesdk.internal.SliderSession core;
    public SliderSession(String phone) {
        core = Bridge.call(() -> new io.github.cheryvehiclesdk.internal.SliderSession(phone, () -> System.nanoTime() / 1e9));
    }
    public String status() { return Bridge.call(core::getStatus); }
    public JSONObject descriptor() { return Bridge.call(core::descriptor); }
    public JSONObject prepareLightweight(String sourceUrl) { return Bridge.call(() -> core.prepareLightweight(sourceUrl)); }
    public String acceptMessage(String message, String sourceUrl) { return Bridge.call(() -> core.acceptMessage(message, sourceUrl)); }
    public JSONObject consume(String phone) { return Bridge.call(() -> core.consume(phone)); }
    public void cancel() { Bridge.run(core::cancel); }
    @Override public String toString() { return "SliderSession(status=" + status() + ")"; }
}
