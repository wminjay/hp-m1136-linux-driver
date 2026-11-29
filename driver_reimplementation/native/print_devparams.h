/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_DEVPARAMS_H
#define M1136_PRINT_DEVPARAMS_H
#include "print_parameters.h"
struct dp_state {
  struct pp_dimensions dimensions;
  uint32_t kind, enabled, field_4c, rotate, copy, alternate_paper, geometry_mode, field_68,
      field_6c, field_70, resolved_paper, flags_94, flags_b4, flags_b8;
};
struct dp_source {
  const struct pp_profile *validation;
  uint32_t printer_present;
  int32_t default_dpi;
  uint32_t printer_flags;
  int32_t rotate_able, copy_able, sspr, duplex_mode, auto_duplex, manual_duplex;
  /* Bits0..3 mean the four GetPrinterData values were actually provided. */
  uint32_t data_present;
  int32_t courier_dark;
  uint32_t context_1ac, context_1b8, duplex_record_present, duplex_record_18;
  int32_t margin_units, margins[4];
  void *context;
  uint32_t (*paper_area)(void *, int32_t, uint32_t, int32_t *, struct pp_paper *);
};
/* Complete SD DevParams computation using explicit, already resolved services.
 * The original public A fields and the fixed SD private +0x180 block are used.
 * Caller supplies accessible, disjoint mode/state/profile/configuration and
 * serializes calls. Both A and W layouts are accepted without name conversion.
 * A missing printer leaves mode/state untouched. Other service/input errors
 * return0; validation/state may already have changed, so use working copies.
 * A zero geometry result still runs the later flag calculations, as original.
 * This is an independent sized API, not the original SD/GC context or export
 * ABI. It does not load configuration, construct the GC private extension,
 * render, emit a job or install/register a driver.
 */
uint32_t dp_run(unsigned char *, uint32_t, uint32_t, struct dp_state *, const struct dp_source *);
#endif
