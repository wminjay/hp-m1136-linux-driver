/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_IMAGE_FILTER_H
#define M1136_IMAGE_FILTER_H
#include <stddef.h>
#include <stdint.h>
#define IMF_INVALIDARG ((int32_t)0x80070057u)
#define IMF_UNEXPECTED ((int32_t)0x8000ffffu)
#define IMF_NOMEM ((int32_t)0x8007000eu)
enum {IMF_X86=1,IMF_X64=2};
struct imf_tone {float scale,offset,matrix[25];};
struct imf_request {
    int32_t brightness,contrast,rotation,deskew_x,deskew_y,left,top,width,height;
    uint32_t max_output_bytes;
};
struct imf_geometry {int32_t width,height,translate_x,translate_y;float degrees;uint32_t rotate_flip;};
/* Original valid property range; the numeric mode selects x87 or SSE rounding.
 * No pixel quantization is invented here: the Win32 backend passes this exact
 * color matrix to the system GDI+ drawing operation, as the acquired filter did.
 */
int32_t imf_tone(uint32_t,int32_t,int32_t,struct imf_tone *);
/* Pure geometry plan. A zero crop dimension selects original full-image
 * fallback (left becomes zero; top is retained). Deskew arithmetic exceeding
 * the original signed 32-bit squared-distance range is rejected explicitly.
 */
int32_t imf_geometry(const struct imf_request *,uint32_t,uint32_t,struct imf_geometry *);
int32_t imf_status(uint32_t,uint32_t);
#endif
