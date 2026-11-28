/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_SELECTION_H
#define M1136_TWAIN_SELECTION_H
#include "twain_core.h"
struct ts_rect {int32_t left,top,right,bottom;};
/* Independent preview geometry. Map follows acquired233e0 and its signed
 * half-up/truncate rule, at canonical binary64 precision. Five scalar inputs
 * are source max/min/value, target min/max. Inputs within +/-1000000, distinct
 * source ends; result must fit int32. Output publishes only on success.
 * No allocation/OS/retained state. Compile with -ffp-contract=off. */
uint16_t ts_map(int32_t,int32_t,int32_t,int32_t,int32_t,int32_t *);
uint16_t ts_extent(uint32_t,uint32_t,uint32_t,uint32_t *,uint32_t *);
/* Unrotated/non-mirrored acquired tracker mapping, one-pixel inset, and
 * resize-vs-translation width/height retention. Bounds are the rendered image
 * rectangle, not the whole gray pane; physical dimensions are observed pixels
 * times1000/X-DPI for the legacy extent helper. Mapping also accepts retained
 * normalized receiver extents up to15000mils, including an odd extra mil at
 * a bed edge. Prior pairs may be NULL
 * together for a resize. Logical regions are clamped to observed extent. */
uint16_t ts_to_tracker(const struct ts_rect *,uint32_t,uint32_t,const struct tw_rect_mils *,struct ts_rect *);
uint16_t ts_from_tracker(const struct ts_rect *,uint32_t,uint32_t,const struct ts_rect *,const struct ts_rect *,const struct tw_rect_mils *,struct tw_rect_mils *);
/* Canonical clockwise turns0..3 plus source-X mirror mask0x4, values0..7.
 * Physical regions remain in the unrotated scanner coordinate system. The
 * acquired original retains physical translation width/height only at0deg;
 * rotated paths map both endpoints anew. Bounds include the native offset. */
uint16_t ts_to_oriented(const struct ts_rect *,uint32_t,uint32_t,const struct tw_rect_mils *,uint16_t,struct ts_rect *);
uint16_t ts_from_oriented(const struct ts_rect *,uint32_t,uint32_t,const struct ts_rect *,const struct ts_rect *,const struct tw_rect_mils *,uint16_t,struct tw_rect_mils *);
/* Acquired non-constrained CImgSelTracker adjustment. clip is already inset;
 * min width/height are rounded image width/8.5 and height/11.69. Minimums take
 * precedence after clipping, as in the original. handle0..7 corners/edges,
 * handle8 movement, -1 outside. Rectangles and all intermediate values bounded
 * to +/-1000000; caller supplies a candidate before adjustment. */
uint16_t ts_minimum(const struct ts_rect *,uint32_t *,uint32_t *);
uint16_t ts_adjust(const struct ts_rect *,uint32_t,uint32_t,unsigned,struct ts_rect *);
/* Original constrained tracker adjustment. Ratio is captured from a positive
 * tracker width/height when the constraint is enabled, then remains stable
 * during a gesture. Edge handles expand evenly around the old center before
 * clipping; corners derive width from height. Minima may override clipping. */
uint16_t ts_adjust_constrained(const struct ts_rect *,uint32_t,uint32_t,unsigned,uint32_t,uint32_t,struct ts_rect *);
/* Original CPictWnd numeric SetWidthAndHeight: round each full image-bounds
 * extent times its factor, retain current left/top, set right/bottom to
 * left/top-1+rounded extent. No normalization or clipping; a tiny factor can
 * produce a degenerate/inverted result. Current coordinates need not be an
 * ordered rectangle. Input coordinates within+/-1000000, finite factors
 * within+/-1000000, output must fit int32. Atomic on structural failure. */
uint16_t ts_numeric_resize(const struct ts_rect *,const struct ts_rect *,const double *,struct ts_rect *);
int ts_hit(const struct ts_rect *,int32_t,int32_t);
uint16_t ts_handle(const struct ts_rect *,unsigned,struct ts_rect *);
/* Independent fixed-decimal inch controls, up to3 decimal places. Reject
 * ambiguity/overflow/negative/extra characters; result <=15000mils. */
uint16_t ts_parse_mils(const uint16_t *,uint32_t,uint32_t *);
uint16_t ts_format_mils(uint32_t,uint16_t *,uint32_t);
#endif
