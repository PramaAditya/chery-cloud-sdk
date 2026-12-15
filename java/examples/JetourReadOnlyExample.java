import io.github.cheryvehiclesdk.javaapi.JetourClient;
import io.github.cheryvehiclesdk.javaapi.JetourSession;
import java.nio.file.Files;
import java.nio.file.Path;

public class JetourReadOnlyExample {
    public static void main(String[] args) throws Exception {
        if (args.length == 1 && "--help".equals(args[0])) {
            System.out.println("Usage: JetourReadOnlyExample.java <local-session-json-file> <selected-vin>");
            return;
        }
        if (args.length != 2) throw new IllegalArgumentException("Expected session file and selected VIN. Use --help.");
        JetourSession session = JetourSession.fromJson(Files.readString(Path.of(args[0])));
        try (JetourClient client = JetourClient.fromSession(session)) {
            var state = client.state(args[1]);
            System.out.println("Vehicle state received. Field count: " + state.length());
        }
    }
}
