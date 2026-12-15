package io.github.cheryvehiclesdk.javaapi;

import java.util.List;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONObject;

/** Pure data helpers. Unknown hardware/permission/status values remain unknown. */
public final class VehicleData {
    public static JSONObject energy(JSONObject state) {
        return Bridge.call(() -> io.github.cheryvehiclesdk.internal.VehicleEnergy.Companion.fromState(state).toJson());
    }
    public static JSONObject health(JSONObject state, String protocol) { return health(state, protocol, Map.of()); }
    public static JSONObject health(JSONObject state, String protocol, Map<String, String> batteryMapping) {
        return Bridge.call(() -> io.github.cheryvehiclesdk.internal.VehicleHealth.INSTANCE.normalize(state, protocol, batteryMapping));
    }
    public static JSONObject capabilities(JSONObject vehicle, String protocol, Object permissions) {
        return Bridge.call(() -> io.github.cheryvehiclesdk.internal.VehicleCapabilities.INSTANCE.profile(vehicle, protocol, permissions));
    }
    public static JSONObject cheryFeatures(JSONObject vehicle, Object permissions) {
        return Bridge.call(() -> io.github.cheryvehiclesdk.internal.VehicleCapabilities.INSTANCE.cheryFeatures(vehicle, permissions));
    }
    public static JSONObject stspControls(Object permissions) {
        return Bridge.call(() -> io.github.cheryvehiclesdk.internal.VehicleCapabilities.INSTANCE.stspControls(permissions));
    }
    public static Boolean cheryPermissionListed(JSONArray permissions, String id) {
        return Bridge.call(() -> io.github.cheryvehiclesdk.internal.VehicleCapabilities.INSTANCE.cheryPermissionListed(permissions, id));
    }
    public static Boolean zhiyunPermission(JSONObject permissions, List<String> path) {
        return Bridge.call(() -> io.github.cheryvehiclesdk.internal.VehicleCapabilities.INSTANCE.zhiyunPermission(permissions, path));
    }
    private VehicleData() { }
}
