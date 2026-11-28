/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_ADAPTIVE_H
#define M1136_SCAN_ADAPTIVE_H
#include "twain_core.h"
/* Independent private RGB24 adaptive palette construction. Not SDK export ABI.
 * Input is top-down BGR24; padding is ignored. maximum1..256, fast0/1.
 * system is NULL/no reservation or a complete source-owned GDI snapshot from
 * twain_core.h. Its reserved count is capped to maximum; first/last OS colors
 * retain the acquired identity merge positions and short-palette truncation.
 * Exact small-color images retain original8-bit colors. Dithering and lookup
 * shortcuts require the free-color interval to begin at index0; a reserved
 * prefix disables those shortcuts. Overflow uses the acquired weighted RGB555
 * box algorithm and emits a raw32768-entry lookup only when that interval
 * begins at0. Other output maps are zero, to select ordinary palette lookup.
 * Empty lookup buckets are zero. Used entries are1..256 eligible-list slots,
 * consumed by ix_dither_init_match. A quantized palette may have unused zero
 * entries while count remains maximum. All unused256 color slots are zero.
 */
struct qa_palette {struct tw_palette palette;uint32_t has_match,dither_required;uint32_t match[32768];};
_Static_assert(sizeof(struct qa_palette)==132108,"Private adaptive palette layout");
/* Caller-owned workspace is4-byte aligned, disjoint from all inputs/output,
 * may be changed on a valid computational failure, and need not be initialized.
 * Output is published only on success. No heap, FP, I/O, mutable global state,
 * retained pointer, source mutation or hidden dependency on the host display.
 * Width/height1..65535, last logical row must fit input_bytes and64MiB.
 * Caller serializes calls and supplies valid non-null buffer ranges.
 */
uint16_t qa_palette_workspace(uint32_t *bytes);
uint16_t qa_palette_build(const unsigned char *bgr,uint32_t input_bytes,uint32_t width,uint32_t height,uint32_t stride,
    uint16_t maximum,uint16_t fast,const struct tw_palette_system *system,struct qa_palette *out,void *workspace,uint32_t capacity);
#endif
