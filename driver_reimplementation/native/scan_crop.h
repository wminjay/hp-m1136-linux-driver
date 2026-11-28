/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_CROP_H
#define M1136_SCAN_CROP_H
#include "twain_core.h"
struct sc_crop_rect {int32_t left,top,right,bottom;};
struct sc_crop_plan {
    struct sc_crop_rect pixels,clipped;
    uint32_t width,height,stride,bytes,copy;
};
/* Original EndPage selection: physical dimensions truncate pixels*1000/X-DPI;
 * horizontal excess is centered, vertical excess is reduced symmetrically
 * before top is reset to0. Default endpoints within+/-1000000; the resulting
 * rectangle can be inverted for an inverted default. Width/rows1..65535,
 * DPI1..32767. This is geometry only, no bitmap or device operation. */
uint16_t sc_crop_receiver(uint32_t,uint32_t,uint32_t,const struct sc_crop_rect *,struct sc_crop_rect *);
/* Original DS CropImage/SDK RECT Trim rules for BW1, Gray8, RGB24, index8.
 * Pixel coordinates within+/-1000000000; physical mils within+/-1000000.
 * Physical conversion uses X-DPI for both axes and the acquired positive
 * half-up/negative-towards-zero rounding. Negative pixel starts, empty or
 * disjoint results return original generic condition1; malformed resources
 * return BADVALUE. Plans publish only on success and cannot overlap inputs.
 * copy==0 means the requested pixel rectangle equals the full image. */
uint16_t sc_crop_pixels_plan(const struct tw_page *,const struct sc_crop_rect *,struct sc_crop_plan *);
uint16_t sc_crop_mils_plan(const struct tw_page *,const struct sc_crop_rect *,struct sc_crop_plan *);
/* Canonical rows are tight Gray/RGB/index and DWORD-aligned BW. BW copies
 * the original shifted whole tail byte, including its unused low bits;
 * canonical row padding is zero. Palette ownership is unchanged. Exact
 * in-place pixels and out_page==input are allowed; other overlaps reject
 * before mutation. No allocation, I/O, retained state or OS dependencies. */
uint16_t sc_crop_pixels(const struct tw_page *,const struct sc_crop_rect *,void *,uint32_t,struct tw_page *);
uint16_t sc_crop_mils(const struct tw_page *,const struct sc_crop_rect *,void *,uint32_t,struct tw_page *);
#endif
