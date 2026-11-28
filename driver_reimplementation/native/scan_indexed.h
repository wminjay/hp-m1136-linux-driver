/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_INDEXED_H
#define M1136_SCAN_INDEXED_H
#include "twain_core.h"
/* Independent private SDK arithmetic, not the original SDK export ABI.
 * All non-null pointers denote complete caller-owned buffers. No allocation,
 * I/O, FP, mutable globals or implicit reset. Palette colors are BGR+reserved.
 * Raw nearest matching ignores reserved flags and preserves the acquired
 * endpoint shortcuts and channel-order tie preference. Invalid calls write
 * nothing; output index must not overlap its input palette. */
uint16_t ix_palette_fixed(uint16_t bits,struct tw_palette *);
uint16_t ix_palette_web(struct tw_palette *);
uint16_t ix_palette_nearest(const struct tw_palette *,uint32_t red,uint32_t green,uint32_t blue,uint16_t *index);
/* Mode1 RGB error diffusion to one index byte per pixel. BGR24 input, width
 * 1..65535, palette count1..256, <=65535 ordered rows per context. init copies
 * the palette. Canonical palette prefixes select original fast paths; those
 * legacy paths may emit indices above a short palette's count. All 256 copied
 * slots exist, with unused colors zero. Normal 256-entry output is in-domain.
 * Generic matching excludes flags&3 entries, preseeds 5-bit buckets with the
 * first eligible palette entry and matches remaining buckets at multiples8.
 * A palette with no eligible entries selects index0, as in the acquired loop.
 * State is opaque, owned and serialized by the caller; helpers alone modify it.
 * Size includes all palette/cache/error storage and is independent of palette.
 * Row allows exact in-place input/output or disjoint buffers, never partial
 * overlap. State is disjoint from inputs/output/palette. Invalid capacities,
 * aliases, header/cache bounds or error overflow bounds fail before mutation. */
uint16_t ix_dither_size(uint32_t width,uint32_t *bytes);
uint16_t ix_dither_init(uint32_t width,const struct tw_palette *,void *state,uint32_t capacity);
/* Optional acquired adaptive-quantizer lookup: 32768 uint32 entries, 0 for
 * cold or 1..256 for an eligible-list slot. It forces generic lookup, even
 * for canonical palettes. Slots beyond the eligible count map to index0, as
 * in the original zero-filled context. The table is copied, remains unchanged
 * and must be disjoint from state. NULL selects ordinary classification. */
uint16_t ix_dither_init_match(uint32_t width,const struct tw_palette *,const uint32_t *match,void *state,uint32_t capacity);
uint16_t ix_dither_row(const unsigned char *bgr,uint32_t width,void *output,uint32_t capacity,void *state,uint32_t state_capacity);
#endif
