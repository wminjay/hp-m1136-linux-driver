/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_orientation.h"
uint16_t so_plan(uint32_t w,uint32_t h,uint16_t pixel,uint16_t orientation,struct so_layout *out) {
    if(!out || !w || !h || w>65535 || h>65535 || pixel>3 || orientation>7)return TWC_CC_BADVALUE;
    struct so_layout p;p.width=orientation&1?h:w;p.height=orientation&1?w:h;
    p.stride=pixel==0?(((p.width+7)/8)+3)&~3u:p.width*(pixel==2?3:1);
    if(p.stride>16384 || p.height>TWC_MAX_PAGE/p.stride)return TWC_CC_LOWMEMORY;
    p.bytes=p.stride*p.height;*out=p;return 0;
}
uint16_t so_apply(const struct tw_page *p,uint16_t orientation,unsigned char *out,uint32_t capacity) {
    if(!p || !out || !p->data)return TWC_CC_BADVALUE;
    struct so_layout plan;uint16_t cc=so_plan(p->width,p->height,p->pixel_type,orientation,&plan);if(cc)return cc;
    uint32_t line=p->pixel_type==0?(p->width+7)/8:p->width*(p->pixel_type==2?3:1);
    if(!p->stride || p->stride<line || p->stride>16384 || p->bytes>TWC_MAX_PAGE || p->height>p->bytes/p->stride || capacity<plan.bytes)return TWC_CC_BADVALUE;
    uintptr_t source=(uintptr_t)p->data,target=(uintptr_t)out;
    if(p->bytes>UINTPTR_MAX-source || capacity>UINTPTR_MAX-target || (source<target+capacity && target<source+p->bytes))return TWC_CC_BADVALUE;
    for(uint32_t i=0;i<plan.bytes;i++)out[i]=0;
    unsigned q=orientation&3,channels=p->pixel_type==2?3:1;
    for(uint32_t y=0;y<p->height;y++)for(uint32_t x=0;x<p->width;x++) {
        uint32_t a=orientation&4?p->width-1-x:x,dx,dy;
        if(q==0) {dx=a;dy=y;}else if(q==1) {dx=p->height-1-y;dy=a;}else if(q==2) {dx=p->width-1-a;dy=p->height-1-y;}else {dx=y;dy=p->width-1-a;}
        const unsigned char *row=p->data+(size_t)y*p->stride;unsigned char *dest=out+(size_t)dy*plan.stride;
        if(p->pixel_type==0) {if(row[x/8]&(128u>>(x&7)))dest[dx/8]|=(unsigned char)(128u>>(dx&7));}
        else for(unsigned c=0;c<channels;c++)dest[dx*channels+c]=row[x*channels+c];
    }
    return 0;
}
uint16_t so_turn(uint16_t orientation,int direction,uint16_t *out) {
    if(!out || orientation>7 || (direction!=1 && direction!=-1))return TWC_CC_BADVALUE;
    *out=(uint16_t)((orientation&4)|(((int)(orientation&3)+direction+4)&3));return 0;
}
uint16_t so_mirror(uint16_t orientation,uint16_t *out) {
    if(!out || orientation>7)return TWC_CC_BADVALUE;
    *out=(uint16_t)(((orientation^4)&4)|((4-(orientation&3))&3));return 0;
}
