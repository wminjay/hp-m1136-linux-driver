/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_SHARPEN_INDEXED_H
#define M1136_SCAN_SHARPEN_INDEXED_H
#include "scan_sharpen.h"
/* Palette-aware BW1/Gray8/Index8 sharpening. Normal 256-entry linear gray
 * filters indices directly; other palettes expand colors and use the original
 * mode1 diffusion back to the same palette. Short 8-bit palettes retain the
 * original forced-gray conversion even when their entries are colored.
 * Palette/flags, row padding and BW
 * tail bits are unchanged. Missing palette slots are defined black.
 * No allocation or retained pointers. Workspace is a conservative bound even
 * for linear gray, so preceding palette edits cannot invalidate a plan. */
uint16_t shi_workspace(const struct tw_page *,const struct tw_palette *,int32_t,uint32_t *);
/* Pure conservative nonzero-level stream sizing, independent of palette
 * contents and page addresses; useful when planning intermediate rotations. */
uint16_t shi_stream_workspace(uint32_t,uint16_t,uint32_t *);
uint16_t shi_apply(const struct tw_page *,const struct tw_palette *,int32_t,void *,uint32_t,void *,uint32_t);
#endif
