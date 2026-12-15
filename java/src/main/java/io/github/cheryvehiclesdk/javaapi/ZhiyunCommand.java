package io.github.cheryvehiclesdk.javaapi;

/** Zhiyun command parameters. Protocol-specific hardware support still comes from the vehicle. */
public record ZhiyunCommand(String action, int minutes, int temperature, int airType, Integer sunroofType) {
    public static ZhiyunCommand of(String action) { return new ZhiyunCommand(action, 5, 24, 1, null); }
    io.github.cheryvehiclesdk.internal.ZhiyunCommand core() {
        return new io.github.cheryvehiclesdk.internal.ZhiyunCommand(action, minutes, temperature, airType, sunroofType);
    }
}
