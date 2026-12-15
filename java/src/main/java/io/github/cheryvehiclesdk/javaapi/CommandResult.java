package io.github.cheryvehiclesdk.javaapi;

import org.json.JSONArray;

public record CommandResult(String status, String resultCode, String message, String resultTime, JSONArray reasons) {
    public CommandResult { reasons = new JSONArray(reasons.toString()); }
    @Override public JSONArray reasons() { return new JSONArray(reasons.toString()); }
    public boolean succeeded() { return "success".equals(status); }
    static CommandResult fromCore(io.github.cheryvehiclesdk.internal.CommandResult value) {
        return new CommandResult(value.getStatus(), value.getResultCode(), value.getMessage(), value.getResultTime(), value.getReasons());
    }
    @Override public String toString() { return "CommandResult(status=" + status + ", code=" + resultCode + ")"; }
}
