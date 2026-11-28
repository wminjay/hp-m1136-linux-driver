/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_PALETTE_H
#define M1136_TWAIN_PALETTE_H
#include "twain_core.h"
/* NULL selects canonical BW/Gray/RGB. Pixel3 requires its actual1..256 color
 * palette. All storage has256 slots; producers zero unused slots. */
static inline int tw_palette_valid(const struct tw_page *page,const struct tw_palette *palette) {
    if(page && page->pixel_type==3)return palette && palette->count && palette->count<=256;
    return !palette || (page && page->pixel_type<=1 && palette->count==(page->pixel_type==0?2u:256u));
}
#endif
