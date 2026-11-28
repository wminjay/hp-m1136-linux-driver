/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_sharpen_indexed.h"
#include "scan_indexed.h"
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlap(const void *a,uint32_t n,const void *b,uint32_t k) {return (uintptr_t)a<(uintptr_t)b+k && (uintptr_t)b<(uintptr_t)a+n;}
static void copy(unsigned char *d,const unsigned char *s,uint32_t n) {for(uint32_t i=0;i<n;i++)d[i]=s[i];}
uint16_t shi_stream_workspace(uint32_t width,uint16_t pixel,uint32_t *out) {
    if(!range(out,4) || (pixel!=0 && pixel!=1 && pixel!=3))return TWC_CC_BADVALUE;
    uint32_t state;uint16_t cc=ix_dither_size(width,&state);if(cc)return cc;
    *out=state+12*width+(pixel==0?width:0);return 0;
}
static uint16_t layout(const struct tw_page *p,const struct tw_palette *palette,int32_t level,uint32_t *state,uint32_t *need) {
    if(!range(p,sizeof(*p)) || !range(palette,sizeof(*palette)) || !palette->count || palette->count>256 || (p->pixel_type!=0 && p->pixel_type!=1 && p->pixel_type!=3) || (p->pixel_type==0 && palette->count!=2) || !p->width || p->width>65535 || !p->height || p->height>65535 || level< -1000 || level>1000)return TWC_CC_BADVALUE;
    uint32_t row=p->pixel_type==0?(p->width+7)/8:p->width;
    if(p->stride<row || p->stride>TWC_MIN_BUFFER || p->height>TWC_MAX_PAGE/p->stride || p->bytes!=p->height*p->stride || !range(p->data,p->bytes))return TWC_CC_BADVALUE;
    uint16_t cc=ix_dither_size(p->width,state);if(cc)return cc;
    if(level)return shi_stream_workspace(p->width,p->pixel_type,need);
    *need=0;return 0;
}
uint16_t shi_workspace(const struct tw_page *p,const struct tw_palette *palette,int32_t level,uint32_t *out) {
    uint32_t state,need;uint16_t cc=layout(p,palette,level,&state,&need);if(cc)return cc;
    if(!range(out,4) || overlap(out,4,p,sizeof(*p)) || overlap(out,4,palette,sizeof(*palette)) || overlap(out,4,p->data,p->bytes))return TWC_CC_BADVALUE;
    *out=need;return 0;
}
static int linear(const struct tw_palette *palette) {
    if(palette->count!=256)return 0;
    for(unsigned i=0;i<256;i++)for(unsigned c=0;c<3;c++)if(palette->colors[i][c]!=i)return 0;
    return 1;
}
static void expand(const struct tw_page *p,const struct tw_palette *palette,uint32_t y,unsigned char *out) {
    const unsigned char *row=p->data+(size_t)y*p->stride;
    for(uint32_t x=0;x<p->width;x++) {
        unsigned index=p->pixel_type==0?(row[x>>3]>>(7-(x&7)))&1u:row[x];
        if(p->pixel_type!=0 && palette->count<256) {
            /* Original IsGrayScaleBitmap returns class3 for every short 8-bit
             * palette, including colored ones. ImageProcess then reads gray. */
            unsigned value=index<palette->count?(palette->colors[index][0]+5u*palette->colors[index][1]+2u*palette->colors[index][2]+4)/8:0;
            out[3*x]=out[3*x+1]=out[3*x+2]=(unsigned char)value;
        } else for(unsigned c=0;c<3;c++)out[3*x+c]=index<palette->count?palette->colors[index][c]:0;
    }
}
uint16_t shi_apply(const struct tw_page *p,const struct tw_palette *palette,int32_t level,void *output,uint32_t capacity,void *workspace,uint32_t work_capacity) {
    uint32_t state,need;uint16_t cc=layout(p,palette,level,&state,&need);if(cc)return cc;
    if(capacity<p->bytes || !range(output,p->bytes) || (output!=p->data && overlap(output,p->bytes,p->data,p->bytes)) || overlap(output,p->bytes,p,sizeof(*p)) || overlap(output,p->bytes,palette,sizeof(*palette)))return TWC_CC_BADVALUE;
    if(need) {
        if(!workspace || work_capacity<need)return TWC_CC_LOWMEMORY;
        if(!range(workspace,need) || overlap(workspace,need,p->data,p->bytes) || overlap(workspace,need,output,p->bytes) || overlap(workspace,need,p,sizeof(*p)) || overlap(workspace,need,palette,sizeof(*palette)))return TWC_CC_BADVALUE;
    }
    if(!level) {if(output!=p->data)copy(output,p->data,p->bytes);return 0;}
    if(p->pixel_type!=0 && linear(palette)) {struct tw_page gray=*p;gray.pixel_type=1;return sh_apply(&gray,level,output,capacity,workspace,work_capacity);}
    cc=ix_dither_init(p->width,palette,workspace,state);if(cc)return cc;
    if(output!=p->data)copy(output,p->data,p->bytes);
    uint32_t bytes=3*p->width;unsigned char *previous=(unsigned char *)workspace+state,*current=previous+bytes,*next=current+bytes,*filtered=next+bytes,*indices=filtered+bytes,*out=output;
    expand(p,palette,0,current);copy(previous,current,bytes);expand(p,palette,p->height>1?1:0,next);
    for(uint32_t y=0;y<p->height;y++) {
        cc=sh_filter_row(previous,current,next,p->width,3,level,filtered,bytes);if(cc)return cc;
        unsigned char *row=out+(size_t)y*p->stride,*target=p->pixel_type==0?indices:row;
        cc=ix_dither_row(filtered,p->width,target,p->width,workspace,state);if(cc)return cc;
        if(p->pixel_type==0)for(uint32_t x=0;x<p->width;x++) {unsigned char mask=(unsigned char)(128u>>(x&7));if(target[x]&1)row[x>>3]|=mask;else row[x>>3]&=(unsigned char)~mask;}
        if(y+1<p->height) {
            unsigned char *swap=previous;previous=current;current=next;next=swap;
            expand(p,palette,y+2<p->height?y+2:p->height-1,next);
        }
    }
    return 0;
}
