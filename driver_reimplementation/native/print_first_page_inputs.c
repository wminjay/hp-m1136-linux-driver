/* SPDX-License-Identifier: GPL-2.0-or-later
 * Data boundary for the single 20261115 acceptance page. Deliberately not a
 * runnable backend or a general manifest/PJL parser. No caller-selected hashes.
 */
#include "print_first_page_inputs.h"
#include "print_sha256.h"
#include <string.h>

_Static_assert(PFP_JOB_BYTES <= PU_CHUNK, "fixed page must fit one bulk call");
static const unsigned char manifest_pin[32] = {
    0x2d,0xc0,0x6d,0x89,0x92,0xca,0xce,0x8d,0x33,0x16,0x54,0x71,0x1c,0x02,0xcd,0x78,
    0x8f,0x7c,0x1f,0x3e,0x41,0x6b,0x88,0xf9,0xb1,0x0e,0xe2,0x1c,0x07,0x49,0x2b,0x4d
};
static const unsigned char job_pin[32] = {
    0x5f,0xdd,0x2c,0xe8,0x2d,0x54,0x65,0x94,0xc6,0xea,0x23,0x32,0x17,0x6c,0x30,0xd5,
    0xfe,0x88,0x03,0x45,0x0b,0xb4,0xeb,0x66,0x27,0x21,0x1a,0xd3,0xc8,0x42,0x86,0x23
};

enum pfp_result pfp_check_inputs(const unsigned char *capsule, size_t capsule_len,
                                 const unsigned char *manifest, size_t manifest_len,
                                 const unsigned char *job, size_t job_len,
                                 const struct pfp_expected *expected, struct pfp_inputs *out) {
    struct pu_plan plan;
    unsigned char digest[32];
    if (!out) return PFP_ARGUMENT;
    memset(out, 0, sizeof(*out));
    if (!capsule || !manifest || !job || !expected) return PFP_ARGUMENT;
    if (puj_parse_plan(capsule, capsule_len, &plan)) return PFP_CAPSULE;
    if (plan.offline) return PFP_LANE;
    /* The logical port path 1.3 (not the device address) and serial are fixed. */
    if (plan.target.bus != 1 || plan.target.address != expected->current_address ||
        plan.target.port_count != 2 || plan.target.ports[0] != 1 || plan.target.ports[1] != 3 ||
        strcmp(plan.target.serial, "000000000QHDAGR6PR1a")) return PFP_TARGET;
    if (plan.target.call_timeout_ms != expected->call_ms || plan.target.total_timeout_ms != expected->total_ms ||
        expected->call_ms > expected->total_ms) return PFP_BUDGET;
    if (plan.registry_dev != expected->registry_dev || plan.registry_ino != expected->registry_ino) return PFP_REGISTRY;
    if (plan.job_bytes != PFP_JOB_BYTES || memcmp(plan.manifest_sha256, manifest_pin, sizeof(manifest_pin)) ||
        memcmp(plan.job_sha256, job_pin, sizeof(job_pin))) return PFP_CONTENT_BINDING;
    if (manifest_len != PFP_MANIFEST_BYTES || pu_job_sha256(manifest, manifest_len, digest) ||
        memcmp(digest, manifest_pin, sizeof(digest))) return PFP_MANIFEST;
    if (job_len != PFP_JOB_BYTES) return PFP_JOB;
    memcpy(out->job, job, sizeof(out->job));
    if (pu_job_sha256(out->job, sizeof(out->job), digest) || memcmp(digest, job_pin, sizeof(digest))) {
        memset(out, 0, sizeof(*out));
        return PFP_JOB;
    }
    out->plan = plan;
    return PFP_INPUTS_MATCH;
}
