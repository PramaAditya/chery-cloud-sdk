package io.github.cheryvehiclesdk.javaapi;

/** Safe error message, explicit business information, and original pending ticket when available. */
public final class SdkException extends RuntimeException {
    private final String kind;
    private final String code;
    private final String serverMessage;
    private final CommandTicket ticket;
    SdkException(String kind, String code, String serverMessage, CommandTicket ticket) {
        super("Vehicle SDK " + kind + (code.isEmpty() ? "" : " (" + code + ")"));
        this.kind = kind;
        this.code = code;
        this.serverMessage = serverMessage;
        this.ticket = ticket;
    }
    public String getKind() { return kind; }
    public String getCode() { return code; }
    public String getServerMessage() { return serverMessage; }
    public CommandTicket getTicket() { return ticket; }
}
