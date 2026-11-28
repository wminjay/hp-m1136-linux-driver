/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_preview.h"
#include "scan_shrink.h"
#include "twain_resample.h"
#include "scan_indexed_frame.h"
_Static_assert(sizeof(double)==8,"binary64 storage");
uint16_t tp_zoom_fit(uint32_t sw,uint32_t sh,uint32_t cw,uint32_t ch,struct tp_extent *out) {
    if(!sw || sw>65535 || !sh || sh>65535 || !cw || cw>65535 || !ch || ch>65535 ||
       !out || (uintptr_t)out>UINTPTR_MAX-sizeof(*out))return TWC_CC_BADVALUE;
    struct tp_extent result={(ch*sw+sh/2)/sh,ch};
    if(result.width>INT32_MAX)return TWC_CC_BADVALUE;
    if(result.width>cw) {result.width=cw;result.height=(cw*sh+sw/2)/sw;}
    if(!result.width || !result.height)return TWC_CC_BADVALUE;
    *out=result;return 0;
}
static double stored(double value) {volatile double result=value;return result;}
static uint32_t truncate_positive(double value) {
    /* Bounded positive dimensions need only the high binary64 word. This
     * avoids a freestanding x86 float-to-integer CRT/SSE2 dependency. */
    uint64_t bits=0;unsigned char *to=(unsigned char *)&bits;const unsigned char *from=(const unsigned char *)&value;
    for(unsigned i=0;i<8;i++)to[i]=from[i];
    uint32_t high=(uint32_t)(bits>>32);int exponent=(int)((high>>20)&2047)-1023;
    if(exponent<0)return 0;
    if(exponent>16)return UINT32_MAX;
    return ((high&0xfffff)|0x100000)>>(20-exponent);
}
uint16_t tp_plan(uint32_t sw,uint32_t sh,uint32_t cw,uint32_t ch,uint16_t pixel,struct tp_layout *out) {
    if(!out || !sw || sw>65535 || !sh || sh>65535 || !cw || cw>65535 || !ch || ch>65535 || pixel>3)return TWC_CC_BADVALUE;
    double source=stored((double)sw/sh),client=stored((double)cw/ch);
    double scale=stored(source<=client?(double)ch/sh:(double)cw/sw);
    struct tp_layout result={0};result.width=truncate_positive(stored(sw*scale));result.height=truncate_positive(stored(sh*scale));
    /* CopyBitmapToPreview clones the master before Size. A zero-sized SDK
     * resample fails without replacing that clone, and the caller continues
     * with its copied original dimensions. */
    if(!result.width || !result.height) {result.width=sw;result.height=sh;}
    uint16_t cc=ss_output(result.width,result.height,pixel,&result.stride,&result.bytes);if(cc)return cc;
    if(result.width<=sw && result.height<=sh)cc=ss_workspace(sw,result.width,pixel,&result.workspace);
    else if(result.width>=sw && result.height>=sh) {
        if(pixel==3)cc=si_enlarge_workspace(sw,result.width,&result.workspace);
        else cc=tw_scan_enlarge_workspace(sw,result.width,pixel,&result.workspace);
    } else return TWC_CC_BADVALUE;
    if(cc)return cc;
    *out=result;return 0;
}
uint16_t tp_prepare(const struct tw_page *page,const struct tw_palette *palette,uint32_t cw,uint32_t ch,
    void *output,uint32_t capacity,void *workspace,uint32_t work_capacity) {
    if(!page)return TWC_CC_BADVALUE;
    struct tp_layout plan;uint16_t cc=tp_plan(page->width,page->height,cw,ch,page->pixel_type,&plan);if(cc)return cc;
    if(plan.width<=page->width && plan.height<=page->height)return ss_resize(page,palette,plan.width,plan.height,output,capacity,workspace,work_capacity);
    if(page->pixel_type==3)return si_enlarge(page,palette,plan.width,plan.height,output,capacity,workspace,work_capacity);
    return tw_scan_enlarge(page,plan.width,plan.height,output,capacity,workspace,work_capacity);
}
