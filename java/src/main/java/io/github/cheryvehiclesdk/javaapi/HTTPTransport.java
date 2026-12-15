package io.github.cheryvehiclesdk.javaapi;

import java.util.Map;

/** Synchronous transport. Implementations must disable redirects and automatic command retries. */
@FunctionalInterface
public interface HTTPTransport {
    HTTPResponse request(String method, String url, Map<String, String> headers,
                         String body, int timeoutMillis) throws Exception;
}
