/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_PREVIEW_H
#define M1136_TWAIN_PREVIEW_H
#include "twain_core.h"
struct tp_layout {uint32_t width,height,stride,bytes,workspace;};
struct tp_extent {uint32_t width,height;};
/* SDK window ZOOM_FIT destination, using positive Win32 MulDiv rounding.
 * This changes only the draw rectangle; it never resamples image pixels. */
uint16_t tp_zoom_fit(uint32_t,uint32_t,uint32_t,uint32_t,struct tp_extent *);
/* Independent preview preparation, not the SDK ABI or a native window.
 * Fit follows the acquired x86 routine at canonical 53-bit precision: compare
 * aspect ratios, store a binary64 scale, truncate both scaled dimensions.
 * It can enlarge. If a dimension truncates to zero, the SDK rejects Size and
 * the caller retains its preceding full-sized master copy. Bounds1..65535,
 * each page<=64MiB. Compile with -ffp-contract=off. Plan publishes on success.
 */
uint16_t tp_plan(uint32_t,uint32_t,uint32_t,uint32_t,uint16_t,struct tp_layout *);
/* Same format and palette as input. Caller owns independent output/work;
 * source/page/used palette/output/work must be disjoint. No heap, retained pointers,
 * scan acquisition, DPI changes, image edits or OS calls. BW tail/padding are
 * canonical zero; other rows are packed. Input remains immutable. A valid
 * computation can change output/work; preflight failures do not change them.
 * The caller queries tp_plan for the resulting shape. Index quantization
 * retains the existing short-palette quirks; it does not clamp output indices.
 */
uint16_t tp_prepare(const struct tw_page *,const struct tw_palette *,uint32_t,uint32_t,
    void *,uint32_t,void *,uint32_t);
#endif
