/* SPDX-License-Identifier: GPL-2.0-or-later. Internal scan color operations. */
#ifndef M1136_TWAIN_COLOR_H
#define M1136_TWAIN_COLOR_H
#include "twain_core.h"
/* The acquired resizer works in BGR24. Gray conversion is the integer
 * (B + 5*G + 2*R + 4)/8 path, not a generic luminance approximation.
 * BW source bits are MSB-first, 0 black / 1 white. Exact in-place conversion
 * is supported; any other overlap is rejected before writing output. */
uint16_t tw_color_gray_to_bgr24(const unsigned char *,uint32_t,void *,uint32_t);
uint16_t tw_color_bw_to_bgr24(const unsigned char *,uint32_t,void *,uint32_t);
uint16_t tw_color_bgr_to_gray8(const unsigned char *,uint32_t,void *,uint32_t);
uint16_t tw_color_swap24(const unsigned char *,uint32_t,void *,uint32_t);
/* Fixed black/white palette, acquired mode1 error diffusion. State is opaque
 * caller-owned storage. Initialize once for a width, then consume rows in
 * order. All three color error arrays persist across rows. Maximum 65535
 * rows; original padding/tail bits are replaced by deterministic zero bits.
 * row output is ceil(width/8) bytes. Output, BGR input and state are disjoint.
 * No allocation, global mutable state, I/O, implicit reset or other palettes.
 */
uint16_t tw_bw_dither_size(uint32_t,uint32_t *);
uint16_t tw_bw_dither_init(uint32_t,void *,uint32_t);
uint16_t tw_bw_dither_row(const unsigned char *,uint32_t,void *,uint32_t,void *,uint32_t);
#endif
