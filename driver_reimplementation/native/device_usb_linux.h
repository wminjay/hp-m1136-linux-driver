/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_DEVICE_USB_LINUX_H
#define M1136_DEVICE_USB_LINUX_H
#include <stddef.h>

/* Single controlling thread; synchronous calls, no hard cancellation bound.
 * Fixed M1136 at bus 1, ports 1.3, serial 000000000QHDAGR6PR1a. The current
 * address must come from a fresh sysfs observation. Channel is one of the
 * three fixed descriptor profiles; no arbitrary endpoint or reset.
 */
enum du_result { DU_OK, DU_ARGUMENT, DU_PLATFORM, DU_VERSION, DU_IDENTITY,
    DU_DESCRIPTOR, DU_NATIVE, DU_SHORT_WRITE, DU_INVALID_COUNT, DU_STATE,
    DU_CLEANUP };
enum du_channel { DU_PRINT=0, DU_EWS=1, DU_SCAN=2 };
struct du_session;
struct du_report {
    int result, native_rc, raw_count, count_known;
    int claim_attempted, claimed, release_attempted, release_returned;
    int release_rc, close_returned, exit_returned;
};
/* *session must initially be NULL. A returned object, including on failure, remains owned by the caller.
 * Failed opens have already closed their known resources. Always dispose it.
 */
int du_open(unsigned address, unsigned channel, struct du_session **session, struct du_report *report);
/* CUPS PRINT variant. Only the fixed interface's usblp driver may be detached,
 * and an interface detached here must be restored before reporting cleanup.
 */
int du_open_cups(unsigned address, unsigned channel, struct du_session **session, struct du_report *report);
int du_read(struct du_session *, unsigned char *, size_t, unsigned, struct du_report *);
int du_write(struct du_session *, const unsigned char *, size_t, unsigned, struct du_report *);
/* Close once after all synchronous calls have returned. A failed transfer does
 * not prevent cleanup. Close is local USB ownership cleanup, NOT protocol
 * ReleaseScanResource. Dispose refuses an object with live resources.
 */
int du_close(struct du_session *, struct du_report *);
int du_dispose(struct du_session **);
const char *du_result_name(int);
#endif
