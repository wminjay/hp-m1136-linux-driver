/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_indexed_frame.h"
#include "scan_adaptive.h"
#include "scan_indexed.h"
#include "twain_resample.h"
#include "twain_color.h"
enum { SI_CONVERT_WORK=132108+2099204 };
static void copy(void *out,const void *input,uint32_t n) {unsigned char *d=out;const unsigned char *s=input;for(uint32_t i=0;i<n;i++)d[i]=s[i];}
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlap(const void *a,uint32_t n,const void *b,uint32_t k) {return (uintptr_t)a<(uintptr_t)b+k && (uintptr_t)b<(uintptr_t)a+n;}
static int disjoint(const void *const *p,const uint32_t *n,unsigned count) {
    for(unsigned i=0;i<count;i++) {if(!range(p[i],n[i]))return 0;for(unsigned j=0;j<i;j++)if(overlap(p[i],n[i],p[j],n[j]))return 0;}return 1;
}
uint16_t si_convert_workspace(uint32_t width,uint32_t *bytes) {
    if(!bytes || !width || width>65535)return TWC_CC_BADVALUE;
    *bytes=SI_CONVERT_WORK;return 0;
}
uint16_t si_convert(const unsigned char *input,uint32_t input_bytes,uint32_t width,uint32_t height,uint32_t stride,
    uint32_t selector,const struct tw_palette_system *system,unsigned char *out,uint32_t capacity,
    struct tw_palette *palette,void *workspace,uint32_t work_capacity) {
    if(!width || width>65535 || !height || height>65535 || stride<3*width)return TWC_CC_BADVALUE;
    uint64_t span=(uint64_t)(height-1)*stride+3*width;uint64_t pixels=(uint64_t)width*height;
    if(span>TWC_MAX_PAGE || span>input_bytes || pixels>TWC_MAX_PAGE || pixels>capacity || work_capacity<SI_CONVERT_WORK || ((uintptr_t)workspace&3))return TWC_CC_BADVALUE;
    uint32_t size=(uint32_t)span,bytes=(uint32_t)pixels;
    const void *ptrs[]={out,palette,workspace};const uint32_t sizes[]={bytes,sizeof(*palette),SI_CONVERT_WORK};
    if(!range(input,size) || !disjoint(ptrs,sizes,3) || (input!=out && overlap(input,size,out,bytes)) ||
       overlap(input,size,palette,sizeof(*palette)) || overlap(input,size,workspace,SI_CONVERT_WORK))return TWC_CC_BADVALUE;
    if(selector==1004 && system && (!range(system,sizeof(*system)) || system->reserved>256 || overlap(system,sizeof(*system),out,bytes) ||
       overlap(system,sizeof(*system),palette,sizeof(*palette)) || overlap(system,sizeof(*system),workspace,SI_CONVERT_WORK)))return TWC_CC_BADVALUE;
    struct qa_palette *built=workspace;unsigned char *scratch=(unsigned char *)workspace+sizeof(*built);uint16_t cc;
    if(selector==1004)cc=qa_palette_build(input,input_bytes,width,height,stride,256,0,system,built,scratch,2099204);
    else {cc=selector==1002?ix_palette_fixed(8,&built->palette):ix_palette_web(&built->palette);built->has_match=0;built->dither_required=1;}
    if(cc)return cc;
    uint32_t state_bytes;cc=ix_dither_size(width,&state_bytes);if(cc)return cc;
    if(built->dither_required) {cc=ix_dither_init_match(width,&built->palette,built->has_match?built->match:NULL,scratch,2099204);if(cc)return cc;}
    for(uint32_t y=0;y<height;y++) {
        const unsigned char *line=input+(size_t)y*stride;unsigned char *target=out+(size_t)y*width;
        if(built->dither_required) {cc=ix_dither_row(line,width,target,width,scratch,state_bytes);if(cc)return cc;}
        else for(uint32_t x=0;x<width;x++) {uint16_t index;cc=ix_palette_nearest(&built->palette,line[3*x+2],line[3*x+1],line[3*x],&index);if(cc)return cc;target[x]=(unsigned char)index;}
    }
    copy(palette,&built->palette,sizeof(*palette));return 0;
}
uint16_t si_enlarge_workspace(uint32_t source,uint32_t width,uint32_t *bytes) {
    if(!bytes)return TWC_CC_BADVALUE;
    uint32_t base,dither;uint16_t cc=tw_cubic_workspace(source,width,3,&base);if(cc)return cc;
    cc=ix_dither_size(width,&dither);if(cc)return cc;
    *bytes=base+((3*source+3)&~3u)+((3*width+3)&~3u)+dither;return 0;
}
static float stored(double value) {volatile float f=(float)value;return f;}
static uint32_t initial_copies(float step) {
    double value=0.5/(double)step;uint64_t bits;copy(&bits,&value,8);uint32_t high=(uint32_t)(bits>>32);int exponent=(int)((high>>20)&2047)-1023;
    return exponent<0?0:((high&0xfffff)|0x100000)>>(20-exponent);
}
static int linear_gray(const struct tw_palette *palette) {
    if(palette->count!=256)return 0;
    for(uint32_t i=0;i<256;i++)for(unsigned c=0;c<3;c++)if(palette->colors[i][c]!=i)return 0;
    return 1;
}
static uint16_t load(const struct tw_page *page,const struct tw_palette *palette,uint32_t y,uint32_t width,
    unsigned char *expanded,unsigned char *out,float *d,float *aux) {
    const unsigned char *source=page->data+(size_t)y*page->stride;
    for(uint32_t x=0;x<page->width;x++)copy(expanded+3*x,palette->colors[source[x]],3);
    return tw_cubic_row8(expanded,page->width,width,3,out,d,aux);
}
uint16_t si_enlarge(const struct tw_page *page,const struct tw_palette *palette,uint32_t width,uint32_t height,
    unsigned char *out,uint32_t capacity,void *workspace,uint32_t work_capacity) {
    if(!page || !palette || page->pixel_type!=3 || !palette->count || palette->count>256 || !page->height || page->height>65535 ||
       height<page->height || height>65535 || page->stride<page->width || page->stride>TWC_MAX_PAGE/page->height || page->bytes!=page->stride*page->height)return TWC_CC_BADVALUE;
    uint32_t needed;uint16_t cc=si_enlarge_workspace(page->width,width,&needed);if(cc)return cc;
    if(height>TWC_MAX_PAGE/width || capacity<width*height || work_capacity<needed || ((uintptr_t)workspace&3))return TWC_CC_BADVALUE;
    const void *ptrs[]={page->data,palette,page,out,workspace};const uint32_t sizes[]={page->bytes,sizeof(*palette),sizeof(*page),width*height,needed};
    if(!disjoint(ptrs,sizes,5))return TWC_CC_BADVALUE;
    for(uint32_t y=0;y<page->height;y++)for(uint32_t x=0;x<page->width;x++)if(page->data[(size_t)y*page->stride+x]>=palette->count)return TWC_CC_BADVALUE;
    uint32_t base;cc=tw_cubic_workspace(page->width,width,3,&base);if(cc)return cc;
    unsigned char *w=workspace;float *d=(float *)w,*aux=d+3*page->width;w+=24*page->width;
    uint32_t padded=(3*width+3)&~3u;unsigned char *rows[4];
    for(unsigned i=0;i<4;i++) {rows[i]=w;w+=padded;}
    float *left=(float *)w,*right=left+3*width;
    unsigned char *expanded=(unsigned char *)workspace+base,*converted=expanded+((3*page->width+3)&~3u),*state=converted+((3*width+3)&~3u);
    uint32_t state_bytes=needed-(uint32_t)(state-(unsigned char *)workspace);int gray=linear_gray(palette);
    if(!gray) {cc=ix_dither_init(width,palette,state,state_bytes);if(cc)return cc;}
    for(unsigned i=0;i<4;i++) {uint32_t y=i<2?0:i-1;if(y>=page->height)y=page->height-1;cc=load(page,palette,y,width,expanded,rows[i],d,aux);if(cc)return cc;}
    float step=stored((double)page->height/height),fraction=0;uint32_t source_y=0;
    for(uint32_t y=0;y<height;y++) {
        cc=tw_cubic_vertical8(rows[0],rows[1],rows[2],rows[3],3*width,fraction,converted,left,right);if(cc)return cc;
        unsigned char *target=out+(size_t)y*width;
        cc=gray?tw_color_bgr_to_gray8(converted,width,target,width):ix_dither_row(converted,width,target,width,state,state_bytes);if(cc)return cc;
        if(!y) {uint32_t repeat=initial_copies(step);while(repeat && y+1<height) {copy(out+(size_t)(y+1)*width,target,width);y++;repeat--;}}
        fraction=stored((double)fraction+step);
        if(fraction>=1) {
            fraction=stored((double)fraction-1);if(source_y+1<page->height)source_y++;
            unsigned char *old=rows[0];rows[0]=rows[1];rows[1]=rows[2];rows[2]=rows[3];rows[3]=old;
            uint32_t next=source_y+2;if(next>=page->height)next=page->height-1;cc=load(page,palette,next,width,expanded,rows[3],d,aux);if(cc)return cc;
        }
    }
    return 0;
}
