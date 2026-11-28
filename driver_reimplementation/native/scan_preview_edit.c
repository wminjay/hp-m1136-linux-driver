/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_preview_edit.h"
#include "twain_dib.h"
#include "scan_contrast.h"
#include "scan_color_edit.h"
#include "scan_edit_color.h"
#include "scan_edit_order.h"
#include "scan_preview_sharpen.h"
static void zero(void *p,size_t n) {unsigned char *d=p;for(size_t i=0;i<n;i++)d[i]=0;}
static void copy(void *p,const void *q,size_t n) {unsigned char *d=p;const unsigned char *s=q;for(size_t i=0;i<n;i++)d[i]=s[i];}
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlap(const void *a,uint32_t n,const void *b,uint32_t k) {return (uintptr_t)a<(uintptr_t)b+k && (uintptr_t)b<(uintptr_t)a+n;}
static uint16_t prepass_plan(const struct tw_page *p,const struct spe_options *o,struct spe_layout *out) {
    if(!p || !o || !out || !p->data || (p->pixel_type!=1 && p->pixel_type!=2) ||
       !p->width || p->width>65535 || !p->height || p->height>65535 ||
       !p->x_dpi || p->x_dpi>32767 || !p->y_dpi || p->y_dpi>32767 ||
       p->stride<p->width*(p->pixel_type==1?1u:3u) || p->stride>TWC_MIN_BUFFER ||
       p->height>TWC_MAX_PAGE/p->stride || p->bytes!=p->stride*p->height ||
       o->pixel_type>3 || o->xfer_mech>2 || o->brightness< -1000 || o->brightness>1000 || o->contrast< -1000 || o->contrast>1000)return TWC_CC_BADVALUE;
    if(o->edits && !range(o->edits,sizeof(*o->edits)))return TWC_CC_BADVALUE;
    struct ce_levels levels;uint16_t cc=ce_read(o->edits,o->pixel_type,&levels);if(cc)return cc;
    struct te_list records;cc=ec_records(o->edits,o->contrast,&records);if(cc)return cc;
    struct spe_layout result={0};
    result.pixel_type=o->pixel_type>=2?2:o->pixel_type==0 || o->contrast || (o->brightness && o->xfer_mech!=2) || (p->pixel_type==1 && levels.invert==1)?3:1;
    result.stride=p->width*(result.pixel_type==2?3u:1u);
    if(result.stride>TWC_MIN_BUFFER || p->height>TWC_MAX_PAGE/result.stride)return TWC_CC_LOWMEMORY;
    result.bytes=p->height*result.stride;*out=result;return 0;
}
uint16_t spe_plan(const struct tw_page *p,const struct spe_options *o,struct spe_layout *out) {
    if(!out)return TWC_CC_BADVALUE;
    struct spe_layout plan;uint16_t cc=prepass_plan(p,o,&plan);if(cc)return cc;
    if(o->edits)for(uint32_t i=0;i<o->edits->count;i++)if(o->edits->records[i].kind==3 && o->edits->records[i].value)return TWC_CC_CAPUNSUPPORTED;
    *out=plan;return 0;
}
static uint16_t prepare(const struct tw_page *p,const struct spe_options *o,void *output,uint32_t capacity,
    struct tw_palette *palette,struct tw_page *result,int color) {
    struct spe_layout plan;uint16_t cc=color?spe_plan(p,o,&plan):prepass_plan(p,o,&plan);if(cc)return cc;
    const void *ptrs[]={output,palette,result,p->data,p,o,o->edits};const uint32_t sizes[]={plan.bytes,sizeof(*palette),sizeof(*result),p->bytes,sizeof(*p),sizeof(*o),sizeof(struct te_list)};
    if(capacity<plan.bytes)return TWC_CC_BADVALUE;
    for(unsigned i=0;i<7;i++) {
        if(i==6 && !o->edits)continue;
        if(!range(ptrs[i],sizes[i]))return TWC_CC_BADVALUE;
        for(unsigned j=0;j<i;j++)if((j<3 || i<3) && overlap(ptrs[i],sizes[i],ptrs[j],sizes[j]))return TWC_CC_BADVALUE;
    }
    struct ce_levels levels;cc=ce_read(o->edits,o->pixel_type,&levels);if(cc)return cc;
    unsigned char channels[3][256];if(o->pixel_type>=2) {cc=ce_rgb_tables(&levels,channels);if(cc)return cc;}
    struct te_list records;cc=ec_records(o->edits,o->contrast,&records);if(cc)return cc;
    unsigned char brightness[256];uint16_t threshold=0;
    if(o->pixel_type==0)cc=tw_brightness_threshold(o->brightness,&threshold);
    else cc=tw_brightness_table(o->pixel_type>=2?2:1,o->xfer_mech,o->brightness,brightness);
    if(cc)return cc;
    struct tw_palette colors;zero(&colors,sizeof(colors));
    if(plan.pixel_type!=2) {
        colors.count=256;
        for(unsigned i=0;i<256;i++) {
            unsigned base=p->pixel_type==1 && levels.invert==1?255-i:i;
            unsigned char value=o->pixel_type==0?((i>=threshold) != (levels.invert!=0)?255:0):o->xfer_mech==2?(unsigned char)base:brightness[base];
            for(unsigned c=0;c<3;c++)colors.colors[i][c]=value;
        }
    }
    unsigned char *out=output;
    for(uint32_t y=0;y<p->height;y++) {
        const unsigned char *src=p->data+(size_t)y*p->stride;unsigned char *row=out+(size_t)y*plan.stride;
        for(uint32_t x=0;x<p->width;x++) {
            if(plan.pixel_type==2) {
                for(unsigned c=0;c<3;c++)row[3*x+c]=brightness[channels[c][src[p->pixel_type==1?x:3*x+c]]];
            } else {
                unsigned r=p->pixel_type==2?src[3*x]:0,g=p->pixel_type==2?src[3*x+1]:0,b=p->pixel_type==2?src[3*x+2]:0;
                if(levels.invert==1) {r=255-r;g=255-g;b=255-b;}
                unsigned char v=p->pixel_type==1?src[x]:(unsigned char)((2*r+5*g+b+4)/8);
                row[x]=o->pixel_type==1 && o->xfer_mech==2?brightness[v]:v;
            }
        }
    }
    struct tw_page page={out,NULL,plan.bytes,p->width,p->height,plan.stride,p->x_dpi,p->y_dpi,plan.pixel_type};
    if(color && ec_has(&records)) {cc=plan.pixel_type==2?ec_rgb(&page,&records,out,plan.bytes):ec_palette(&colors,&records);if(cc)return cc;}
    copy(palette,&colors,sizeof(colors));copy(result,&page,sizeof(page));return 0;
}
uint16_t spe_prepare(const struct tw_page *p,const struct spe_options *o,void *output,uint32_t capacity,
    struct tw_palette *palette,struct tw_page *result) {return prepare(p,o,output,capacity,palette,result,1);}
static uint16_t preview_records(struct te_list *edits,uint32_t width,uint32_t height,uint32_t master,uint16_t pixel) {
    if(master>65535)return TWC_CC_BADVALUE;
    for(uint32_t i=0;i<edits->count;i++) {
        struct te_record *r=&edits->records[i];
        if(r->kind==5 && (r->value/9000)%2) {uint32_t swap=width;width=height;height=swap;}
        else if(r->kind==3) {int32_t value;uint16_t cc=ps_level(r->value,height,master,pixel,&value);if(cc)return cc;r->value=value;}
    }
    return 0;
}
uint16_t spe_master_plan(const struct tw_page *p,const struct spe_options *o,uint32_t master,struct spe_full_layout *out) {
    if(!range(p,sizeof(*p)) || !range(o,sizeof(*o)) || !range(out,sizeof(*out)))return TWC_CC_BADVALUE;
    struct spe_full_layout plan;uint16_t cc=prepass_plan(p,o,&plan.prepass);if(cc)return cc;
    struct te_list records;cc=ec_records(o->edits,o->contrast,&records);if(cc)return cc;
    struct tw_palette palette;zero(&palette,sizeof(palette));palette.count=plan.prepass.pixel_type==2?0:256;
    struct tw_page page={p->data,NULL,plan.prepass.bytes,p->width,p->height,plan.prepass.stride,p->x_dpi,p->y_dpi,plan.prepass.pixel_type};
    cc=ep_plan(&page,&palette,&records,&plan.edit);if(cc)return cc;
    cc=preview_records(&records,p->width,p->height,master,o->pixel_type);if(cc)return cc;
    cc=ep_plan(&page,&palette,&records,&plan.edit);if(cc)return cc;
    if(overlap(out,sizeof(*out),p,sizeof(*p)) || overlap(out,sizeof(*out),o,sizeof(*o)) ||
       overlap(out,sizeof(*out),p->data,p->bytes) || (o->edits && overlap(out,sizeof(*out),o->edits,sizeof(*o->edits))))return TWC_CC_BADVALUE;
    *out=plan;return 0;
}
uint16_t spe_master_prepare(const struct tw_page *p,const struct spe_options *o,uint32_t master,void *output,uint32_t capacity,
    void *workspace,uint32_t work_capacity,struct tw_palette *palette,struct tw_page *result) {
    struct spe_full_layout plan;uint16_t cc=spe_master_plan(p,o,master,&plan);if(cc)return cc;
    if(capacity<plan.edit.capacity)return TWC_CC_BADVALUE;
    if(plan.edit.workspace && (!workspace || work_capacity<plan.edit.workspace))return TWC_CC_LOWMEMORY;
    const void *ptrs[]={output,workspace,palette,result,p->data,p,o,o->edits};
    const uint32_t sizes[]={plan.edit.capacity,plan.edit.workspace,sizeof(*palette),sizeof(*result),p->bytes,sizeof(*p),sizeof(*o),sizeof(struct te_list)};
    for(unsigned i=0;i<8;i++) {
        if((i==1 && !plan.edit.workspace) || (i==7 && !o->edits))continue;
        if(!range(ptrs[i],sizes[i]))return TWC_CC_BADVALUE;
        for(unsigned j=0;j<i;j++) {
            if((j==1 && !plan.edit.workspace) || (i>=4 && j>=4))continue;
            if(overlap(ptrs[i],sizes[i],ptrs[j],sizes[j]))return TWC_CC_BADVALUE;
        }
    }
    struct te_list records;cc=ec_records(o->edits,o->contrast,&records);if(cc)return cc;
    cc=preview_records(&records,p->width,p->height,master,o->pixel_type);if(cc)return cc;
    struct tw_page page;cc=prepare(p,o,output,capacity,palette,&page,0);if(cc)return cc;
    return ep_apply(&page,palette,&records,output,capacity,workspace,work_capacity,result);
}
uint16_t spe_full_plan(const struct tw_page *p,const struct spe_options *o,struct spe_full_layout *out) {
    if(!range(p,sizeof(*p)))return TWC_CC_BADVALUE;
    return spe_master_plan(p,o,p->height,out);
}
uint16_t spe_full_prepare(const struct tw_page *p,const struct spe_options *o,void *output,uint32_t capacity,
    void *workspace,uint32_t work_capacity,struct tw_palette *palette,struct tw_page *result) {
    if(!range(p,sizeof(*p)))return TWC_CC_BADVALUE;
    return spe_master_prepare(p,o,p->height,output,capacity,workspace,work_capacity,palette,result);
}
