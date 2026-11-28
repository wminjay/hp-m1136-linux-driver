/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_edit_color.h"
#include "scan_edit_order.h"
#include "scan_saturation.h"
#include "scan_contrast.h"
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlap(const void *a,uint32_t n,const void *b,uint32_t m) {return (uintptr_t)a<(uintptr_t)b+m && (uintptr_t)b<(uintptr_t)a+n;}
static uint16_t valid(const struct te_list *p,int spatial) {
    if(!range(p,sizeof(*p)) || !te_valid(p))return TWC_CC_BADVALUE;
    for(uint32_t i=0;i<p->count;i++) {
        uint32_t kind=p->records[i].kind;int32_t value=p->records[i].value;
        if((kind==3 || kind==4 || kind==10) && (value< -1000 || value>1000))return TWC_CC_BADVALUE;
        if(kind==6 && value<=0)return TWC_CC_BADVALUE;
        if(kind==3 && value && !spatial)return TWC_CC_CAPUNSUPPORTED;
    }
    return 0;
}
uint16_t ec_records(const struct te_list *p,int32_t contrast,struct te_list *out) {
    if(!range(out,sizeof(*out)) || contrast< -1000 || contrast>1000)return TWC_CC_BADVALUE;
    struct te_list next;
    if(p) {uint16_t cc=valid(p,1);if(cc)return cc;te_copy(&next,p);}else te_reset(&next);
    if(te_get(&next,4,0)!=contrast) {uint16_t cc=te_set(&next,4,contrast,0);if(cc)return cc;}
    te_copy(out,&next);return 0;
}
int ec_has(const struct te_list *p) {
    if(valid(p,1))return 0;
    for(uint32_t i=0;i<p->count;i++)if(p->records[i].kind==10 || ((p->records[i].kind==3 || p->records[i].kind==4) && p->records[i].value))return 1;
    return 0;
}
uint16_t ec_rgb(const struct tw_page *p,const struct te_list *edits,void *output,uint32_t capacity) {
    uint16_t cc=valid(edits,0);if(cc)return cc;
    if(!p || !p->data || !output || p->pixel_type!=2 || !p->width || p->width>65535 || !p->height || p->height>65535 || p->stride<3*p->width || p->stride>TWC_MIN_BUFFER || p->height>TWC_MAX_PAGE/p->stride || p->bytes!=p->height*p->stride || capacity<p->bytes)return TWC_CC_BADVALUE;
    if(!range(p->data,p->bytes) || !range(output,p->bytes) || !range(p,sizeof(*p)) || (p->data!=output && overlap(p->data,p->bytes,output,p->bytes)) || overlap(output,p->bytes,p,sizeof(*p)) || overlap(output,p->bytes,edits,sizeof(*edits)))return TWC_CC_BADVALUE;
    unsigned char *out=output;
    if(p->data!=out)for(uint32_t i=0;i<p->bytes;i++)out[i]=p->data[i];
    uint32_t table[256];
    for(uint32_t i=0;i<edits->count;i++) {
        uint32_t kind=edits->records[i].kind;int32_t value=edits->records[i].value;
        if(kind==4 && value) {
            cc=sc_contrast_table(value,256,table,256);if(cc)return cc;
            for(uint32_t y=0;y<p->height;y++)for(uint32_t x=0;x<3*p->width;x++)out[(size_t)y*p->stride+x]=(unsigned char)table[out[(size_t)y*p->stride+x]];
        } else if(kind==10)for(uint32_t y=0;y<p->height;y++) {cc=ss_rgb8(out+(size_t)y*p->stride,p->width,value,out+(size_t)y*p->stride,p->stride);if(cc)return cc;}
    }
    return 0;
}
uint16_t ec_palette(struct tw_palette *p,const struct te_list *edits) {
    uint16_t cc=valid(edits,0);if(cc)return cc;
    if(!range(p,sizeof(*p)) || !p->count || p->count>256 || overlap(p,sizeof(*p),edits,sizeof(*edits)))return TWC_CC_BADVALUE;
    uint32_t table[256];
    for(uint32_t i=0;i<edits->count;i++) {
        uint32_t kind=edits->records[i].kind;int32_t value=edits->records[i].value;
        if(kind==4 && value) {cc=sc_contrast_table(value,256,table,256);if(cc)return cc;cc=sc_remap_palette4(p->colors,p->count,table,0,p->colors,p->count*4);if(cc)return cc;}
        else if(kind==10) {cc=ss_palette4(p->colors,p->count,value,p->colors,p->count*4);if(cc)return cc;}
    }
    return 0;
}
