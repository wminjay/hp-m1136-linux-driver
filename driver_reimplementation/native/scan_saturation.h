/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_SATURATION_H
#define M1136_SCAN_SATURATION_H
#include "twain_core.h"
/* Exact bounded 8-bit operation. An explicit level0 still performs the
 * original integer HSL round trip; an absent edit record does no work.
 * In-place or disjoint output; palette BGRA flags and RGB row padding are
 * caller-owned (this row API receives only logical pixels). */
uint16_t ss_rgb8(const void *,uint32_t,int32_t,void *,uint32_t);
uint16_t ss_palette4(const void *,uint32_t,int32_t,void *,uint32_t);
#endif
