/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_FIRST_PAGE_TRANSACTION_H
#define M1136_PRINT_FIRST_PAGE_TRANSACTION_H
#include "print_first_page_handoff.h"
#include <stdio.h>

enum pfp_stage { PFP_START, PFP_HANDOFF, PFP_ADMISSION, PFP_RECHECK, PFP_RESERVE, PFP_TRANSPORT, PFP_RETURN };
struct pfp_transaction_result {
    enum pfp_stage stage;
    int called, exit_candidate;
    struct pu_report report;
    struct pu_journal journal; /* closed before return, not a resumable writer */
};

/* Required link-time gate, supplied by print_first_page_admission.c only for
 * the dedicated supervised child. No weak fallback, allow flag or callback.
 * The separate root-issued approval binds plan, build, boot, parent lifetime,
 * session, registry, policy scope and expiry; the approved parent must perform
 * runtime checks and coordinate the window before its durable decision.
 * A held root, matching plan or IPC packet alone is never authority. Return
 * exactly PFP_ADMITTED on success. Borrowed inputs immutable; no transport. */
enum { PFP_ADMITTED = 1 };
int pfp_require_first_page_admission(int root, const unsigned char capsule[PU_PLAN_SIZE],
                                     volatile sig_atomic_t *stop);

/* One invocation per dedicated, single-threaded process. No main/CLI. All
 * inputs disjoint and stable throughout. Borrow root; callers must not alias
 * output with inputs or manipulate descriptors/signals (except setting stop).
 * Host claims only: return 0 is not proof of paper or permission to restore.
 */
int pfp_first_page_transaction(int root, const unsigned char *cap, size_t cn,
                               const unsigned char *manifest, size_t mn,
                               const unsigned char *job, size_t jn, volatile sig_atomic_t *stop,
                               struct pfp_transaction_result *out);
/* Serialize after function and journal close. Caller must check this distinct
 * return and the parent's actual wait. Never a retry/restore decision. */
int pfp_write_transaction_result(FILE *stream, const struct pfp_transaction_result *result);
#endif
