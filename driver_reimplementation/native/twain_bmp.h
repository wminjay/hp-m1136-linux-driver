/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_BMP_H
#define M1136_TWAIN_BMP_H
#include "twain_core.h"
/* Streaming 24-bit BMP, including its 14-byte file header. Gray is expanded
 * equally into B/G/R, matching the original file-save request for 24 BPP.
 * The sink must synchronously consume the supplied bytes before returning.
 * The encoder stops at the first nonzero sink result and never resends it.
 */
uint16_t tw_bmp_size(const struct tw_page *,uint32_t *,uint32_t *);
uint16_t tw_bmp_encode(const struct tw_page *,void *,uint32_t,void *,uint16_t (*)(void *,const void *,uint32_t));
/* Optional BGR palette for BW/Gray index expansion; NULL is canonical. */
uint16_t tw_bmp_palette_size(const struct tw_page *,const struct tw_palette *,uint32_t *,uint32_t *);
uint16_t tw_bmp_palette_encode(const struct tw_page *,const struct tw_palette *,void *,uint32_t,void *,uint16_t (*)(void *,const void *,uint32_t));
#endif
