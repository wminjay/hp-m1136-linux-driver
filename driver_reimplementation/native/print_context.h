/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_CONTEXT_H
#define M1136_PRINT_CONTEXT_H
#include "print_devparams.h"
#include "print_mode.h"
enum { PC_IMAGE_BYTES = 0x2e8 };
struct pc_source {
  const struct gm_profile *validation;
  /* NULL models an unavailable DevParams procedure. */
  const struct dp_source *parameters;
  /* Explicit 32-bit reference tokens; never dereferenced as native pointers. */
  uint32_t printer[9], mode_token;
  uint32_t version_present, version[4], process_id, object_rotation;
  /* Resolved profile integers for image offsets 84,ec,f0,f4,dc,e4. */
  uint32_t profile_values[6];
  void *context;
  uint32_t (*paper_area)(void *, int32_t, uint32_t, int32_t *,
                         struct pp_paper *);
};
/* Independent bounded implementation of GC GetDDMInfo computation. The input
 * is an ANSI DEVMODE private prefix followed immediately by a
 * caller-initialized PC_IMAGE_BYTES little-endian context image. dmDriverExtra
 * counts the prefix only. Existing scalar context fields are retained where the
 * original retains them. The prefix is validated/signed before later
 * parameter/orientation edits; the final result is deliberately not re-signed.
 * The return is DevParams' result, including when that result is zero after
 * mutation. Service/size failures also return zero and can follow partial
 * mutation: publish a successful working copy. Validation, resolved profiles
 * and callbacks must remain accessible, disjoint from mode storage and stable;
 * callbacks preserve public size/extra. Serialize calls. N-up values above65535
 * and missing geometry services are rejected. The 32-bit tokens and image are
 * data, not a native GC object/export ABI. This API does not resolve
 * configuration, package W DEVMODEs, render or spool.
 */
uint32_t pc_build(unsigned char *, uint32_t, const struct pc_source *);
#endif
