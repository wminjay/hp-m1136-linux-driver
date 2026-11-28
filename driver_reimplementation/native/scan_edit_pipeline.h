/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_EDIT_PIPELINE_H
#define M1136_SCAN_EDIT_PIPELINE_H
#include "twain_core.h"
struct ep_layout {
    uint32_t width,height,stride,bytes;
    uint32_t capacity,workspace,frame_workspace,spatial_workspace;
    uint32_t x_dpi,y_dpi;
    uint16_t pixel_type;
};
/* Post-prepass edit loop. Mirror, sharpen, contrast, rotation and saturation
 * execute in record order, including duplicates and explicit saturation0.
 * Every mirror record reverses X, including an imported mirror0 record.
 * Inversion, brightness and channel records belong to the preceding prepass;
 * positive output scale metadata is ignored here after the final producer
 * applies it (preview skips scaling). The original list is never changed.
 * Palette entries are BGR+flags; Gray8 may omit a palette for raw sharpening.
 * Color edits and indexed/BW sharpening require a complete palette snapshot.
 * No allocation, I/O, retained pointers or mutable global state. */
uint16_t ep_plan(const struct tw_page *,const struct tw_palette *,const struct te_list *,struct ep_layout *);
/* capacity covers the largest intermediate frame, not just final bytes.
 * Workspace contains a second frame for geometry and reusable spatial state.
 * Output may equal input pixels; every other mutable range is disjoint from
 * all other ranges and immutable input/metadata. Validate the complete plan,
 * capacities and aliases before writing. Result publishes only on success,
 * with a NULL lease. Caller retains responsibility for pixel ownership. */
uint16_t ep_apply(const struct tw_page *,struct tw_palette *,const struct te_list *,void *,uint32_t,
    void *,uint32_t,struct tw_page *);
#endif
