/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCANNER_USB_LINUX_H
#define M1136_SCANNER_USB_LINUX_H
#include <stddef.h>

/* Single controlling thread; synchronous calls, no hard cancellation bound.
 * Fixed M1136 at bus 1, ports 1.3, serial 000000000QHDAGR6PR1a. The current
 * address must come from a fresh sysfs observation. No reset/detach/retry.
 */
enum su_result { SU_OK, SU_ARGUMENT, SU_PLATFORM, SU_VERSION, SU_IDENTITY,
    SU_DESCRIPTOR, SU_NATIVE, SU_SHORT_WRITE, SU_INVALID_COUNT, SU_STATE,
    SU_CLEANUP };
struct su_session;
struct su_report {
    int result, native_rc, raw_count, count_known;
    int claim_attempted, claimed, release_attempted, release_returned;
    int release_rc, close_returned, exit_returned;
};
/* *session must initially be NULL. A returned object, including on failure, remains owned by the caller.
 * Failed opens have already closed their known resources. Always dispose it.
 */
int su_open(unsigned address, struct su_session **session, struct su_report *report);
int su_read(struct su_session *, unsigned char *, size_t, unsigned, struct su_report *);
/* Separate SCAN IN path for the guarded first-image wait, up to 90 seconds. */
int su_read_first_image(struct su_session *, unsigned char *, size_t, unsigned, struct su_report *);
int su_write(struct su_session *, const unsigned char *, size_t, unsigned, struct su_report *);
/* Close once after all synchronous calls have returned. A failed transfer does
 * not prevent cleanup. Close is local USB ownership cleanup, NOT protocol
 * ReleaseScanResource. Dispose refuses an object with live resources.
 */
int su_close(struct su_session *, struct su_report *);
int su_dispose(struct su_session **);
const char *su_result_name(int);
#endif
