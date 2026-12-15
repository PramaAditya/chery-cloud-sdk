package io.github.cheryvehiclesdk.javaapi;

import org.json.JSONObject;

/** Keep the original ticket for receipt queries. Acknowledgement is not execution success. */
public record CommandTicket(String vin, String seq, String action, boolean accepted, int platform) {
    public CommandTicket {
        if (vin == null || !vin.matches("[A-HJ-NPR-Z0-9]{17}") || seq == null || action == null || action.isBlank()
                || platform < 0 || platform > 2) throw new IllegalArgumentException("Invalid command ticket");
    }
    public String toJson() {
        return new JSONObject().put("vin", vin).put("seq", seq).put("action", action)
                .put("accepted", accepted).put("platform", platform).toString();
    }
    public static CommandTicket fromJson(String text) {
        return Bridge.call(() -> {
            JSONObject value = new JSONObject(text);
            return new CommandTicket(value.getString("vin"), value.getString("seq"), value.getString("action"),
                    value.getBoolean("accepted"), value.getInt("platform"));
        });
    }
    io.github.cheryvehiclesdk.internal.CommandTicket core() {
        return new io.github.cheryvehiclesdk.internal.CommandTicket(vin, seq, action, accepted, platform);
    }
    static CommandTicket fromCore(io.github.cheryvehiclesdk.internal.CommandTicket value) {
        return new CommandTicket(value.getVin(), value.getSeq(), value.getAction(), value.getAccepted(), value.getPlatform());
    }
    @Override public String toString() { return "CommandTicket(action=" + action + ", accepted=" + accepted + ", platform=" + platform + ")"; }
}
