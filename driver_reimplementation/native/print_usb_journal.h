/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_USB_JOURNAL_H
#define M1136_PRINT_USB_JOURNAL_H
#include "print_usb_linux.h"
#define PU_PLAN_SIZE 280u
#define PUJ_HEADER_SIZE 320u
#define PUJ_MAX_PAYLOAD 2048u
#define PUJ_MAX_EVENTS 2048u
#define PUJ_MAX_BYTES (2u*1024u*1024u)
struct pu_plan {
    struct pu_target target;
    size_t job_bytes;
    int offline;
    unsigned char approval[32], manifest_sha256[32], job_sha256[32];
    uint64_t registry_dev, registry_ino;
};
/* Canonical version-1 capsule, not a signature/authorization capability.
 * Exact layout is independently encoded/decoded in print_native_plan.py. */
int puj_parse_plan(const unsigned char *, size_t, struct pu_plan *);
struct pu_journal {
    int fd, directory, started, created, failed, busy, closed;
    int finish_attempted, finished, close_uncertain;
    unsigned sequence;
    size_t bytes;
    unsigned char chain[32];
    char filename[69];
    uint64_t file_dev, file_ino, registry_dev, registry_ino;
    int64_t modified_sec, changed_sec;
    long modified_nsec, changed_nsec;
};
/* Single controlling C thread. Initialize once, create once, close once.
 * No reuse/resume/delete/repair. No async cancellation, reentry or longjmp.
 * Borrow a stable trusted private directory fd; create makes its own duplicate.
 * Root dev/ino is bound by the separately pinned plan. Hostile same-UID/root,
 * ACL/mount manipulation and unreliable storage are outside this contract.
 * File and directory fsync are required before advancing acknowledged state;
 * neither fsync nor cleanup has a hard deadline. Hash chains aren't signatures.
 * Provider owns ONLY local log fds; backend cleanup never depends on logging.
 */
void puj_init(struct pu_journal *);
int puj_create(struct pu_journal *, int directory_fd, const unsigned char plan[PU_PLAN_SIZE]);
int puj_record(void *, const struct pu_event *, const struct pu_report *);
/* Only after pu_send_checked returned; not a claim of paper output/durability
 * observable from disk. Refuses if any prior checkpoint failed. */
int puj_finish(struct pu_journal *, const struct pu_report *);
/* Invalidates fd before close; never retries an uncertain close. */
int puj_close(struct pu_journal *);
#endif
