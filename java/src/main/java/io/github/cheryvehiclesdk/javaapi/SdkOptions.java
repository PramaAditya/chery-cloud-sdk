package io.github.cheryvehiclesdk.javaapi;

import java.time.Duration;
import java.util.Objects;

public final class SdkOptions {
    final Config config;
    final HTTPTransport transport;
    final BeforeSubmit beforeSubmit;
    final int timeoutMillis;

    private SdkOptions(Builder builder) {
        config = builder.config;
        transport = builder.transport;
        beforeSubmit = builder.beforeSubmit;
        timeoutMillis = builder.timeoutMillis;
    }
    public static Builder builder() { return new Builder(); }
    public static final class Builder {
        private Config config = Config.bundled();
        private HTTPTransport transport;
        private BeforeSubmit beforeSubmit;
        private int timeoutMillis = 20_000;
        public Builder config(Config value) { config = Objects.requireNonNull(value); return this; }
        public Builder transport(HTTPTransport value) { transport = Objects.requireNonNull(value); return this; }
        public Builder beforeSubmit(BeforeSubmit value) { beforeSubmit = Objects.requireNonNull(value); return this; }
        public Builder timeout(Duration value) {
            long millis = Objects.requireNonNull(value).toMillis();
            if (millis < 1 || millis > 120_000) throw new IllegalArgumentException("timeout must be 1..120000 milliseconds");
            timeoutMillis = (int) millis;
            return this;
        }
        public SdkOptions build() { return new SdkOptions(this); }
    }
    @Override public String toString() { return "SdkOptions(timeoutMillis=" + timeoutMillis + ")"; }
}
