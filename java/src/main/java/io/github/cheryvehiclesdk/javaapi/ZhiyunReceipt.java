package io.github.cheryvehiclesdk.javaapi;

import org.json.JSONObject;

public record ZhiyunReceipt(String status, String resultCode, String message, JSONObject state) {
    public ZhiyunReceipt { state = new JSONObject(state.toString()); }
    @Override public JSONObject state() { return new JSONObject(state.toString()); }
    public boolean succeeded() { return "succeeded".equals(status); }
    public JSONObject normalized() {
        return Bridge.call(() -> io.github.cheryvehiclesdk.internal.ZhiyunResponses.INSTANCE.receipt(
                new io.github.cheryvehiclesdk.internal.ZhiyunReceipt(status, resultCode, message, state())));
    }
    static ZhiyunReceipt fromCore(io.github.cheryvehiclesdk.internal.ZhiyunReceipt value) {
        return new ZhiyunReceipt(value.getStatus(), value.getResult(), value.getMessage(), value.getState());
    }
    @Override public String toString() { return "ZhiyunReceipt(status=" + status + ", code=" + resultCode + ")"; }
}
