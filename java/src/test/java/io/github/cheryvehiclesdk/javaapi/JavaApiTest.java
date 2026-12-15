package io.github.cheryvehiclesdk.javaapi;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.net.URI;
import java.net.URLDecoder;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;
import javax.crypto.Cipher;
import javax.crypto.spec.IvParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

public class JavaApiTest {
    private static final String VIN = "LAAAAAAAAAAAAAAAA";
    private static JSONObject fixture(String name) throws Exception {
        try (var input = JavaApiTest.class.getResourceAsStream("/" + name + ".json")) {
            assertNotNull(input);
            return new JSONObject(new String(input.readAllBytes(), StandardCharsets.UTF_8));
        }
    }
    private static Session session() {
        return Session.fromJson(new JSONObject().put("version", 1).put("device_id", "fixture-device")
                .put("app", new JSONObject().put("accessToken", "fixture-app"))
                .put("sdk", new JSONObject().put("sdk_token", "fixture-sdk").put("userId", "fixture-user")
                        .put("dtspUserId", "fixture-dtsp")).toString());
    }
    private static final class Fake implements HTTPTransport {
        final List<String> paths = new ArrayList<>();
        final List<JSONObject> bodies = new ArrayList<>();
        final List<Map<String, String>> headers = new ArrayList<>();
        int platform;
        int controls;
        boolean lose;
        int status = 200;
        String code = "200";
        JSONObject carExtra = new JSONObject().put("airType", "1");
        String sequence;
        @Override public HTTPResponse request(String method, String url, Map<String, String> h, String body, int timeout) {
            String path = URI.create(url).getPath();
            paths.add(path);
            headers.add(Map.copyOf(h));
            JSONObject raw = body == null ? new JSONObject() : new JSONObject(body);
            JSONObject data = raw.opt("data") instanceof String ? new JSONObject(raw.getString("data")) : raw;
            bodies.add(data);
            if (path.endsWith("/car-manage/list")) {
                JSONObject car = new JSONObject(carExtra.toString()).put("vin", VIN).put("platform", platform);
                return new HTTPResponse(200, new JSONObject().put("status", 200).put("data", new JSONArray().put(car)).toString());
            }
            if (path.contains("/vehicleTripRecord/") || path.contains("/drive/record")) {
                JSONObject result = new JSONObject().put("points", new JSONArray());
                return new HTTPResponse(200, (platform == 1 ? new JSONObject().put("resultCode", "200").put("data", result)
                        : new JSONObject().put("code", "000000").put("body", result)).toString());
            }
            if (path.equals("/asd/v1/vehicle/control/result")) {
                return new HTTPResponse(200, new JSONObject().put("code", "000000").put("body", new JSONObject().put("content",
                        new JSONObject().put("vin", VIN).put("data", new JSONObject().put("seq", sequence).put("result", "2")))).toString());
            }
            if (path.startsWith("/asc/") || path.startsWith("/sacs/") || path.contains("/vehicleCommand/")) {
                controls++;
                sequence = platform == 1 ? "dtsp-sequence" : data.getString("seq");
                if (lose) throw new RuntimeException("transport fixture");
                if (status != 200) return new HTTPResponse(status, "{}");
                if (platform == 1) return new HTTPResponse(200, new JSONObject().put("resultCode", code)
                        .put("resultMessage", "请求参数格式不正确").put("data", new JSONObject().put("seq", sequence)).toString());
                return new HTTPResponse(200, "{\"code\":\"A00079\"}");
            }
            throw new AssertionError("Unexpected mock path " + path);
        }
    }
    private static CheryClient client(Fake http) {
        CheryClient result = new CheryClient(SdkOptions.builder().transport(http).build());
        result.importSession(session());
        return result;
    }

    @Test public void javaSessionsAndErrorsDoNotLogCredentials() {
        Session before = session();
        assertFalse(before.toString().contains("fixture-app"));
        CheryClient client = client(new Fake());
        assertEquals(before.toJson(), client.exportSession().toJson());
        JSONObject unsafe = new JSONObject(before.toJson());
        unsafe.getJSONObject("app").put("password", "discard-this");
        assertFalse(Session.fromJson(unsafe.toString()).toJson().contains("discard-this"));
        client.close();
        assertThrows(IllegalStateException.class, client::vehicles);
    }

    @Test public void allSharedDtspClimateCasesThroughJavaFacade() throws Exception {
        JSONArray rows = fixture("control_vectors").getJSONArray("dtsp_air_cases");
        assertEquals(7, rows.length());
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = rows.getJSONObject(i);
            Fake http = new Fake(); http.platform = 1; http.carExtra = row.getJSONObject("vehicle");
            try (CheryClient client = client(http)) {
                JSONObject parameters = new JSONObject(row.getJSONObject("params").toString());
                CommandTicket ticket = client.controls().air(parameters, VIN, true);
                assertEquals(1, ticket.platform());
                assertEquals("dtsp-sequence", ticket.seq());
                assertEquals(1, http.controls);
                JSONObject expected = new JSONObject(row.getJSONObject("expected").toString()).put("vin", VIN).put("userId", "fixture-dtsp");
                assertTrue(expected.similar(http.bodies.get(1)));
                assertTrue(parameters.similar(row.getJSONObject("params")));
                assertFalse(http.headers.get(1).containsKey("Authorization"));
                assertEquals("fixture-sdk", http.headers.get(1).get("access_token"));
            }
        }
    }

    @Test public void dtspBusiness401KeepsSessionAndMessage() {
        Fake http = new Fake(); http.platform = 1; http.code = "401";
        CheryClient client = client(http);
        SdkException error = assertThrows(SdkException.class,
                () -> client.controls().air(new JSONObject().put("airControlType", "0"), VIN, true));
        assertEquals("business", error.getKind());
        assertEquals("401", error.getCode());
        assertEquals("请求参数格式不正确", error.getServerMessage());
        assertEquals("fixture-app", new JSONObject(client.exportSession().toJson()).getJSONObject("app").getString("accessToken"));
        assertEquals(1, http.controls);
        Fake unauthorized = new Fake(); unauthorized.platform = 1; unauthorized.status = 401;
        assertEquals("authentication", assertThrows(SdkException.class, () -> client(unauthorized).lock(VIN)).getKind());
    }

    @Test public void pendingTicketIsSavedBeforeJavaControlAndCallbackCanAbort() {
        Fake http = new Fake();
        AtomicInteger saved = new AtomicInteger();
        SdkOptions options = SdkOptions.builder().transport(http).beforeSubmit(ticket -> {
            assertEquals(0, http.controls);
            assertFalse(ticket.accepted());
            assertEquals(VIN, ticket.vin());
            saved.incrementAndGet();
            throw new IOException("fixture local storage failure");
        }).build();
        CheryClient client = new CheryClient(options); client.importSession(session());
        assertThrows(SdkException.class, () -> client.lock(VIN));
        assertEquals(1, saved.get());
        assertEquals(0, http.controls);
    }

    @Test public void lostControlResponseRetainsJavaTicketAndNeverRepeats() {
        Fake http = new Fake(); http.lose = true;
        CheryClient client = client(http);
        SdkException error = assertThrows(SdkException.class, () -> client.lock(VIN));
        assertEquals("uncertain", error.getKind());
        assertNotNull(error.getTicket());
        assertFalse(error.getTicket().accepted());
        assertEquals(1, http.controls);
        http.lose = false;
        assertTrue(client.commandResult(error.getTicket()).succeeded());
        assertEquals(1, http.controls);
        assertEquals(error.getTicket(), CommandTicket.fromJson(error.getTicket().toJson()));
        assertFalse(error.getTicket().toString().contains(VIN));
    }

    @Test public void namedJavaControlCatalogSendsExistingGoldenBodies() throws Exception {
        JSONObject catalog = ControlAPI.catalog();
        assertEquals(53, catalog.length());
        for (String action : catalog.keySet()) {
            String[] parts = action.split("_"); StringBuilder name = new StringBuilder(parts[0]);
            for (int i = 1; i < parts.length; i++) name.append(Character.toUpperCase(parts[i].charAt(0))).append(parts[i].substring(1));
            assertNotNull(ControlAPI.class.getMethod(name.toString(), JSONObject.class, String.class, boolean.class));
        }
        JSONArray rows = fixture("control_vectors").getJSONArray("cases");
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = rows.getJSONObject(i);
            Fake http = new Fake(); CheryClient client = client(http);
            client.setControlCredential("opaque-fixture");
            CommandTicket ticket = client.submitUnverified(row.getString("action"), row.getJSONObject("params"), VIN, true);
            assertTrue(ticket.accepted());
            JSONObject actual = http.bodies.get(1);
            actual.remove("vin"); actual.remove("seq"); actual.remove("clientType");
            assertTrue(row.getJSONObject("expected").similar(actual));
            assertEquals("opaque-fixture", http.headers.get(1).get("x-Rc-Pwd"));
            assertEquals(1, http.controls);
        }
    }

    @Test public void javaTripMethodsUseBoundProtocolRoutes() {
        for (int platform : new int[]{0, 1}) {
            Fake http = new Fake(); http.platform = platform;
            CheryClient client = client(http);
            assertNotNull(client.tripRecordState(VIN));
            assertNotNull(client.lastTrip(VIN));
            assertNotNull(client.lastTripDetail(VIN));
            if (platform == 0) assertNotNull(client.tripRecords(VIN));
            assertEquals(0, http.controls);
            assertTrue(http.paths.stream().allMatch(path -> path.endsWith("/car-manage/list")
                    || path.startsWith(platform == 0 ? "/asd/v1/vehicle/drive/record" : "/cheryAppData/vehicleTripRecord/")));
        }
    }

    @Test public void qqManualChallengeSmsAndLoginThroughJava() {
        List<String> paths = new ArrayList<>();
        HTTPTransport http = (method, url, headers, body, timeout) -> {
            String path = URI.create(url).getPath(); paths.add(path);
            JSONObject data = new JSONObject();
            if (paths.size() == 1) data.put("imageBase64", "fixture-image");
            if (paths.size() == 3) data.put("token", "fixture-qq-session");
            return new HTTPResponse(200, new JSONObject().put("code", "0").put("data", data).toString());
        };
        CheryClient client = new CheryClient(SdkOptions.builder().transport(http).build());
        assertEquals("fixture-image", client.qqImageChallenge("00000000000"));
        client.sendQQSMS("00000000000", "abcd");
        client.loginQQSMS("00000000000", "123456");
        assertEquals(3, paths.size());
        assertEquals("fixture-qq-session", new JSONObject(client.exportSession().toJson()).getJSONObject("app").getString("accessToken"));
    }

    @Test public void metadataKeepsZeroBatteryAndUnknownCapabilities() {
        JSONObject energy = VehicleData.energy(new JSONObject().put("electricitySurplus", "0").put("electricitymileage", "0"));
        assertEquals(0.0, energy.getDouble("battery_percent"), 0);
        assertEquals(0.0, energy.getDouble("electric_range"), 0);
        assertTrue(VehicleData.energy(new JSONObject()).isNull("battery_percent"));
        assertNotNull(VehicleData.health(new JSONObject(), "dtsp"));
        assertNull(VehicleData.cheryPermissionListed(null, "105"));
    }

    @Test public void standaloneCallbacksHaveOnlyJavaPublicTypes() {
        for (Class<?> type : new Class<?>[]{CheryClient.class, JetourClient.class, JetourAccountClient.class, ZhiyunClient.class,
                Config.class, Session.class, CommandTicket.class, CommandResult.class, ControlAPI.class, SdkOptions.class}) {
            for (var method : type.getMethods()) {
                assertFalse(method.toGenericString().contains("kotlin."));
                assertFalse(method.toGenericString().contains(".internal."));
                assertFalse(method.toGenericString().contains("android."));
            }
        }
        assertThrows(IllegalArgumentException.class, () -> SdkOptions.builder().timeout(Duration.ZERO));
    }
}
