package io.github.cheryvehiclesdk.javaapi;

import org.json.JSONObject;

public record ZhiyunTicket(String vin, String sequence, String instruction) {
    public ZhiyunTicket {
        if (vin == null || !vin.matches("[A-HJ-NPR-Z0-9]{17}") || sequence == null || sequence.isBlank()
                || instruction == null || instruction.isBlank()) throw new IllegalArgumentException("Invalid Zhiyun ticket");
    }
    public String toJson() { return core().toJson(); }
    public static ZhiyunTicket fromJson(String value) {
        return Bridge.call(() -> fromCore(io.github.cheryvehiclesdk.internal.ZhiyunTicket.Companion.fromJson(value)));
    }
    io.github.cheryvehiclesdk.internal.ZhiyunTicket core() {
        return new io.github.cheryvehiclesdk.internal.ZhiyunTicket(vin, sequence, instruction);
    }
    static ZhiyunTicket fromCore(io.github.cheryvehiclesdk.internal.ZhiyunTicket value) {
        return new ZhiyunTicket(value.getVin(), value.getSequence(), value.getInstruction());
    }
    @Override public String toString() { return "ZhiyunTicket(instruction=" + instruction + ")"; }
}
