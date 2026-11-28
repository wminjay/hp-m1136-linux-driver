/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_DIMENSIONS_H
#define M1136_TWAIN_DIMENSIONS_H
#include "twain_core.h"
/* Original Size-panel display; independent of TWAIN capability units,
 * early-state metadata and final bitmap scaling. Units: inches, cm, points,
 * pixels. Physical dimensions are positive mils, rotation is source turns
 * plus mirror (0..7). The original points branch keeps its asymmetric page
 * boundary snapping after the actual DDX/SetRotation field mapping; pixel
 * output rounds the unrounded source-pixel value.
 * Positive percentage1..600 covers the original seven UI presets. Legal
 * selects the original15-inch alternative; the M1136 flatbed uses0.
 * No allocation/I/O/CRT/global state or FP-control changes. Binary64 stores;
 * compile with contraction disabled. Result publishes only on success.
 */
struct td_values {double size[4];uint32_t integral_mask;};
struct td_layout {struct td_values values;uint16_t text[4][24];};
uint16_t td_plan(uint32_t,uint32_t,uint32_t,uint32_t,uint16_t,uint16_t,uint16_t,struct td_values *);
/* C/default locale two-decimal formatting with the original17-digit decimal
 * normalization, then half-up decimal rounding. Finite values0..3000000.
 * This deliberately preserves the legacy double-rounding cases. */
uint16_t td_format2(double,uint16_t *,uint32_t);
uint16_t td_prepare(uint32_t,uint32_t,uint32_t,uint32_t,uint16_t,uint16_t,uint16_t,struct td_layout *);
#endif
