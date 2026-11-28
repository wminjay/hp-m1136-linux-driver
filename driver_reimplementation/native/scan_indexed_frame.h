/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_INDEXED_FRAME_H
#define M1136_SCAN_INDEXED_FRAME_H
#include "twain_core.h"
/* Independent private frame helpers, not acquired SDK/C++ ABI.
 * Conversion input is top-down BGR24 (unlike tw_page's canonical RGB24).
 * selector1002=fixed256,1004=identity adaptive,other=web256. Only1004 reads
 * system. Palette/count and required/optional dithering follow constructors.
 * Output is packed index8. Exact input==output is allowed, partial alias is
 * rejected. Source is otherwise immutable. The complete palette publishes
 * only on success; output/work may change on a valid computation error.
 * No heap, I/O, retained pointers or mutable globals. Caller serializes calls.
 */
uint16_t si_convert_workspace(uint32_t width,uint32_t *bytes);
uint16_t si_convert(const unsigned char *bgr,uint32_t input_bytes,uint32_t width,uint32_t height,uint32_t stride,
    uint32_t selector,const struct tw_palette_system *system,unsigned char *out,uint32_t capacity,
    struct tw_palette *palette,void *workspace,uint32_t work_capacity);
/* Palette-aware acquired cubic enlargement. This private API accepts a
 * tw_page with pixel_type3 and packed/padded index8; it does not enable type3
 * in public TWAIN/capture. Palette count1..256, all source indices<count.
 * Ascending linear256-gray bypasses palette dithering, as acquired. Other
 * palettes expand to BGR24, use the shared three-channel spline, then mode1
 * quantize using the same palette and a fresh cache (no constructor map).
 * Duplicate initial rows copy converted indices without advancing errors.
 * Source/palette are immutable; all buffers and descriptors are disjoint.
 * No shrinking. Width/height1..65535, input/output each <=64MiB. Workspace
 * must be4-byte aligned. No partial output on preflight validation failure.
 * Acquired short canonical palette quantizers can emit indices above count;
 * those indices are not clamped. A later input must satisfy the input domain.
 * Compile all spline code with -ffp-contract=off.
 */
uint16_t si_enlarge_workspace(uint32_t source_width,uint32_t width,uint32_t *bytes);
uint16_t si_enlarge(const struct tw_page *,const struct tw_palette *,uint32_t width,uint32_t height,
    unsigned char *out,uint32_t capacity,void *workspace,uint32_t work_capacity);
#endif
