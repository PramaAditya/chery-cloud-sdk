package io.github.cheryvehiclesdk.javaapi;

import java.util.Map;
import java.util.Objects;

public record HTTPResponse(int status, String body, Map<String, String> headers) {
    public HTTPResponse {
        Objects.requireNonNull(body, "body");
        headers = Map.copyOf(headers);
    }
    public HTTPResponse(int status, String body) { this(status, body, Map.of()); }
    @Override public String toString() { return "HTTPResponse(status=" + status + ", body=<redacted>)"; }
}
