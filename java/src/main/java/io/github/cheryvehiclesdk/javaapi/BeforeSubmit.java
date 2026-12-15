package io.github.cheryvehiclesdk.javaapi;

/** Persist the pending ticket before transmission. Throwing prevents the control POST. */
@FunctionalInterface
public interface BeforeSubmit {
    void save(CommandTicket ticket) throws Exception;
}
