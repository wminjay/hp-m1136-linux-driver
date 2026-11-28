/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_first_page_transaction.h"
#include <string.h>

int pfp_first_page_transaction(int root, const unsigned char *cap, size_t cn,
                               const unsigned char *manifest, size_t mn,
                               const unsigned char *job, size_t jn, volatile sig_atomic_t *stop,
                               struct pfp_transaction_result *out) {
    static int consumed; /* cooperative single-threaded child; no reset */
    struct pfp_inputs fixed;
    unsigned char capsule[PU_PLAN_SIZE];
    if (!out) return 2;
    memset(out, 0, sizeof(*out));
    out->exit_candidate = 2;
    out->report.result = PU_ARGUMENT;
    puj_init(&out->journal);
    if (consumed) goto done;
    consumed = 1;
    if (!stop || *stop || !cap || cn != sizeof(capsule)) goto done;
    memcpy(capsule, cap, sizeof(capsule));
    out->stage = PFP_HANDOFF;
    if (pfp_check_handoff(root, capsule, cn, manifest, mn, job, jn, &fixed) || *stop) goto done;
    out->stage = PFP_ADMISSION;
    if (pfp_require_first_page_admission(root, capsule, stop) != PFP_ADMITTED || *stop) goto done;
    out->stage = PFP_RECHECK;
    if (memcmp(cap, capsule, cn) || pfp_check_handoff(root, capsule, cn, manifest, mn, job, jn, &fixed) || *stop) goto done;
    out->stage = PFP_RESERVE;
    if (puj_create(&out->journal, root, capsule) || *stop) goto done;
    struct pu_audit audit = { .record = puj_record, .user = &out->journal };
    memcpy(audit.expected_job_sha256, fixed.plan.job_sha256, sizeof(audit.expected_job_sha256));
    out->stage = PFP_TRANSPORT;
    out->called = 1;
    int rc = pu_send_checked(&fixed.plan.target, fixed.job, sizeof(fixed.job), stop, &audit, &out->report);
    out->exit_candidate = (rc == PU_OK && out->report.result == PU_OK) ? 0 : 1;
    out->stage = PFP_RETURN;
    if (puj_finish(&out->journal, &out->report)) out->exit_candidate = 3;
done:
    if (puj_close(&out->journal)) out->exit_candidate = 3;
    return out->exit_candidate;
}

int pfp_write_transaction_result(FILE *stream, const struct pfp_transaction_result *out) {
    static const char *const stages[] = {"start","handoff","admission","recheck","reservation","transport","return-record"};
    if (!stream || !out || (unsigned)out->stage >= sizeof(stages)/sizeof(stages[0]) || !out->journal.closed) return -1;
    const struct pu_report *r = &out->report;
    const struct pu_journal *j = &out->journal;
    int n = fprintf(stream,"{\"stage\":\"%s\",\"transport_called\":%s,\"transport_result\":\"%s\","
            "\"confirmed_bytes\":%zu,\"bulk_calls\":%u,\"audit_callbacks\":%u,\"audit_delivered\":%u,"
            "\"audit_failed\":%d,\"release_returned\":%d,\"close_returned\":%d,\"exit_returned\":%d,"
            "\"journal_created\":%d,\"journal_failed\":%d,\"journal_finished\":%d,\"journal_close_uncertain\":%d,"
            "\"acknowledged_records\":%u,\"exit_code_candidate\":%d,\"safe_to_retry\":false,\"device_print_verified\":false}\n",
            stages[out->stage],out->called?"true":"false",pu_result_name(r->result),r->confirmed_bytes,r->bulk_calls,
            r->audit_callbacks,r->audit_delivered,r->audit_failed,r->release_returned,r->close_returned,r->exit_returned,
            j->created,j->failed,j->finished,j->close_uncertain,j->sequence,out->exit_candidate);
    return n < 0 || fflush(stream) ? -1 : 0;
}
