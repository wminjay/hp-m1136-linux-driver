/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_sharpen.h"
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlap(const void *a,uint32_t n,const void *b,uint32_t k) {return (uintptr_t)a<(uintptr_t)b+k && (uintptr_t)b<(uintptr_t)a+n;}
static void copy(unsigned char *out,const unsigned char *in,uint32_t n) {for(uint32_t i=0;i<n;i++)out[i]=in[i];}
static void filter(const unsigned char *previous,const unsigned char *current,const unsigned char *next,uint32_t width,uint32_t components,int32_t level,unsigned char *dst) {
    int32_t neighbor=level<0?1:-1;
    int32_t center=level<0?1+71*(level+1000)/999:9+71*(1000-level)/999;
    int32_t divisor=center+8*neighbor;
    for(uint32_t x=0;x<width;x++) {
        uint32_t left=(x?x-1:0)*components,at=x*components,right=(x+1<width?x+1:x)*components;
        for(uint32_t c=0;c<components;c++) {
            int32_t sum=previous[left+c]+previous[at+c]+previous[right+c]+current[left+c]+current[right+c]+next[left+c]+next[at+c]+next[right+c];
            int32_t value=(center*current[at+c]+neighbor*sum)/divisor;
            dst[at+c]=(unsigned char)(value<0?0:value>255?255:value);
        }
    }
}
uint16_t sh_filter_row(const void *previous,const void *current,const void *next,uint32_t width,uint32_t components,int32_t level,void *out,uint32_t capacity) {
    if(!width || width>65535 || (components!=1 && components!=3) || level< -1000 || level>1000)return TWC_CC_BADVALUE;
    uint32_t n=width*components;
    if(capacity<n || !range(previous,n) || !range(current,n) || !range(next,n) || !range(out,n) || overlap(out,n,previous,n) || overlap(out,n,current,n) || overlap(out,n,next,n))return TWC_CC_BADVALUE;
    if(!level)copy(out,current,n);else filter(previous,current,next,width,components,level,out);return 0;
}
static uint16_t layout(const struct tw_page *p,int32_t level,uint32_t *row,uint32_t *need) {
    if(!range(p,sizeof(*p)) || (p->pixel_type!=1 && p->pixel_type!=2) || !p->width || p->width>65535 || !p->height || p->height>65535 || level< -1000 || level>1000)return TWC_CC_BADVALUE;
    uint32_t components=p->pixel_type==2?3u:1u;
    if(p->stride<p->width*components || p->stride>TWC_MIN_BUFFER || p->height>TWC_MAX_PAGE/p->stride || p->bytes!=p->height*p->stride || !range(p->data,p->bytes))return TWC_CC_BADVALUE;
    *row=p->width*components;*need=level?2*(*row):0;return 0;
}
uint16_t sh_workspace(const struct tw_page *p,int32_t level,uint32_t *out) {
    uint32_t row,need;uint16_t cc=layout(p,level,&row,&need);if(cc)return cc;
    if(!range(out,sizeof(*out)) || overlap(out,sizeof(*out),p,sizeof(*p)) || overlap(out,sizeof(*out),p->data,p->bytes))return TWC_CC_BADVALUE;
    *out=need;return 0;
}
uint16_t sh_apply(const struct tw_page *p,int32_t level,void *output,uint32_t capacity,void *workspace,uint32_t work_capacity) {
    uint32_t row,need;uint16_t cc=layout(p,level,&row,&need);if(cc)return cc;
    if(capacity<p->bytes || !range(output,p->bytes) || (output!=p->data && overlap(output,p->bytes,p->data,p->bytes)) || overlap(output,p->bytes,p,sizeof(*p)))return TWC_CC_BADVALUE;
    if(need) {
        if(!workspace || work_capacity<need)return TWC_CC_LOWMEMORY;
        if(!range(workspace,need) || overlap(workspace,need,p->data,p->bytes) || overlap(workspace,need,output,p->bytes) || overlap(workspace,need,p,sizeof(*p)))return TWC_CC_BADVALUE;
    }
    unsigned char *out=output;
    if(output!=p->data)copy(out,p->data,p->bytes);
    if(!level)return 0;
    unsigned char *previous=workspace,*current=previous+row;copy(previous,p->data,row);
    uint32_t components=p->pixel_type==2?3u:1u;
    for(uint32_t y=0;y<p->height;y++) {
        copy(current,p->data+(size_t)y*p->stride,row);
        const unsigned char *next=y+1<p->height?p->data+(size_t)(y+1)*p->stride:current;
        unsigned char *dst=out+(size_t)y*p->stride;
        filter(previous,current,next,p->width,components,level,dst);
        unsigned char *swap=previous;previous=current;current=swap;
    }
    return 0;
}
