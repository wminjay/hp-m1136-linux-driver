/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_EDIT_COLOR_H
#define M1136_SCAN_EDIT_COLOR_H
#include "twain_core.h"
/* Normalize legacy scalar contrast into a private owned record snapshot.
 * Matching records retain their order and duplicates; a differing scalar
 * uses the original clear/append setter rule. Other prepass/orientation
 * records and sharpening are retained. Positive scale metadata is retained;
 * the final producer applies scaling before this loop, and preview skips it.
 * ec_has includes spatial edits when deciding whether a palette is needed. */
uint16_t ec_records(const struct te_list *,int32_t,struct te_list *);
int ec_has(const struct te_list *);
/* Contrast and saturation execute in record order. Row padding, palette
 * flags and count are preserved. These color-only helpers reject nonzero
 * sharpening; use the full pipeline to interleave spatial edits. Validate
 * before writes; RGB output must
 * be identical to the input or fully disjoint from input/metadata. */
uint16_t ec_rgb(const struct tw_page *,const struct te_list *,void *,uint32_t);
uint16_t ec_palette(struct tw_palette *,const struct te_list *);
#endif
