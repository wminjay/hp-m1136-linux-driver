/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_DIB_H
#define M1136_TWAIN_DIB_H
#include "twain_core.h"
/* Packed Windows DIB, without a BITMAPFILEHEADER. BW1 uses a black/white
 * two-entry palette and MSB-first pixels. Gray8 uses a 256-entry
 * intensity palette; RGB24 is stored as BGR. Rows are bottom-up and padded to
 * four bytes. Source padding is excluded and output padding is initialized.
 * No allocation, I/O, ownership transfer or source mutation in these helpers.
 */
uint16_t tw_dib_size(const struct tw_page *,uint32_t *);
uint16_t tw_dib_encode(const struct tw_page *,void *,uint32_t);
/* Optional BW/Gray display palette. Type3 requires its actual1..256 color
 * palette; DIB stores8bpp, actual biClrUsed and that many entries, reserved0.
 * NULL uses legacy canonical colors only for types0..2. Indices unchanged. */
uint16_t tw_dib_palette_size(const struct tw_page *,const struct tw_palette *,uint32_t *);
uint16_t tw_dib_palette_encode(const struct tw_page *,const struct tw_palette *,void *,uint32_t);
/* Gray8 -> BW1 before publishing an immutable producer snapshot. Threshold
 * is inclusive (>= is white). Output rows align at four bytes, including
 * initialized tail bits/padding. Exact in-place conversion is supported;
 * every other overlap is rejected. All checks precede any output write. */
uint16_t tw_bw_pack_gray(const struct tw_page *,void *,uint32_t,uint16_t);
/* Acquired brightness -1000..1000: BW threshold; Gray MEMORY uses the separate
 * [-128,128] interpolation; Gray NATIVE/FILE and RGB use the SDK signed LUT
 * offset (255*brightness+500)/1000, truncated toward zero. No I/O/allocation. */
uint16_t tw_brightness_threshold(int16_t,uint16_t *);
uint16_t tw_brightness_table(uint16_t,uint16_t,int16_t,unsigned char *);
uint16_t tw_brightness_apply(const struct tw_page *,void *,uint32_t,int16_t,uint16_t);
#endif
