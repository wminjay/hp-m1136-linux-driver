/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_COLOR_EDIT_H
#define M1136_SCAN_COLOR_EDIT_H
#include "twain_core.h"
struct ce_levels {int32_t invert,red,green,blue;};
/* Original prepass: inversion first, channel intensity only for RGB/indexed
 * output, before quantization, brightness, output scaling and ordered edits. */
uint16_t ce_read(const struct te_list *,uint16_t,struct ce_levels *);
uint16_t ce_rgb_tables(const struct ce_levels *,unsigned char [3][256]);
uint16_t ce_apply_rgb(const struct tw_page *,const struct ce_levels *,void *,uint32_t);
#endif
