/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_FIRST_PAGE_HANDOFF_H
#define M1136_FIRST_PAGE_HANDOFF_H
#include "print_first_page_inputs.h"

/* Read one fixed parent.once from an inherited, stable and privately held
 * registry. Match its plan digest, observations and registry identity, then
 * validate the candidate material. Zero means ONLY that these inputs match.
 * Never spawns, decides, journals, submits, or asserts fsync/close observed
 * by another process. On failure clear any supplied out. Buffers disjoint.
 */
int pfp_check_handoff(int registry_fd, const unsigned char *capsule, size_t capsule_len,
                      const unsigned char *manifest, size_t manifest_len,
                      const unsigned char *job, size_t job_len, struct pfp_inputs *out);
#endif
