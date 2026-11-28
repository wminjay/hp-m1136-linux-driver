/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_color_edit.h"
#include "twain_dib.h"
#include "scan_edit_order.h"
uint16_t ce_read(const struct te_list *p,uint16_t pixel,struct ce_levels *out) {
    if(!out || pixel>3 || (p && !te_valid(p)))return TWC_CC_BADVALUE;
    struct ce_levels levels={0};
    if(p) {
        levels.invert=te_get(p,0,0);
        if(pixel>=2) {levels.red=te_get(p,7,0);levels.green=te_get(p,8,0);levels.blue=te_get(p,9,0);}
    }
    if(levels.red< -1000 || levels.red>1000 || levels.green< -1000 || levels.green>1000 || levels.blue< -1000 || levels.blue>1000)return TWC_CC_BADVALUE;
    out->invert=levels.invert;out->red=levels.red;out->green=levels.green;out->blue=levels.blue;return 0;
}
uint16_t ce_rgb_tables(const struct ce_levels *p,unsigned char out[3][256]) {
    if(!p || !out || p->red< -1000 || p->red>1000 || p->green< -1000 || p->green>1000 || p->blue< -1000 || p->blue>1000)return TWC_CC_BADVALUE;
    uintptr_t a=(uintptr_t)p,b=(uintptr_t)out;
    if(a>UINTPTR_MAX-sizeof(*p) || b>UINTPTR_MAX-768 || (a<b+768 && b<a+sizeof(*p)))return TWC_CC_BADVALUE;
    const int32_t levels[]={p->red,p->green,p->blue};unsigned char table[256];
    for(unsigned c=0;c<3;c++) {
        uint16_t cc=tw_brightness_table(2,0,(int16_t)levels[c],table);if(cc)return cc;
        for(unsigned i=0;i<256;i++)out[c][i]=table[p->invert==1?255-i:i];
    }
    return 0;
}
uint16_t ce_apply_rgb(const struct tw_page *p,const struct ce_levels *levels,void *output,uint32_t capacity) {
    if(!p || !p->data || !levels || !output || p->pixel_type!=2 || !p->width || p->width>65535 || !p->height || p->height>65535 ||
       p->stride<p->width*3 || p->stride>TWC_MIN_BUFFER || p->height>TWC_MAX_PAGE/p->stride || p->bytes!=p->stride*p->height || capacity<p->bytes)return TWC_CC_BADVALUE;
    uintptr_t a=(uintptr_t)p->data,b=(uintptr_t)output,c=(uintptr_t)levels,d=(uintptr_t)p;
    if(a>UINTPTR_MAX-p->bytes || b>UINTPTR_MAX-p->bytes || c>UINTPTR_MAX-sizeof(*levels) || d>UINTPTR_MAX-sizeof(*p) ||
       (a!=b && a<b+p->bytes && b<a+p->bytes) || (b<c+sizeof(*levels) && c<b+p->bytes) || (b<d+sizeof(*p) && d<b+p->bytes))return TWC_CC_BADVALUE;
    unsigned char table[3][256];uint16_t cc=ce_rgb_tables(levels,table);if(cc)return cc;
    unsigned char *out=output;
    for(uint32_t y=0;y<p->height;y++) {
        const unsigned char *row=p->data+(size_t)y*p->stride;unsigned char *target=out+(size_t)y*p->stride;
        for(uint32_t x=0;x<p->width;x++)for(unsigned channel=0;channel<3;channel++)target[3*x+channel]=table[channel][row[3*x+channel]];
        for(uint32_t x=3*p->width;x<p->stride;x++)target[x]=row[x];
    }
    return 0;
}
