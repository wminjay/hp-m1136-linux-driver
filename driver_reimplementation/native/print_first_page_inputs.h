/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_FIRST_PAGE_INPUTS_H
#define M1136_PRINT_FIRST_PAGE_INPUTS_H
#include "print_usb_journal.h"

#define PFP_JOB_BYTES 2807u
#define PFP_MANIFEST_BYTES 2883u

/* Supplied separately from the capsule. These values must come from a fresh
 * fixed-port observation and a reviewed window/registry, not be read back from
 * the capsule. The function cannot establish the provenance of these facts. */
struct pfp_expected {
    unsigned current_address, call_ms, total_ms;
    uint64_t registry_dev, registry_ino;
};
struct pfp_inputs {
    struct pu_plan plan;
    unsigned char job[PFP_JOB_BYTES];
};
enum pfp_result {
    PFP_INPUTS_MATCH, PFP_ARGUMENT, PFP_CAPSULE, PFP_LANE, PFP_TARGET,
    PFP_BUDGET, PFP_REGISTRY, PFP_CONTENT_BINDING, PFP_MANIFEST, PFP_JOB
};

/* No file/device I/O, reservation, authorization token, sender or callback.
 * Inputs are stable, non-overlapping buffers owned by one thread. On MATCH
 * the caller owns the exact copy that was hashed. Before any later transfer,
 * pu_send_checked must STILL hash that very copy against plan.job_sha256.
 * On any error a supplied output is cleared. MATCH is never permission to run.
 */
enum pfp_result pfp_check_inputs(const unsigned char *capsule, size_t capsule_len,
                                 const unsigned char *manifest, size_t manifest_len,
                                 const unsigned char *job, size_t job_len,
                                 const struct pfp_expected *, struct pfp_inputs *);
#endif
