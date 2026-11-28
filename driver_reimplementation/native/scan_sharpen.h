/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_SHARPEN_H
#define M1136_SCAN_SHARPEN_H
#include "twain_core.h"
/* Canonical Gray8 or RGB24, original 3x3 edge replication and integer rule.
 * No allocation or retained pointers. Output is in-place or disjoint; row
 * padding is preserved. Nonzero levels require two packed rows of disjoint
 * caller workspace. This component does not convert indexed palettes. */
uint16_t sh_workspace(const struct tw_page *,int32_t,uint32_t *);
uint16_t sh_apply(const struct tw_page *,int32_t,void *,uint32_t,void *,uint32_t);
/* Shared streaming primitive. Three packed rows of 1 or 3 components, width
 * 1..65535; input rows may alias for edge replication. Output is disjoint
 * from every input row. Caller provides the vertically replicated edges. */
uint16_t sh_filter_row(const void *,const void *,const void *,uint32_t,uint32_t,int32_t,void *,uint32_t);
#endif
