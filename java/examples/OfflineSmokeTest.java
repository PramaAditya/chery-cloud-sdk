import io.github.cheryvehiclesdk.javaapi.*;
import java.net.URI;
import org.json.JSONArray;
import org.json.JSONObject;

/** Runs against an in-memory fake transport. Does not contact a vehicle service. */
public class OfflineSmokeTest {
    public static void main(String[] args) {
        String vin = "LAAAAAAAAAAAAAAAA";
        int[] commands = {0};
        String[] sequence = {""};
        HTTPTransport mock = (method, url, headers, wire, timeout) -> {
            String path = URI.create(url).getPath();
            if (path.endsWith("/car-manage/list")) {
                var car = new JSONObject().put("vin", vin).put("platform", 1).put("airType", "1");
                return new HTTPResponse(200, new JSONObject().put("status", 200).put("data", new JSONArray().put(car)).toString());
            }
            JSONObject data = new JSONObject(new JSONObject(wire).getString("data"));
            if (path.endsWith("/vehicleCommand/airState")) {
                if (!"24".equals(data.get("airTemperature")) || !"10".equals(data.get("airTime"))) {
                    throw new AssertionError("Incomplete DTSP climate command");
                }
                commands[0]++;
                sequence[0] = "mock-sequence-" + commands[0];
                return new HTTPResponse(200, new JSONObject().put("resultCode", "200")
                        .put("data", new JSONObject().put("seq", sequence[0])).toString());
            }
            if (path.endsWith("/remoteResult/find")) {
                return new HTTPResponse(200, new JSONObject().put("resultCode", "200")
                        .put("data", new JSONObject().put("vin", vin).put("seq", sequence[0]).put("result", 0)).toString());
            }
            throw new AssertionError("Unexpected mock route");
        };
        JSONObject session = new JSONObject().put("version", 1).put("device_id", "mock-device")
                .put("app", new JSONObject().put("accessToken", "mock-app"))
                .put("sdk", new JSONObject().put("sdk_token", "mock-sdk").put("userId", "mock-user").put("dtspUserId", "mock-dtsp"));
        try (CheryClient client = new CheryClient(SdkOptions.builder().transport(mock).build())) {
            client.importSession(Session.fromJson(session.toString()));
            CommandTicket on = client.controls().air(new JSONObject().put("airControlType", "1")
                    .put("airType", "1").put("temperature", "24").put("times", "10"), vin, true);
            if (!client.commandResult(on).succeeded()) throw new AssertionError("Mock AC-on receipt failed");
            CommandTicket off = client.controls().air(new JSONObject().put("airControlType", "0"), vin, true);
            if (!client.commandResult(off).succeeded()) throw new AssertionError("Mock AC-off receipt failed");
            if (commands[0] != 2) throw new AssertionError("Duplicate mock command");
        }
        System.out.println("PASS: standalone Java consumer, bundled config, DTSP AC parameters and receipts (offline)");
    }
}
