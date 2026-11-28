/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_PREVIEW_EDIT_H
#define M1136_SCAN_PREVIEW_EDIT_H
#include "twain_core.h"
#include "scan_edit_pipeline.h"
struct spe_options {uint16_t pixel_type,xfer_mech;int16_t brightness;int32_t contrast;const struct te_list *edits;};
struct spe_layout {uint32_t stride,bytes;uint16_t pixel_type;};
/* Preview-only branch of the original edit pipeline. Input is an immutable,
 * unedited physical Gray8 or RGB24 page. BW stays eight-bit with a threshold
 * palette; indexed-color preview stays RGB until final acquisition. Modified
 * eight-bit palettes use the palette-aware resize path (pixel_type3).
 * Optional owned records supply inversion/RGB prepass and ordered
 * contrast/saturation. Scalar contrast updates a differing record value.
 * Does not allocate, retain pointers or implement the remaining full edit list.
 */
uint16_t spe_plan(const struct tw_page *,const struct spe_options *,struct spe_layout *);
/* All writable objects and immutable input/metadata must be disjoint. Input
 * padding is ignored; output rows are compact. Validation precedes writes.
 * Palette is a complete independent snapshot (count0 for RGB), result leases
 * are NULL, and the caller owns output storage. */
uint16_t spe_prepare(const struct tw_page *,const struct spe_options *,void *,uint32_t,
    struct tw_palette *,struct tw_page *);
/* Full retained-original preview branch: the same prepass, followed by every
 * spatial/color record in order. These convenience entry points treat input
 * height as master height. Output storage covers edit.capacity, including BW
 * intermediate rotations. Workspace is disjoint and caller-owned. The legacy
 * entry points above keep their geometry-free ABI and reject sharpening. */
struct spe_full_layout {struct spe_layout prepass;struct ep_layout edit;};
uint16_t spe_full_plan(const struct tw_page *,const struct spe_options *,struct spe_full_layout *);
uint16_t spe_full_prepare(const struct tw_page *,const struct spe_options *,void *,uint32_t,
    void *,uint32_t,struct tw_palette *,struct tw_page *);
/* Original display path: input is the unedited fitted preview copy; master
 * height is the retained physical image height (0 means no master). Height
 * compensation is recalculated at each sharp record after prior geometry.
 * User records stay immutable. Validate the unscaled records before planning
 * the compensated execution list. Other capacities/aliases follow above. */
uint16_t spe_master_plan(const struct tw_page *,const struct spe_options *,uint32_t,struct spe_full_layout *);
uint16_t spe_master_prepare(const struct tw_page *,const struct spe_options *,uint32_t,void *,uint32_t,
    void *,uint32_t,struct tw_palette *,struct tw_page *);
#endif
