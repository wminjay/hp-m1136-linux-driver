/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_SHRINK_H
#define M1136_SCAN_SHRINK_H
#include "twain_core.h"
/* Independent Size(...,4) reduction path. Horizontal and vertical10-bit
 * weights deliberately use their different original rounding rules. Sums
 * retain unsigned32 wrapping. No allocation, OS, global state or overlap. */
uint16_t ss_row8(const unsigned char *,uint32_t,uint32_t,uint16_t,unsigned char *);
uint16_t ss_output(uint32_t,uint32_t,uint16_t,uint32_t *,uint32_t *);
uint16_t ss_workspace(uint32_t,uint32_t,uint16_t,uint32_t *);
/* Same pixel format as input: canonical BW1, Gray8, RGB24, or index8. Index8
 * requires its actual palette; output retains that palette. Palette mode1
 * keeps the existing quantizer's index quirks. Both axes must not grow.
 * Canonical BW padding/tail are zero; other outputs have packed rows. */
uint16_t ss_resize(const struct tw_page *,const struct tw_palette *,uint32_t,uint32_t,
                   void *,uint32_t,void *,uint32_t);
#endif
