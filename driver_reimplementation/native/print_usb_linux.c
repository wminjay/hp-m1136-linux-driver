/* SPDX-License-Identifier: GPL-2.0-or-later
 * Synchronous Linux binding. Tests supply ALL libusb symbols; no device calls.
 */
#include "print_usb_linux.h"
#include "print_sha256.h"
#include <libusb.h>
#include <string.h>
#include <time.h>
_Static_assert(PSH_MAX_INPUT == PU_MAX_JOB, "Digest and transport bounds differ");

#ifdef PU_OFFLINE_TEST
extern int pu_test_clock(uint64_t *);
#endif
struct budget { uint64_t last, deadline; unsigned call_ms; volatile sig_atomic_t *stop; };
struct audit_state { const struct pu_audit *sink; struct pu_report *report; };
static int now_ms(uint64_t *out) {
#ifdef PU_OFFLINE_TEST
    return pu_test_clock(out);
#else
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t) || t.tv_sec < 0 ||
        (uint64_t)t.tv_sec > (UINT64_MAX - 1000000u) / 1000u) return PU_CLOCK;
    *out = (uint64_t)t.tv_sec * 1000u + (uint64_t)t.tv_nsec / 1000000u;
    return PU_OK;
#endif
}
static int check(struct budget *b, unsigned *timeout) {
    uint64_t n;
    if (now_ms(&n) || n < b->last) return PU_CLOCK;
    b->last = n;
    if (*b->stop) return PU_STOPPED;
    if (n >= b->deadline) return PU_DEADLINE;
    uint64_t left = b->deadline - n;
    if (timeout) *timeout = left < b->call_ms ? (unsigned)left : b->call_ms;
    return PU_OK;
}
/* First callback failure latches permanently. No write continuation/replay.
 * Never replaces an already known transport error; report keeps both facts.
 */
static int emit(struct audit_state *a, enum pu_operation op, enum pu_edge edge,
                size_t offset, size_t length, int has_result, int64_t result,
                int has_count, int count, int *error) {
    if (!a->sink) return 0;
    struct pu_report *r = a->report;
    if (!r->audit_failed) {
        struct pu_event event = {r->audit_callbacks, op, edge, offset, length,
                                 result, has_result, count, has_count};
        ++r->audit_callbacks; /* Mark attempt BEFORE calling potentially failing sink. */
        if (a->sink->record(a->sink->user, &event, r)) {
            r->audit_failed = 1;
            r->audit_failed_sequence = event.sequence;
        } else ++r->audit_delivered;
    }
    if (r->audit_failed) {
        if (*error == PU_OK) *error = PU_AUDIT;
        return 1;
    }
    return 0;
}
static int before(struct budget *b, struct audit_state *a, enum pu_operation op,
                  size_t offset, size_t length, unsigned *timeout, int *error) {
    *error = check(b, timeout);
    if (*error) return 1;
    if (emit(a, op, PU_INTENT, offset, length, 0, 0, 0, -1, error)) return 1;
    /* A slow fsync or intervening stop cannot authorize the next native call.
     * This can leave a persisted INTENT without a call: conservative UNKNOWN.
     */
    if (a->sink) *error = check(b, timeout);
    return *error != PU_OK;
}
static int same_location(libusb_device *d, const struct pu_target *t) {
    unsigned char ports[PU_MAX_PORTS];
    if (libusb_get_bus_number(d) != t->bus || libusb_get_device_address(d) != t->address) return 0;
    int n = libusb_get_port_numbers(d, ports, sizeof(ports));
    return n == (int)t->port_count && !memcmp(ports, t->ports, t->port_count);
}
static int descriptor_ok(const struct libusb_config_descriptor *c) {
    if (!c || c->bConfigurationValue != 1 || c->bNumInterfaces != 3 || !c->interface) return 0;
    int found = 0;
    for (unsigned i = 0; i < c->bNumInterfaces; ++i) {
        const struct libusb_interface *f = &c->interface[i];
        if (f->num_altsetting < 1 || !f->altsetting) return 0;
        for (int j = 0; j < f->num_altsetting; ++j) {
            const struct libusb_interface_descriptor *a = &f->altsetting[j];
            if (a->bInterfaceNumber != 0) continue;
            if (++found != 1 || f->num_altsetting != 1 || a->bAlternateSetting != 0 ||
                a->bInterfaceClass != 7 || a->bInterfaceSubClass != 1 || a->bInterfaceProtocol != 2 ||
                a->bNumEndpoints != 2 || !a->endpoint) return 0;
            int out = 0, in = 0;
            for (unsigned k = 0; k < 2; ++k) {
                const struct libusb_endpoint_descriptor *e = &a->endpoint[k];
                if (e->bmAttributes != LIBUSB_TRANSFER_TYPE_BULK || e->wMaxPacketSize != 512) return 0;
                if (e->bEndpointAddress == 0x01) ++out;
                else if (e->bEndpointAddress == 0x81) ++in;
                else return 0;
            }
            if (out != 1 || in != 1) return 0;
        }
    }
    return found == 1;
}
static int serial_matches(libusb_device_handle *h, unsigned index, const char *expected,
                          struct budget *b, struct audit_state *a, struct pu_report *r) {
    unsigned timeout;
    int error = PU_OK;
    unsigned char data[254];
    if (before(b, a, PU_OP_LANGUAGES, 0, sizeof(data), &timeout, &error)) return error;
    int n = libusb_control_transfer(h, 0x80, LIBUSB_REQUEST_GET_DESCRIPTOR,
                                   LIBUSB_DT_STRING << 8, 0, data, sizeof(data), timeout);
    r->native_rc = n < 0 ? n : 0;
    if (n < 0) error = PU_NATIVE;
    emit(a, PU_OP_LANGUAGES, PU_RETURN, 0, sizeof(data), 1, n, 0, -1, &error);
    if (error) return error;
    if ((error = check(b, NULL))) return error;
    if (n < 4 || n > (int)sizeof(data) || (n & 1) || data[0] != n || data[1] != LIBUSB_DT_STRING) return PU_IDENTITY;
    unsigned language = data[2] | ((unsigned)data[3] << 8);
    if (!language) return PU_IDENTITY;
    if (before(b, a, PU_OP_SERIAL, 0, sizeof(data), &timeout, &error)) return error;
    n = libusb_control_transfer(h, 0x80, LIBUSB_REQUEST_GET_DESCRIPTOR,
                               (uint16_t)((LIBUSB_DT_STRING << 8) | index), (uint16_t)language,
                               data, sizeof(data), timeout);
    r->native_rc = n < 0 ? n : 0;
    if (n < 0) error = PU_NATIVE;
    emit(a, PU_OP_SERIAL, PU_RETURN, 0, sizeof(data), 1, n, 0, -1, &error);
    if (error) return error;
    if ((error = check(b, NULL))) return error;
    size_t len = strlen(expected);
    if (n != (int)(2 + 2 * len) || data[0] != n || data[1] != LIBUSB_DT_STRING) return PU_IDENTITY;
    for (size_t i = 0; i < len; ++i)
        if (data[2 + 2*i] != (unsigned char)expected[i] || data[3 + 2*i]) return PU_IDENTITY;
    return PU_OK;
}
const char *pu_result_name(int code) {
    static const char *names[] = {"ok", "argument", "platform", "version", "clock", "deadline",
        "stopped", "identity", "descriptor", "native", "short_write", "invalid_count", "cleanup",
        "digest", "audit", "audit_required"};
    return code >= 0 && code <= PU_AUDIT_REQUIRED ? names[code] : "unknown";
}
static int send_impl(const struct pu_target *t, const unsigned char *job, size_t length,
                     volatile sig_atomic_t *stop, const struct pu_audit *sink, int required,
                     struct pu_report *r) {
    if (!r) return PU_ARGUMENT;
    memset(r, 0, sizeof(*r));
    r->last_raw_count = -1; r->requested_bytes = length; r->result = PU_ARGUMENT;
    if (!t || !job || !stop || !length || length > PU_MAX_JOB || !t->bus || t->bus > 255 ||
        !t->address || t->address > 127 || !t->port_count || t->port_count > PU_MAX_PORTS ||
        !t->call_timeout_ms || t->call_timeout_ms > 30000 ||
        !t->total_timeout_ms || t->total_timeout_ms > 300000) return r->result;
    const char *terminator = memchr(t->serial, 0, sizeof(t->serial));
    if (!terminator || terminator == t->serial) return r->result;
    for (const char *p = t->serial; p != terminator; ++p)
        if ((unsigned char)*p < 32 || (unsigned char)*p > 126) return r->result;
    for (unsigned i = 0; i < t->port_count; ++i) if (!t->ports[i]) return r->result;
#if !defined(__linux__) && !defined(PU_OFFLINE_TEST)
    r->result = PU_PLATFORM; return r->result;
#endif
#if !defined(PU_OFFLINE_TEST) || defined(PU_REQUIRE_AUDIT)
    required = 1;
#endif
    if ((required && !sink) || (sink && !sink->record)) {
        r->result = PU_AUDIT_REQUIRED; return r->result;
    }
    uint64_t start;
    if (now_ms(&start) || start > UINT64_MAX - t->total_timeout_ms) {
        r->result = PU_CLOCK; return r->result;
    }
    struct budget budget = {start, start + t->total_timeout_ms, t->call_timeout_ms, stop};
    if (sink) {
        if (pu_job_sha256(job, length, r->job_sha256)) return r->result;
        r->digest_checked = 1;
        unsigned difference = 0;
        for (unsigned i = 0; i < 32; ++i) difference |= r->job_sha256[i] ^ sink->expected_job_sha256[i];
        r->digest_match = difference == 0;
        if (difference) { r->result = PU_DIGEST; return r->result; }
    }
    const struct libusb_version *version = libusb_get_version(); /* Local library metadata only. */
    if (!version || version->major != 1 || version->minor != 0 || version->micro != 26) {
        r->result = PU_VERSION; return r->result;
    }
    libusb_context *ctx = NULL;
    libusb_device **list = NULL, *selected = NULL;
    libusb_device_handle *handle = NULL;
    struct libusb_config_descriptor *config = NULL;
    struct libusb_device_descriptor desc;
    struct audit_state audit = {sink, r};
    int error = PU_OK, rc, claimed = 0;
    unsigned timeout;
#define CHECK() do { error = check(&budget, &timeout); if (error) goto done; } while (0)
#define BEFORE(op, off, len) do { if (before(&budget, &audit, op, off, len, &timeout, &error)) goto done; } while (0)
#define AFTER(op, off, len, value) do { emit(&audit, op, PU_RETURN, off, len, 1, value, 0, -1, &error); if (error) goto done; CHECK(); } while (0)
#define ZERO(op, call) do { BEFORE(op, 0, 0); rc = (call); r->native_rc = rc; if (rc) error = PU_NATIVE; AFTER(op, 0, 0, rc); } while (0)
    if (sink) {
        error = check(&budget, &timeout);
        if (error) { r->result = error; return error; }
        if (emit(&audit, PU_OP_BEGIN, PU_INTENT, 0, length, 0, 0, 0, -1, &error)) goto done;
    }
    BEFORE(PU_OP_INIT, 0, 0);
    rc = libusb_init(&ctx); r->native_rc = rc;
    if (rc) error = PU_NATIVE; else r->context_opened = 1;
    AFTER(PU_OP_INIT, 0, 0, rc);
    BEFORE(PU_OP_LIST, 0, 0);
    ssize_t count = libusb_get_device_list(ctx, &list);
    if (count < 0) { r->native_rc = (int)count; error = PU_NATIVE; }
    AFTER(PU_OP_LIST, 0, 0, count);
    for (ssize_t i = 0; i < count; ++i) {
        CHECK();
        /* Application selects from cached metadata. libusb initialization may
         * itself have USBFS fallback paths: not a global "no other open" claim. */
        if (!same_location(list[i], t)) continue;
        if (selected) { error = PU_IDENTITY; goto done; }
        selected = list[i];
    }
    if (!selected) { error = PU_IDENTITY; goto done; }
    ZERO(PU_OP_DEVICE_DESCRIPTOR, libusb_get_device_descriptor(selected, &desc));
    if (desc.idVendor != 0x03f0 || desc.idProduct != 0x042a || !desc.iSerialNumber || desc.bNumConfigurations != 1) {
        error = PU_IDENTITY; goto done;
    }
    ZERO(PU_OP_CONFIG_DESCRIPTOR, libusb_get_active_config_descriptor(selected, &config));
    if (!descriptor_ok(config)) { error = PU_DESCRIPTOR; goto done; }
    BEFORE(PU_OP_OPEN, 0, 0);
    rc = libusb_open(selected, &handle); r->native_rc = rc;
    if (rc) error = PU_NATIVE; else r->device_opened = 1;
    AFTER(PU_OP_OPEN, 0, 0, rc);
    ZERO(PU_OP_AUTO_DETACH_OFF, libusb_set_auto_detach_kernel_driver(handle, 0));
    error = serial_matches(handle, desc.iSerialNumber, t->serial, &budget, &audit, r);
    if (error) goto done;
    r->identity_checked = 1;
    ZERO(PU_OP_DRIVER_ACTIVE, libusb_kernel_driver_active(handle, 0));
    BEFORE(PU_OP_CLAIM, 0, 0);
    r->claim_attempted = 1;
    rc = libusb_claim_interface(handle, 0); r->native_rc = r->claim_rc = rc;
    if (rc) error = PU_NATIVE; else claimed = r->claimed = 1;
    AFTER(PU_OP_CLAIM, 0, 0, rc); /* Acquisition facts are set BEFORE callback. */
    int current = -1;
    ZERO(PU_OP_CONFIGURATION, libusb_get_configuration(handle, &current));
    if (current != 1 || !same_location(selected, t)) { error = PU_IDENTITY; goto done; }
    BEFORE(PU_OP_ALT, 0, 1);
    unsigned char alt = 255;
    rc = libusb_control_transfer(handle, 0x81, LIBUSB_REQUEST_GET_INTERFACE, 0, 0, &alt, 1, timeout);
    r->native_rc = rc < 0 ? rc : 0;
    if (rc < 0) error = PU_NATIVE;
    AFTER(PU_OP_ALT, 0, 1, rc);
    if (rc != 1 || alt != 0) { error = PU_DESCRIPTOR; goto done; }
    for (size_t offset = 0; offset < length;) {
        CHECK();
        if (!same_location(selected, t)) { error = PU_IDENTITY; goto done; }
        size_t remaining = length - offset;
        int requested = (int)(remaining > PU_CHUNK ? PU_CHUNK : remaining);
        int actual = -1;
        BEFORE(PU_OP_BULK, offset, (size_t)requested);
        r->bulk_attempted = 1; ++r->bulk_calls; r->last_requested = (unsigned)requested;
        r->last_count_known = 0;
        rc = libusb_bulk_transfer(handle, 0x01, (unsigned char *)(job + offset), requested, &actual, timeout);
        r->native_rc = rc; r->last_raw_count = actual;
        if ((rc == 0 || rc == LIBUSB_ERROR_TIMEOUT) && actual >= 0 && actual <= requested) {
            r->last_count_known = 1; r->confirmed_bytes += (size_t)actual;
        } else r->uncertain_delivery = 1;
        r->all_bytes_confirmed = r->confirmed_bytes == length;
        if (!r->last_count_known && (rc == 0 || rc == LIBUSB_ERROR_TIMEOUT)) error = PU_COUNT;
        else if (rc) error = PU_NATIVE;
        else if (actual != requested) error = PU_SHORT;
        emit(&audit, PU_OP_BULK, PU_RETURN, offset, (size_t)requested, 1, rc, 1, actual, &error);
        if (error) goto done;
        offset += (size_t)actual;
        CHECK();
    }
 done:
    /* Every native call has returned. Audit failure NEVER skips cleanup.
     * After first sink failure no more callbacks are attempted. These cleanup
     * calls can block/have device effects; do not force-close a stuck transfer.
     */
#define CLEAN_BEFORE(op) (void)emit(&audit, op, PU_INTENT, 0, 0, 0, 0, 0, -1, &error)
#define CLEAN_AFTER(op, valid, value) (void)emit(&audit, op, PU_RETURN, 0, 0, valid, value, 0, -1, &error)
    if (claimed) {
        CLEAN_BEFORE(PU_OP_RELEASE);
        r->release_attempted = 1;
        r->release_rc = libusb_release_interface(handle, 0);
        r->release_returned = 1;
        if (r->release_rc && error == PU_OK) error = PU_CLEANUP;
        CLEAN_AFTER(PU_OP_RELEASE, 1, r->release_rc);
    }
    if (handle) { CLEAN_BEFORE(PU_OP_CLOSE); libusb_close(handle); r->close_returned = 1; CLEAN_AFTER(PU_OP_CLOSE, 0, 0); }
    if (config) { CLEAN_BEFORE(PU_OP_FREE_CONFIG); libusb_free_config_descriptor(config); CLEAN_AFTER(PU_OP_FREE_CONFIG, 0, 0); }
    if (list) { CLEAN_BEFORE(PU_OP_FREE_LIST); libusb_free_device_list(list, 1); CLEAN_AFTER(PU_OP_FREE_LIST, 0, 0); }
    if (ctx) { CLEAN_BEFORE(PU_OP_EXIT); libusb_exit(ctx); r->exit_returned = 1; CLEAN_AFTER(PU_OP_EXIT, 0, 0); }
    if (error == PU_OK) error = check(&budget, NULL);
    r->result = error;
    /* END is a candidate result BEFORE its own write/fsync. It is not a
     * durable acknowledgement of this function's return, nor paper success. */
    emit(&audit, PU_OP_END, PU_RETURN, 0, length, 0, 0, 0, -1, &error);
    if (error == PU_OK) error = check(&budget, NULL);
    r->result = error;
    return error;
#undef CHECK
#undef BEFORE
#undef AFTER
#undef ZERO
#undef CLEAN_BEFORE
#undef CLEAN_AFTER
}
int pu_send(const struct pu_target *t, const unsigned char *job, size_t length,
            volatile sig_atomic_t *stop, struct pu_report *r) {
    return send_impl(t, job, length, stop, NULL, 0, r);
}
int pu_send_checked(const struct pu_target *t, const unsigned char *job, size_t length,
                    volatile sig_atomic_t *stop, const struct pu_audit *audit, struct pu_report *r) {
    return send_impl(t, job, length, stop, audit, 1, r);
}
