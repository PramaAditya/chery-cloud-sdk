package io.github.cheryvehiclesdk.javaapi;

/** Bundled protocol configuration. Loading configuration makes no network requests. */
public final class Config {
    final io.github.cheryvehiclesdk.internal.Config core;
    private Config(io.github.cheryvehiclesdk.internal.Config value) { core = value; }
    public static Config bundled() {
        return Bridge.call(() -> new Config(io.github.cheryvehiclesdk.internal.Config.Companion.bundled()));
    }
    public static Config fromJson(String text) {
        return Bridge.call(() -> new Config(io.github.cheryvehiclesdk.internal.Config.Companion.fromJson(text)));
    }
    @Override public String toString() { return "Config(<redacted>)"; }
}
