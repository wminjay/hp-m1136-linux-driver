/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_MODE_H
#define M1136_PRINT_MODE_H
#include "print_parameters.h"
struct gm_profile {
  const struct pp_profile *base;
  const uint32_t *fields;
  const int32_t *media, *nup;
  uint32_t field_count, media_count, nup_count;
  uint32_t quality_present, resolution_present, feed_present;
  int32_t quality, resolution, feed;
  void *context;
  uint32_t (*child)(void *, unsigned char *, uint32_t, uint32_t);
};
/* Bounded independent GC validation with explicit resolved configuration.
 * Inputs include a complete private-prefix A/W DEVMODE. Accessible profile
 * arrays and callback storage must be disjoint and stable; serialize calls.
 * The optional child may alter mode fields but must preserve size/extra.
 * Its return value is returned, but its changes are signed even on failure,
 * as in the original GC. Without a child the successful result is1.
 * Failures may follow partial mutation. Use a working copy for publication.
 * These sized APIs do not implement the original context/export ABI, registry
 * and INI providers, GC extension construction, rendering or a spooler.
 */
uint32_t gm_validate(unsigned char *, uint32_t, uint32_t, const struct gm_profile *);
uint32_t gm_sign(unsigned char *, uint32_t, uint32_t);
/* Preserves the original version/size gates, including unusual A/W sizes.
 * Confirmation is read-only and checks the stored checksum; private pointer
 * validity and the original module ABI are separate requirements.
 */
uint32_t gm_confirm(const unsigned char *, uint32_t, uint32_t);
/* Overlay the supported public fields of a caller's W mode, then validate
 * and sign the result. Modes must be disjoint. The base owns the private
 * settings. Callers stage the base before publishing it to the application.
 */
uint32_t gm_merge_public_w(unsigned char *, uint32_t, const unsigned char *,
                           uint32_t, const struct gm_profile *);
#endif
