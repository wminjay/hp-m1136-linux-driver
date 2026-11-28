/* SPDX-License-Identifier: GPL-2.0-or-later. Internal SDK arithmetic. */
#ifndef M1136_TWAIN_RESAMPLE_H
#define M1136_TWAIN_RESAMPLE_H
#include "twain_core.h"
/* Byte-channel enlargement used by the acquired Size(...,4) RGB path.
 * Channels are 1 or 3. A scalar channel invokes the arithmetic kernel directly;
 * the acquired Gray/BW conversion/palette/dithering pipeline is separate.
 * Horizontal spline storage and intermediate fractions round to binary32.
 * No allocation, I/O, global state, source mutation or overlapping buffers.
 * Compile with contraction disabled (-ffp-contract=off).
 */
uint16_t tw_cubic_workspace(uint32_t,uint32_t,uint16_t,uint32_t *);
uint16_t tw_cubic_row8(const unsigned char *,uint32_t,uint32_t,uint16_t,
                       unsigned char *,float *,float *);
uint16_t tw_cubic_vertical8(const unsigned char *,const unsigned char *,
                            const unsigned char *,const unsigned char *,
                            uint32_t,float,unsigned char *,float *,float *);
/* Packed top-down output, same 8/24-bit format. Enlarges or copies; shrinking
 * uses a different acquired algorithm and is rejected here. Source dimensions
 * and bytes are observations. This helper does not infer acquisition geometry,
 * advertise a DPI, or implement original Gray/BW conversions and dithering. */
uint16_t tw_cubic_enlarge8(const struct tw_page *,uint32_t,uint32_t,void *,uint32_t,void *,uint32_t);
/* Acquired scan enlargement pipeline for canonical RGB24, Gray8 and BW1.
 * RGB/Gray/BW rows are converted to BGR24 before the three-channel spline;
 * results are converted back, with persistent mode1 black/white dithering.
 * Duplicated initial output rows copy the already converted result without
 * advancing dither state. BW output has zero tail/padding, four-byte rows.
 * These pure helpers do not acquire pixels, set DPI or apply image edits. */
uint16_t tw_scan_enlarge_output(uint32_t,uint32_t,uint16_t,uint32_t *,uint32_t *);
uint16_t tw_scan_enlarge_workspace(uint32_t,uint32_t,uint16_t,uint32_t *);
uint16_t tw_scan_enlarge(const struct tw_page *,uint32_t,uint32_t,void *,uint32_t,void *,uint32_t);
#endif
