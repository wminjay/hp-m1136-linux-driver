/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_edit_pipeline.h"
#include "scan_edit_order.h"
#include "scan_edit_color.h"
#include "scan_orientation.h"
#include "scan_sharpen_indexed.h"
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlap(const void *a,uint32_t n,const void *b,uint32_t k) {return (uintptr_t)a<(uintptr_t)b+k && (uintptr_t)b<(uintptr_t)a+n;}
static void copy(unsigned char *out,const unsigned char *in,uint32_t n) {for(uint32_t i=0;i<n;i++)out[i]=in[i];}
static uint16_t orientation(uint32_t kind,int32_t value) {
    if(kind==1)return 4;
    if(kind!=5)return 0;
    int32_t q=(value/9000)%4;return (uint16_t)(q<0?q+4:q);
}
static uint16_t layout(const struct tw_page *p,const struct tw_palette *palette,const struct te_list *edits,struct ep_layout *out) {
    if(!range(p,sizeof(*p)) || !range(edits,sizeof(*edits)) || !te_valid(edits) || p->pixel_type>3 ||
       !p->width || p->width>65535 || !p->height || p->height>65535 ||
       !p->x_dpi || p->x_dpi>32767 || !p->y_dpi || p->y_dpi>32767)return TWC_CC_BADVALUE;
    uint32_t row=p->pixel_type==0?(p->width+7)/8:p->width*(p->pixel_type==2?3u:1u);
    if(p->stride<row || p->stride>TWC_MIN_BUFFER || p->height>TWC_MAX_PAGE/p->stride ||
       p->bytes!=p->height*p->stride || !range(p->data,p->bytes))return TWC_CC_BADVALUE;
    if(palette && (!range(palette,sizeof(*palette)) || palette->count>256 ||
       (p->pixel_type==0 && palette->count!=2)))return TWC_CC_BADVALUE;
    int indexed=p->pixel_type!=2 && palette && palette->count;
    struct ep_layout next={p->width,p->height,p->stride,p->bytes,p->bytes,0,0,0,p->x_dpi,p->y_dpi,p->pixel_type};
    int geometry=0;
    for(uint32_t i=0;i<edits->count;i++) {
        uint32_t kind=edits->records[i].kind;int32_t value=edits->records[i].value;
        if(kind==0 || kind==1) {if(value!=0 && value!=1)return TWC_CC_BADVALUE;}
        else if(kind==5) {if(value< -18000 || value>18000 || value%9000)return TWC_CC_BADVALUE;}
        /* Final scaling is a prepass; preview intentionally ignores it. */
        else if(kind==6) {if(value<=0)return TWC_CC_BADVALUE;}
        else if(value< -1000 || value>1000)return TWC_CC_BADVALUE;
        if(p->pixel_type!=2 && ((kind==4 && value) || kind==10 ||
           (kind==3 && value && p->pixel_type!=1)) && !indexed)return TWC_CC_BADVALUE;
        uint16_t turn=orientation(kind,value);
        if(turn) {
            struct so_layout shape;uint16_t cc=so_plan(next.width,next.height,next.pixel_type,turn,&shape);if(cc)return cc;
            next.width=shape.width;next.height=shape.height;next.stride=shape.stride;next.bytes=shape.bytes;
            if(shape.bytes>next.capacity)next.capacity=shape.bytes;
            if(turn&1) {uint32_t dpi=next.x_dpi;next.x_dpi=next.y_dpi;next.y_dpi=dpi;}
            geometry=1;
        } else if(kind==3 && value) {
            uint32_t need=2*next.width*(next.pixel_type==2?3u:1u);
            if(indexed) {uint16_t cc=shi_stream_workspace(next.width,next.pixel_type,&need);if(cc)return cc;}
            if(need>next.spatial_workspace)next.spatial_workspace=need;
        }
    }
    next.frame_workspace=geometry?next.capacity:0;
    next.workspace=next.frame_workspace+next.spatial_workspace;*out=next;return 0;
}
uint16_t ep_plan(const struct tw_page *p,const struct tw_palette *palette,const struct te_list *edits,struct ep_layout *out) {
    struct ep_layout next;uint16_t cc=layout(p,palette,edits,&next);if(cc)return cc;
    if(!range(out,sizeof(*out)) || overlap(out,sizeof(*out),p,sizeof(*p)) ||
       overlap(out,sizeof(*out),p->data,p->bytes) || overlap(out,sizeof(*out),edits,sizeof(*edits)) ||
       (palette && overlap(out,sizeof(*out),palette,sizeof(*palette))))return TWC_CC_BADVALUE;
    *out=next;return 0;
}
uint16_t ep_apply(const struct tw_page *p,struct tw_palette *palette,const struct te_list *edits,
    void *output,uint32_t capacity,void *workspace,uint32_t work_capacity,struct tw_page *result) {
    struct ep_layout plan;uint16_t cc=layout(p,palette,edits,&plan);if(cc)return cc;
    if(capacity<plan.capacity)return TWC_CC_BADVALUE;
    if(plan.workspace && (!workspace || work_capacity<plan.workspace))return TWC_CC_LOWMEMORY;
    const void *ptrs[]={output,result,palette,workspace,p->data,p,edits};
    const uint32_t sizes[]={plan.capacity,sizeof(*result),sizeof(*palette),plan.workspace,p->bytes,sizeof(*p),sizeof(*edits)};
    for(unsigned i=0;i<7;i++) {
        if((i==2 && !palette) || (i==3 && !plan.workspace))continue;
        if(!range(ptrs[i],sizes[i]))return TWC_CC_BADVALUE;
        for(unsigned j=0;j<i;j++) {
            if((j==2 && !palette) || (j==3 && !plan.workspace) || (i>=4 && j>=4))continue;
            if(i==4 && j==0 && output==p->data)continue;
            if(overlap(ptrs[i],sizes[i],ptrs[j],sizes[j]))return TWC_CC_BADVALUE;
        }
    }
    if(output!=p->data)copy(output,p->data,p->bytes);
    struct tw_page page=*p;page.data=output;page.lease=NULL;
    unsigned char *other=workspace,*spatial=plan.workspace?(unsigned char *)workspace+plan.frame_workspace:NULL;
    for(uint32_t i=0;i<edits->count;i++) {
        uint32_t kind=edits->records[i].kind;int32_t value=edits->records[i].value;
        uint16_t turn=orientation(kind,value);
        if(turn) {
            struct so_layout shape;cc=so_plan(page.width,page.height,page.pixel_type,turn,&shape);if(cc)return cc;
            cc=so_apply(&page,turn,other,plan.capacity);if(cc)return cc;
            other=(unsigned char *)page.data;page.data=other==output?(unsigned char *)workspace:output;
            page.width=shape.width;page.height=shape.height;page.stride=shape.stride;page.bytes=shape.bytes;
            if(turn&1) {uint32_t dpi=page.x_dpi;page.x_dpi=page.y_dpi;page.y_dpi=dpi;}
        } else if(kind==3 && value) {
            cc=page.pixel_type!=2 && palette && palette->count?
                shi_apply(&page,palette,value,(void *)page.data,plan.capacity,spatial,plan.spatial_workspace):
                sh_apply(&page,value,(void *)page.data,plan.capacity,spatial,plan.spatial_workspace);
            if(cc)return cc;
        } else if((kind==4 && value) || kind==10) {
            struct te_list single;te_reset(&single);(void)te_add(&single,kind,value);
            cc=page.pixel_type==2?ec_rgb(&page,&single,(void *)page.data,plan.capacity):ec_palette(palette,&single);if(cc)return cc;
        }
    }
    if(page.data!=output)copy(output,page.data,page.bytes);
    page.data=output;*result=page;return 0;
}
