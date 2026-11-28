/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_SIZE_EDIT_H
#define M1136_TWAIN_SIZE_EDIT_H
#include "twain_selection.h"
/* Original Size-page selection W/H focus commit, after numeric parsing.
 * Units0..3: inch, cm, points, pixels. Orientation: clockwise turns0..3
 * and mirror bit4. Axis0/1 is the logical Width/Height control. Source
 * dimensions/resolution describe the unedited selected bitmap. Selected
 * DPI is the coupled X/Y setting; ratio is the separately retained logical
 * W/H ratio. It is not the preview tracker's pixel ratio.
 *
 * A successful API call returns the original validation/commit decision.
 * Decisions1/3 request the original range/aspect error;2 is its silent
 * rejection. Rejection retains the supplied rectangle. Accepted rectangles
 * are signed physical mils, including the original tolerance overruns. A
 * caller must separately apply its acquisition/bed resource policy. This
 * function does not authorize or perform acquisition, parse text, display
 * errors, or resize the actual pixel tracker. Tracker factors describe the
 * original SetWidthAndHeight call, in logical display-axis order.
 *
 * No allocation, I/O, CRT, retained state or FP-control changes. Canonical
 * binary64 operations; compile with contraction disabled. Bad structure
 * inputs return BADVALUE with output unchanged. Both structures are64 bytes.
 */
struct tz_input {
    uint32_t source_width,source_height,source_dpi,selected_dpi;
    struct ts_rect region;
    uint16_t unit,orientation,axis,constrain;
    double ratio,width,height;
};
struct tz_result {
    double physical[2],tracker[2];
    struct ts_rect region;
    uint32_t accepted,decision,valid_width,valid_height;
};
uint16_t tz_edit(const struct tz_input *,struct tz_result *);
/* No-selected-bitmap branch: supply the already converted physical inch
 * bounds from the source TW_FIX32 capabilities. The source pixel dimensions
 * and source_dpi fields are ignored. Other input/result rules are identical. */
uint16_t tz_edit_physical(const struct tz_input *,const double *,struct tz_result *);
/* Retained logical W/H ratio from the original percent-scaled MILS rectangle.
 * Width/height1..15000, percent1..600, orientation0..7. Rounded zero extents
 * return BADVALUE, avoiding an undefined UI ratio; original UI presets and
 * accepted Size selections have positive rounded extents. */
uint16_t tz_scaled_ratio(uint32_t,uint32_t,uint32_t,uint16_t,double *);
#endif
