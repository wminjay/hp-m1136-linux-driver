/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_shrink.h"
#include "twain_color.h"
#include "scan_indexed.h"
static void copy(void *to,const void *from,uint32_t n) {unsigned char *d=to;const unsigned char *s=from;for(uint32_t i=0;i<n;i++)d[i]=s[i];}
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlap(const void *a,uint32_t n,const void *b,uint32_t k) {return (uintptr_t)a<(uintptr_t)b+k && (uintptr_t)b<(uintptr_t)a+n;}
static int disjoint(const void *const *p,const uint32_t *n,unsigned count) {
    for(unsigned i=0;i<count;i++) {if(!range(p[i],n[i]))return 0;for(unsigned j=0;j<i;j++)if(overlap(p[i],n[i],p[j],n[j]))return 0;}return 1;
}
static void row(const unsigned char *source,uint32_t width,uint32_t target,uint16_t channels,unsigned char *out) {
    if(width==target) {copy(out,source,width*channels);return;}
    uint32_t step=(width*1024+target/2)/target,whole=step>>10,increment=step&1023;
    uint32_t edge=whole,next=1,leading=1024,fraction=increment,index=0;
    for(uint32_t x=0;x<target;x++) {
        uint32_t sum[3]={0,0,0};
        for(unsigned c=0;c<channels;c++)sum[c]=(uint32_t)source[index*channels+c]*leading;
        index++;
        uint32_t full=next<edge?edge-next:0;
        for(uint32_t k=0;k<full;k++,index++)for(unsigned c=0;c<channels;c++)sum[c]+=(uint32_t)source[index*channels+c]*1024;
        uint32_t divisor=full*1024+leading;
        if(edge<width) {for(unsigned c=0;c<channels;c++)sum[c]+=(uint32_t)source[index*channels+c]*fraction;divisor+=fraction;}
        for(unsigned c=0;c<channels;c++) {uint32_t value=sum[c]/divisor;out[x*channels+c]=(unsigned char)(value>255?255:value);}
        next=edge+1;edge+=whole;leading=1024-fraction;fraction+=increment;
        if(fraction>1023) {fraction-=1024;edge++;}
        if(edge>width)edge=width;
    }
}
uint16_t ss_row8(const unsigned char *source,uint32_t width,uint32_t target,uint16_t channels,unsigned char *out) {
    if(!width || width>65535 || !target || target>width || (channels!=1 && channels!=3))return TWC_CC_BADVALUE;
    uint32_t input=width*channels,output=target*channels;
    if(!range(source,input) || !range(out,output) || overlap(source,input,out,output))return TWC_CC_BADVALUE;
    row(source,width,target,channels,out);return 0;
}
uint16_t ss_output(uint32_t width,uint32_t height,uint16_t pixel,uint32_t *stride,uint32_t *bytes) {
    if(!stride || !bytes || !width || width>65535 || !height || height>65535 || pixel>3)return TWC_CC_BADVALUE;
    uint32_t line=!pixel?(((width+7)/8+3)&~3u):width*(pixel==2?3u:1u);
    if(height>TWC_MAX_PAGE/line)return TWC_CC_BADVALUE;
    *stride=line;*bytes=line*height;return 0;
}
uint16_t ss_workspace(uint32_t source,uint32_t width,uint16_t pixel,uint32_t *bytes) {
    if(!bytes || !source || source>65535 || !width || width>source || pixel>3)return TWC_CC_BADVALUE;
    uint32_t dither=0;uint16_t cc=0;
    if(pixel==0)cc=tw_bw_dither_size(width,&dither);
    if(pixel==3)cc=ix_dither_size(width,&dither);
    if(cc)return cc;
    *bytes=((3*source+3)&~3u)+((3*width+3)&~3u)+12*width+dither;return 0;
}
static int gray(const struct tw_palette *palette) {
    if(palette->count!=256)return 0;
    for(unsigned i=0;i<256;i++)for(unsigned c=0;c<3;c++)if(palette->colors[i][c]!=i)return 0;
    return 1;
}
static uint16_t load(const struct tw_page *page,const struct tw_palette *palette,uint32_t y,uint32_t width,unsigned char *expanded,unsigned char *reduced) {
    const unsigned char *source=page->data+(size_t)y*page->stride;uint16_t cc=0;
    if(page->pixel_type==0)cc=tw_color_bw_to_bgr24(source,page->width,expanded,3*page->width);
    else if(page->pixel_type==1)cc=tw_color_gray_to_bgr24(source,page->width,expanded,3*page->width);
    else if(page->pixel_type==2)cc=tw_color_swap24(source,page->width,expanded,3*page->width);
    else for(uint32_t x=0;x<page->width;x++)copy(expanded+3*x,palette->colors[source[x]],3);
    if(cc)return cc;
    row(expanded,page->width,width,3,reduced);return 0;
}
static uint16_t save(uint16_t pixel,uint32_t width,uint32_t stride,int linear,const unsigned char *row,unsigned char *out,void *state,uint32_t state_bytes) {
    if(!pixel) {
        for(uint32_t x=0;x<stride;x++)out[x]=0;
        return tw_bw_dither_row(row,width,out,stride,state,state_bytes);
    }
    if(pixel==1 || (pixel==3 && linear))return tw_color_bgr_to_gray8(row,width,out,stride);
    if(pixel==2)return tw_color_swap24(row,width,out,stride);
    return ix_dither_row(row,width,out,stride,state,state_bytes);
}
uint16_t ss_resize(const struct tw_page *page,const struct tw_palette *palette,uint32_t width,uint32_t height,
    void *output,uint32_t capacity,void *workspace,uint32_t work_capacity) {
    if(!page || !page->width || page->width>65535 || !page->height || page->height>65535 || width>page->width || height>page->height ||
       page->pixel_type>3 || page->stride>TWC_MAX_PAGE/page->height || page->bytes!=page->stride*page->height)return TWC_CC_BADVALUE;
    uint32_t minimum=!page->pixel_type?(((page->width+7)/8+3)&~3u):page->width*(page->pixel_type==2?3u:1u);
    if(page->stride<minimum || (!page->pixel_type && (page->stride&3)))return TWC_CC_BADVALUE;
    uint32_t stride,bytes,needed;uint16_t cc=ss_output(width,height,page->pixel_type,&stride,&bytes);if(cc)return cc;
    cc=ss_workspace(page->width,width,page->pixel_type,&needed);if(cc)return cc;
    if(capacity<bytes || work_capacity<needed || ((uintptr_t)workspace&3))return TWC_CC_BADVALUE;
    const void *pointers[]={page->data,page,output,workspace,palette};uint32_t sizes[]={page->bytes,sizeof(*page),bytes,needed,sizeof(*palette)};
    if(!disjoint(pointers,sizes,page->pixel_type==3?5:4))return TWC_CC_BADVALUE;
    if(page->pixel_type==3) {
        if(!palette->count || palette->count>256)return TWC_CC_BADVALUE;
        for(uint32_t y=0;y<page->height;y++)for(uint32_t x=0;x<page->width;x++)if(page->data[(size_t)y*page->stride+x]>=palette->count)return TWC_CC_BADVALUE;
    }
    if(width==page->width && height==page->height) {
        uint32_t logical=!page->pixel_type?(width+7)/8:stride;
        for(uint32_t y=0;y<height;y++) {
            unsigned char *target=(unsigned char *)output+(size_t)y*stride;copy(target,page->data+(size_t)y*page->stride,logical);
            if(!page->pixel_type) {if(width&7)target[logical-1]&=(unsigned char)(255u<<(8-(width&7)));for(uint32_t i=logical;i<stride;i++)target[i]=0;}
        }
        return 0;
    }
    unsigned char *expanded=workspace,*reduced=expanded+((3*page->width+3)&~3u);uint32_t *sum=(uint32_t *)(reduced+((3*width+3)&~3u));
    unsigned char *state=(unsigned char *)(sum+3*width);uint32_t state_bytes=needed-(uint32_t)(state-(unsigned char *)workspace);int linear=page->pixel_type==3?gray(palette):0;
    if(!page->pixel_type)cc=tw_bw_dither_init(width,state,state_bytes);
    if(page->pixel_type==3 && !linear)cc=ix_dither_init(width,palette,state,state_bytes);
    if(cc)return cc;
    uint32_t whole=page->height/height,increment=((page->height<<10)/height)&1023;
    uint32_t edge=whole,next=1,leading=1024,fraction=increment,source_y=0;
    for(uint32_t y=0;y<height;y++) {
        if(height==page->height) {cc=load(page,palette,y,width,expanded,reduced);if(cc)return cc;}
        else {
            cc=load(page,palette,source_y,width,expanded,reduced);if(cc)return cc;
            for(uint32_t i=0;i<3*width;i++)sum[i]=(uint32_t)reduced[i]*leading;
            if(source_y+1<page->height)source_y++;
            uint32_t full=next<edge?edge-next:0;
            for(uint32_t k=0;k<full;k++) {
                cc=load(page,palette,source_y,width,expanded,reduced);if(cc)return cc;
                for(uint32_t i=0;i<3*width;i++)sum[i]+=(uint32_t)reduced[i]*1024;
                if(source_y+1<page->height)source_y++;
            }
            cc=load(page,palette,source_y,width,expanded,reduced);if(cc)return cc;
            uint32_t divisor=full*1024+leading;
            if(edge<page->height) {for(uint32_t i=0;i<3*width;i++)sum[i]+=(uint32_t)reduced[i]*fraction;divisor+=fraction;}
            for(uint32_t i=0;i<3*width;i++)reduced[i]=(unsigned char)(sum[i]/divisor);
            next=edge+1;edge+=whole;leading=1024-fraction;fraction+=increment;
            if(fraction>1023) {fraction-=1024;edge++;}
            if(edge>page->height)edge=page->height;
        }
        cc=save(page->pixel_type,width,stride,linear,reduced,(unsigned char *)output+(size_t)y*stride,state,state_bytes);if(cc)return cc;
    }
    return 0;
}
