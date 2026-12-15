package io.github.cheryvehiclesdk.javaapi;

import io.github.cheryvehiclesdk.internal.*;
import kotlin.Unit;
import kotlin.jvm.functions.Function1;

final class Bridge {
    @FunctionalInterface interface Call<T> { T run() throws Exception; }
    @FunctionalInterface interface Action { void run() throws Exception; }
    static <T> T call(Call<T> value) {
        try { return value.run(); }
        catch (Exception error) { throw failure(error); }
    }
    static void run(Action action) { call(() -> { action.run(); return null; }); }
    static SdkException failure(Exception error) {
        if (error instanceof SdkException failure) return failure;
        if (error instanceof CheryException failure) return new SdkException(failure.getKind(), failure.getCode(), "",
                failure.getTicket() == null ? null : CommandTicket.fromCore(failure.getTicket()));
        if (error instanceof DTSPParameterException failure) return new SdkException("business", "401", failure.getServerMessage(), null);
        if (error instanceof DTSPWakeupException) return new SdkException("business", "616", "车辆唤醒失败，请稍后重试", null);
        if (error instanceof QQLoginException failure) return new SdkException("business", failure.getCode(), failure.getServerMessage(), null);
        if (error instanceof STSPException failure) return new SdkException("business", failure.getCode(), failure.getServerMessage(), null);
        if (error instanceof JetourNTSPException failure) return new SdkException("business", failure.getCode(), failure.getServerMessage(), null);
        if (error instanceof ZhiyunException failure) return new SdkException(failure.getKind(), failure.getCode(), failure.getServerMessage(), null);
        if (error instanceof InterruptedException) {
            Thread.currentThread().interrupt();
            return new SdkException("interrupted", "", "", null);
        }
        return new SdkException(error instanceof IllegalArgumentException || error instanceof org.json.JSONException
                ? "invalidInput" : "transport", "", "", null);
    }
    static io.github.cheryvehiclesdk.internal.HTTPTransport transport(SdkOptions options) {
        if (options.transport == null) return new NativeHTTPTransport();
        return (method, url, headers, body, timeout) -> call(() -> {
            HTTPResponse response = options.transport.request(method, url, headers, body, timeout);
            return new io.github.cheryvehiclesdk.internal.HTTPResponse(response.status(), response.body(), response.headers());
        });
    }
    static Function1<io.github.cheryvehiclesdk.internal.CommandTicket, Unit> callback(BeforeSubmit callback) {
        if (callback == null) return null;
        return value -> { run(() -> callback.save(CommandTicket.fromCore(value))); return Unit.INSTANCE; };
    }
    private Bridge() { }
}
