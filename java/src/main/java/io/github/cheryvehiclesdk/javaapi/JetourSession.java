package io.github.cheryvehiclesdk.javaapi;

import org.json.JSONObject;

/** Credential-bearing Jetour account snapshot. */
public final class JetourSession {
    private final String json;
    private JetourSession(JSONObject value) {
        if (value.getInt("version") != 1 || !"jetour".equals(value.getString("provider"))) {
            throw new IllegalArgumentException("Invalid Jetour session");
        }
        JSONObject copy = new JSONObject().put("version", 1).put("provider", "jetour");
        for (String key : new String[]{"device_id", "access_token", "sdk_token"}) copy.put(key, value.getString(key));
        if (value.has("pwd_token")) copy.put("pwd_token", value.getString("pwd_token"));
        json = copy.toString();
    }
    public static JetourSession fromJson(String text) { return Bridge.call(() -> new JetourSession(new JSONObject(text))); }
    public String toJson() { return json; }
    JSONObject core() { return new JSONObject(json); }
    @Override public String toString() { return "JetourSession(<redacted>)"; }
}
