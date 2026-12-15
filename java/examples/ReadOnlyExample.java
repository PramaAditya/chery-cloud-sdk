import io.github.cheryvehiclesdk.javaapi.CheryClient;
import io.github.cheryvehiclesdk.javaapi.Session;
import io.github.cheryvehiclesdk.javaapi.VehicleData;
import java.nio.file.Files;
import java.nio.file.Path;

/** Explicit read-only sample. Supply a locally protected session and a selected authorized VIN. */
public class ReadOnlyExample {
    public static void main(String[] args) throws Exception {
        if (args.length == 1 && "--help".equals(args[0])) {
            System.out.println("Usage: ReadOnlyExample.java <local-session-json-file> <selected-vin>");
            return;
        }
        if (args.length != 2) throw new IllegalArgumentException("Expected session file and selected VIN. Use --help.");
        try (CheryClient client = new CheryClient()) {
            client.importSession(Session.fromJson(Files.readString(Path.of(args[0]))));
            var state = client.state(args[1]);
            System.out.println(VehicleData.energy(state).toString(2));
        }
    }
}
