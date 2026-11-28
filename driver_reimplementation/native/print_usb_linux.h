/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_USB_LINUX_H
#define M1136_PRINT_USB_LINUX_H
#include <stddef.h>
#include <stdint.h>
#include <signal.h>

#define PU_MAX_JOB (16u * 1024u * 1024u)
#define PU_CHUNK 65536u
#define PU_MAX_PORTS 7
#define PU_MAX_SERIAL 126

enum pu_result {
    PU_OK, PU_ARGUMENT, PU_PLATFORM, PU_VERSION, PU_CLOCK, PU_DEADLINE,
    PU_STOPPED, PU_IDENTITY, PU_DESCRIPTOR, PU_NATIVE, PU_SHORT, PU_COUNT,
    PU_CLEANUP, PU_DIGEST, PU_AUDIT, PU_AUDIT_REQUIRED
};
struct pu_target {
    unsigned bus, address, port_count;
    unsigned char ports[PU_MAX_PORTS];
    char serial[PU_MAX_SERIAL + 1];
    unsigned call_timeout_ms, total_timeout_ms;
};
struct pu_report {
    int result, native_rc, release_rc;
    int context_opened, device_opened, identity_checked, claimed;
    int claim_attempted, claim_rc; /* claimed means success receipt, not proof of absence on error. */
    int release_attempted, release_returned, close_returned, exit_returned;
    int bulk_attempted, all_bytes_confirmed, last_count_known, uncertain_delivery;
    int last_raw_count;
    unsigned bulk_calls, last_requested;
    size_t requested_bytes, confirmed_bytes;
    int digest_checked, digest_match, audit_failed;
    unsigned char job_sha256[32];
    unsigned audit_callbacks, audit_delivered, audit_failed_sequence;
    /* Neither all_bytes_confirmed nor PU_OK proves paper output/job acceptance. */
};

enum pu_operation {
    PU_OP_BEGIN, PU_OP_INIT, PU_OP_LIST, PU_OP_DEVICE_DESCRIPTOR,
    PU_OP_CONFIG_DESCRIPTOR, PU_OP_OPEN, PU_OP_AUTO_DETACH_OFF,
    PU_OP_LANGUAGES, PU_OP_SERIAL, PU_OP_DRIVER_ACTIVE, PU_OP_CLAIM,
    PU_OP_CONFIGURATION, PU_OP_ALT, PU_OP_BULK, PU_OP_RELEASE,
    PU_OP_CLOSE, PU_OP_FREE_CONFIG, PU_OP_FREE_LIST, PU_OP_EXIT, PU_OP_END
};
enum pu_edge { PU_INTENT, PU_RETURN };
struct pu_event {
    unsigned sequence;
    enum pu_operation operation;
    enum pu_edge edge;
    size_t offset, length;
    int64_t native_result;
    int has_native_result, raw_count, has_raw_count;
};
/* Synchronous trusted sink. Return 0 ONLY after durable storage/checkpoint.
 * Must not mutate target/data/report/stop, reenter pu_send, use libusb, retain
 * borrowed pointers, throw/longjmp, or claim authorization from these events.
 * A failure permanently suppresses subsequent callbacks; cleanup still runs.
 * No hard latency bound: a blocked callback cannot safely be torn down.
 * BEGIN follows buffer SHA validation and precedes libusb_init/enumeration.
 * Resource acquisition/transfer facts are committed to report BEFORE RETURN.
 * The report result is authoritative only after pu_send_checked returns; END
 * is a candidate preceding its own checkpoint and final budget/stop check.
 * A persisted INTENT may be followed by a budget/stop veto before invocation.
 * Cached location getters and local get_version metadata are not per-call
 * events. No pixel/control payload is passed to the sink.
 */
typedef int (*pu_record_fn)(void *, const struct pu_event *, const struct pu_report *);
struct pu_audit {
    unsigned char expected_job_sha256[32];
    pu_record_fn record;
    void *user;
};

/* Linux/libusb 1.0.26 only. REAL libusb calls, no HP runtime.
 * Dedicated single-application-thread process, one invocation per process.
 * Caller keeps target/data/report/stop alive and does not mutate them (except
 * a signal handler may set *stop). No pthread_cancel/longjmp/forced teardown.
 * Synchronous libusb waits for its own completion before returning: timeouts
 * are NOT hard wall-clock deadlines. Stop is checked BETWEEN native calls.
 * Requires separately authorized device open/control reads/claim/release and
 * a coordinated service window. Claim does NOT prove whole-device exclusivity.
 * Release/close can have kernel/device effects; not a purely local operation.
 * No detach, set-configuration, set-alt, clear-halt, device reset, ZLP, read-IN
 * data, status polls, job-level abort, retransmission or short-write suffix.
 * Job must be the caller's reviewed complete immutable offline-generated data.
 * Function returns facts even on failure; do not retry an uncertain job.
 */
/* Legacy unaudited route: available only to explicitly fake test builds.
 * Production Linux rejects it BEFORE libusb activity. The old CLI therefore
 * remains disabled for production until a real persistent sink is integrated.
 */
int pu_send(const struct pu_target *, const unsigned char *, size_t,
            volatile sig_atomic_t *stop, struct pu_report *);
/* Hashes the very buffer passed to bulk, then synchronously audits boundaries.
 * Digest pins and callbacks are NOT manifest approval, service arbitration,
 * a production logger implementation, or an OS sandbox against a bad sink.
 */
int pu_send_checked(const struct pu_target *, const unsigned char *, size_t,
                    volatile sig_atomic_t *stop, const struct pu_audit *, struct pu_report *);
const char *pu_result_name(int);
#endif
