/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_PREVIEW_SHARPEN_H
#define M1136_SCAN_PREVIEW_SHARPEN_H
#include "twain_core.h"
/* Original preview-only level compensation. Dimensions are pixels, not DPI.
 * master0 means absent; requested Palette8 (3) always keeps the user level.
 * Otherwise a smaller current target height scales by sqrt(target/master),
 * with binary64 rounding and final truncation toward zero. Values +/-1000,
 * target1..65535, master0..65535, pixel0..3. Invalid input leaves out unchanged.
 * No libm, allocation, retained pointer or process FP-control mutation. */
uint16_t ps_level(int32_t,uint32_t,uint32_t,uint16_t,int32_t *);
#endif
