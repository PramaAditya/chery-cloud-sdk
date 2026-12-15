package io.github.cheryvehiclesdk.javaapi;

import java.nio.charset.StandardCharsets;
import java.net.URI;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Base64;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;
import javax.crypto.Cipher;
import javax.crypto.spec.SecretKeySpec;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

public class OtherProtocolsTest {
    private static final String VIN = "LAAAAAAAAAAAAAAAA";
    private static JSONObject fixture(String name) throws Exception {
        try (var input = OtherProtocolsTest.class.getResourceAsStream("/" + name + ".json")) {
            assertNotNull(input);
            return new JSONObject(new String(input.readAllBytes(), StandardCharsets.UTF_8));
        }
    }
    private static final class JetourHTTP implements HTTPTransport {
        final JSONObject old = fixture("stsp_vectors");
        final JSONObject ntsp = fixture("jetour_ntsp_vectors");
        final byte[] key = HexFormat.of().parseHex(old.getString("aes_key_hex"));
        final List<String> paths = new ArrayList<>();
        JSONObject command;
        Map<String, String> controlHeaders;
        int controls;
        String replyCode = "A00079";
        JetourHTTP() throws Exception { }
        Config config() {
            JSONObject settings = new JSONObject().put("base_url", "https://jetour.mychery.com:86")
                    .put("app_id", "fixture-app").put("app_secret", "fixture-secret")
                    .put("public_key_base64", old.getString("public_key_base64"))
                    .put("jetour_ntsp", ntsp.getJSONObject("profile"));
            return Config.fromJson(new JSONObject().put("stsp", settings).toString());
        }
        private String encrypt(JSONObject value) throws Exception {
            Cipher cipher = Cipher.getInstance("AES/ECB/PKCS5Padding");
            cipher.init(Cipher.ENCRYPT_MODE, new SecretKeySpec(key, "AES"));
            return Base64.getEncoder().encodeToString(cipher.doFinal(value.toString().getBytes(StandardCharsets.UTF_8)));
        }
        @Override public HTTPResponse request(String method, String url, Map<String, String> headers, String body, int timeout) throws Exception {
            String path = URI.create(url).getPath(); paths.add(path);
            if (path.endsWith("/sdkAuth")) return new HTTPResponse(200,
                    new JSONObject().put("status", "SUCCEED").put("errorCode", "200").put("body", old.getString("auth")).toString());
            if (path.endsWith("/queryBindList")) {
                JSONObject car = new JSONObject().put("vin", VIN).put("platform", 0);
                return new HTTPResponse(200, new JSONObject().put("status", "SUCCEED").put("errorCode", "200")
                        .put("body", encrypt(new JSONObject().put("bindDtos", new JSONArray().put(car)).put("grantDtos", new JSONArray()))).toString());
            }
            if (path.startsWith("/asc/") || path.startsWith("/sacs/")) {
                command = new JSONObject(body); controlHeaders = Map.copyOf(headers); controls++;
                return new HTTPResponse(200, new JSONObject().put("code", replyCode).put("message", "fixture service message").toString());
            }
            if (path.equals("/asd/v1/vehicle/control/result")) {
                JSONObject content = new JSONObject().put("vin", VIN).put("data", new JSONObject()
                        .put("seq", command.getString("seq")).put("result", "2"));
                assertFalse(headers.containsKey("x-Rc-Pwd"));
                return new HTTPResponse(200, new JSONObject().put("code", "000000").put("body", new JSONObject().put("content", content)).toString());
            }
            throw new AssertionError("Unexpected mock path " + path);
        }
    }

    @Test public void allJetourNtspCatalogCommandsThroughJavaFacade() throws Exception {
        JetourHTTP http = new JetourHTTP();
        AtomicInteger saved = new AtomicInteger();
        SdkOptions options = SdkOptions.builder().config(http.config()).transport(http).beforeSubmit(ticket -> {
            assertFalse(ticket.accepted()); saved.incrementAndGet();
        }).build();
        try (JetourClient client = new JetourClient("fixture-token", "fixture-device", options)) {
            client.setNTSPControlCredential("opaque-fixture", Duration.ofSeconds(60));
            JSONArray rows = http.ntsp.getJSONArray("catalog_controls");
            assertEquals(53, rows.length());
            for (int i = 0; i < rows.length(); i++) {
                JSONObject row = rows.getJSONObject(i);
                CommandTicket ticket = client.submitNTSPCommand(VIN, row.getString("action"), row.getJSONObject("params"));
                assertTrue(ticket.accepted()); assertEquals(0, ticket.platform());
                assertEquals(row.getString("path"), http.paths.get(http.paths.size() - 1));
                JSONObject actual = new JSONObject(http.command.toString());
                actual.remove("vin"); actual.remove("seq"); actual.remove("clientType");
                assertTrue(row.getString("action"), row.getJSONObject("fields").similar(actual));
                assertEquals("opaque-fixture", http.controlHeaders.get("x-Rc-Pwd"));
                assertTrue(client.commandResult(ticket).succeeded());
            }
            assertEquals(53, http.controls); assertEquals(53, saved.get());
        }
    }

    @Test public void jetourBusinessRejectionRemainsExplicitAndSingleSubmission() throws Exception {
        JetourHTTP http = new JetourHTTP(); http.replyCode = "A08980";
        JetourClient client = new JetourClient("fixture-token", "fixture-device",
                SdkOptions.builder().config(http.config()).transport(http).build());
        client.setNTSPControlCredential("opaque-fixture", Duration.ofSeconds(60));
        SdkException error = assertThrows(SdkException.class, () -> client.submitNTSPCommand(VIN, "engine", new JSONObject().put("controlType", "0")));
        assertEquals("business", error.getKind()); assertEquals("A08980", error.getCode());
        assertEquals("fixture service message", error.getServerMessage()); assertEquals(1, http.controls);
    }

    @Test public void jetourJavaAccountUsesAppProfileAndReturnsPortableSession() {
        AtomicInteger count = new AtomicInteger();
        HTTPTransport http = (method, url, headers, body, timeout) -> {
            count.incrementAndGet();
            assertEquals("true", headers.get("encryptFlag"));
            assertTrue(URI.create(url).getQuery().startsWith("encryptParam="));
            assertFalse(body.contains("fixture-password"));
            JSONObject data = URI.create(url).getPath().endsWith("/common/secret")
                    ? new JSONObject().put("random", "0123456789abcdef").put("iv", "abcdef0123456789")
                    : new JSONObject().put("accessToken", "fixture-app-token").put("externalToken", new JSONObject().put("sdkToken", "fixture-sdk-token"));
            return new HTTPResponse(200, new JSONObject().put("status", 200).put("data", data).toString());
        };
        JetourAccountClient account = new JetourAccountClient("fixture-device", SdkOptions.builder().transport(http).build());
        String phone = String.join("", "139", "0000", "0000");
        JetourSession session = account.login(phone, "fixture-password");
        assertEquals(2, count.get());
        assertFalse(session.toString().contains("fixture-app-token"));
        assertEquals(session.toJson(), JetourSession.fromJson(session.toJson()).toJson());
    }

    @Test public void zhiyunTripAndSessionUseActualJavaEntryPoints() throws Exception {
        JSONObject vector = fixture("trip_vectors");
        JSONObject zy = vector.getJSONObject("zhiyun");
        List<String> services = new ArrayList<>();
        HTTPTransport http = (method, url, headers, body, timeout) -> {
            JSONObject request = new JSONObject(body);
            services.add(request.getString("serviceType"));
            JSONObject data = services.size() == 1
                    ? new JSONObject().put("vehicleList", new JSONArray().put(zy.getJSONObject("vehicle")))
                    : zy.getJSONObject("data");
            return new HTTPResponse(200, new JSONObject().put("resultCode", "0200").put("data", data).toString());
        };
        String sessionJson = new JSONObject().put("protocol", "zhiyun0300").put("version", 1)
                .put("device_id", "fixture-device").put("global_id", zy.getString("global_id")).toString();
        ZhiyunClient client = new ZhiyunClient(ZhiyunSession.fromJson(sessionJson), SdkOptions.builder().transport(http).build());
        JSONObject data = client.tripRecords(vector.getString("vin"));
        assertTrue(zy.getJSONObject("data").similar(data));
        assertEquals(List.of("900", "973"), services);
        assertFalse(client.exportSession().toString().contains(zy.getString("global_id")));
    }
}
