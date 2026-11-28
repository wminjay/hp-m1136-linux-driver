/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_FIRST_PAGE_AUTHORITY_H
#define M1136_FIRST_PAGE_AUTHORITY_H
#include <stddef.h>
#include <stdint.h>
#define PFA_SIZE 256u
#define PFA_PACKET_SIZE 192u
struct pfa_expected {
    unsigned char plan[32], build[32], session[32], scope[32], boot[32];
    uint32_t parent_pid, uid;
    uint64_t parent_start, now_ns, registry_dev, registry_ino;
};
/* Pure format/binding check. Supplied facts have no authority by themselves. */
int pfa_match_grant(const unsigned char *, size_t, const struct pfa_expected *);
/* Pure bounded /proc stat parsing. R/S/D are living states; D is expected when
 * the direct parent checkpoints its journal. This does not bind a real process
 * or authorize anything; the Linux caller separately checks getppid(). */
int pfa_parse_parent_stat(const char *, size_t, unsigned parent_pid, uint64_t *start_ticks);
/* Dedicated Linux/printpi gate. Only the separately issued, root-owned fixed
 * approval can authorize the already-bound parent/session/plan/build/window.
 * Parent must itself verify runtime and maintain the approved service window.
 * This code checks their scope binding, not arbitrary caller assertions.
 * The root-wide reservation remains consumed on every outcome. No issuance,
 * service/device operation, retry, repair, or alternate grant path exists. */
int pfa_authorize(int registry, const unsigned char plan_sha[32],
                   const unsigned char session[32], unsigned parent_pid,
                   const unsigned char packet[PFA_PACKET_SIZE]);
#endif
