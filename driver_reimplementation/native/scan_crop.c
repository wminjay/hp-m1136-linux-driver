/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_crop.h"
#if defined(_WIN32)
__declspec(selectany) int _fltused=0;
#endif
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlaps(const void *a,uint32_t n,const void *b,uint32_t m) {return (uintptr_t)a<(uintptr_t)b+m && (uintptr_t)b<(uintptr_t)a+n;}
static int rect_domain(const struct sc_crop_rect *r,int32_t limit) {
    return range(r,sizeof(*r)) && r->left>=-limit && r->left<=limit && r->top>=-limit && r->top<=limit && r->right>=-limit && r->right<=limit && r->bottom>=-limit && r->bottom<=limit;
}
static int page_valid(const struct tw_page *p) {
    if(!p || !range(p,sizeof(*p)) || !p->data || !p->width || p->width>65535 || !p->height || p->height>65535 ||
       p->pixel_type>3 || !p->x_dpi || p->x_dpi>32767 || !p->y_dpi || p->y_dpi>32767)return 0;
    uint32_t logical=p->pixel_type==0?(p->width+7)/8:p->width*(p->pixel_type==2?3u:1u);
    if(p->stride<logical || p->stride>TWC_MIN_BUFFER || (p->pixel_type==0 && ((p->stride&3) || p->stride<((logical+3)&~3u))) ||
       p->height>TWC_MAX_PAGE/p->stride || p->bytes!=p->stride*p->height || !range(p->data,p->bytes))return 0;
    return 1;
}
uint16_t sc_crop_receiver(uint32_t width,uint32_t rows,uint32_t dpi,const struct sc_crop_rect *defaults,struct sc_crop_rect *out) {
    if(!width || width>65535 || !rows || rows>65535 || !dpi || dpi>32767 || !rect_domain(defaults,1000000) || !range(out,sizeof(*out)))return TWC_CC_BADVALUE;
    int32_t w=(int32_t)(width*1000/dpi),h=(int32_t)(rows*1000/dpi),dw=defaults->right-defaults->left,dh=defaults->bottom-defaults->top;
    int32_t x=dw<w?(w-dw)/2:0,y=dh<h?(h-dh)/2:0;
    struct sc_crop_rect result={x,0,w-x,h-2*y};*out=result;return 0;
}
static uint16_t plan(const struct tw_page *p,const struct sc_crop_rect *r,struct sc_crop_plan *out) {
    if(!page_valid(p) || !rect_domain(r,1000000000))return TWC_CC_BADVALUE;
    if(r->left<0 || r->top<0 || r->left>=r->right || r->top>=r->bottom)return 1;
    int32_t right=r->right<(int32_t)p->width?r->right:(int32_t)p->width,bottom=r->bottom<(int32_t)p->height?r->bottom:(int32_t)p->height;
    if(right<=r->left || bottom<=r->top)return 1;
    struct sc_crop_plan result;result.pixels=*r;result.clipped=(struct sc_crop_rect){r->left,r->top,right,bottom};
    result.width=(uint32_t)(right-r->left);result.height=(uint32_t)(bottom-r->top);
    result.stride=p->pixel_type==0?(((result.width+7)/8+3)&~3u):result.width*(p->pixel_type==2?3u:1u);
    result.bytes=result.stride*result.height;result.copy=r->left || r->top || r->right!=(int32_t)p->width || r->bottom!=(int32_t)p->height;
    *out=result;return 0;
}
static int plan_target(const struct tw_page *p,const struct sc_crop_rect *r,struct sc_crop_plan *out) {
    return range(out,sizeof(*out)) && range(p,sizeof(*p)) && range(r,sizeof(*r)) &&
        !overlaps(out,sizeof(*out),p,sizeof(*p)) && !overlaps(out,sizeof(*out),r,sizeof(*r)) &&
        (!page_valid(p) || !overlaps(out,sizeof(*out),p->data,p->bytes));
}
uint16_t sc_crop_pixels_plan(const struct tw_page *p,const struct sc_crop_rect *r,struct sc_crop_plan *out) {
    if(!plan_target(p,r,out))return TWC_CC_BADVALUE;
    struct sc_crop_plan result;uint16_t cc=plan(p,r,&result);if(!cc)*out=result;return cc;
}
static uint16_t physical(const struct tw_page *p,const struct sc_crop_rect *r,struct sc_crop_rect *out) {
    if(!page_valid(p) || !rect_domain(r,1000000))return TWC_CC_BADVALUE;
    int32_t values[4]={r->left,r->top,r->right,r->bottom},pixels[4];volatile double scale=(double)p->x_dpi/1000.0;
    for(unsigned i=0;i<4;i++) {volatile double value=(double)values[i]*scale;pixels[i]=(int32_t)value;if(value-(double)pixels[i]>=0.5)pixels[i]++;}
    *out=(struct sc_crop_rect){pixels[0],pixels[1],pixels[2],pixels[3]};return 0;
}
uint16_t sc_crop_mils_plan(const struct tw_page *p,const struct sc_crop_rect *r,struct sc_crop_plan *out) {
    if(!plan_target(p,r,out))return TWC_CC_BADVALUE;
    struct sc_crop_rect pixels;uint16_t cc=physical(p,r,&pixels);struct sc_crop_plan result;if(!cc)cc=plan(p,&pixels,&result);if(!cc)*out=result;return cc;
}
static uint16_t apply(const struct tw_page *p,const struct sc_crop_rect *rect,const struct sc_crop_plan *plan,void *output,uint32_t capacity,struct tw_page *out) {
    if(capacity<plan->bytes || !range(output,plan->bytes) || !range(out,sizeof(*out)) ||
       (output!=p->data && overlaps(output,plan->bytes,p->data,p->bytes)) ||
       overlaps(output,plan->bytes,p,sizeof(*p)) || overlaps(output,plan->bytes,rect,sizeof(*rect)) ||
       overlaps(out,sizeof(*out),p->data,p->bytes) || overlaps(out,sizeof(*out),output,plan->bytes) ||
       (out!=p && overlaps(out,sizeof(*out),p,sizeof(*p))) || overlaps(out,sizeof(*out),rect,sizeof(*rect)))return TWC_CC_BADVALUE;
    struct tw_page result=*p;const unsigned char *source=p->data;unsigned char *destination=output;
    uint32_t x=(uint32_t)plan->clipped.left,y0=(uint32_t)plan->clipped.top;
    for(uint32_t y=0;y<plan->height;y++) {
        const unsigned char *row=source+(y0+y)*p->stride;unsigned char *target=destination+y*plan->stride;
        if(p->pixel_type==0) {
            uint32_t shift=x&7,start=x/8,count=(plan->width+shift+7)/8,logical=(plan->width+7)/8;
            for(uint32_t i=0;i<logical;i++) {unsigned value=row[start+i];if(shift)value=(value<<shift)|(i+1<count?row[start+i+1]>>(8-shift):0);target[i]=(unsigned char)value;}
            for(uint32_t i=logical;i<plan->stride;i++)target[i]=0;
        } else {
            uint32_t start=x*(p->pixel_type==2?3u:1u);for(uint32_t i=0;i<plan->stride;i++)target[i]=row[start+i];
        }
    }
    result.data=output;result.width=plan->width;result.height=plan->height;result.stride=plan->stride;result.bytes=plan->bytes;*out=result;return 0;
}
uint16_t sc_crop_pixels(const struct tw_page *p,const struct sc_crop_rect *r,void *output,uint32_t capacity,struct tw_page *out) {
    struct sc_crop_plan result;uint16_t cc=plan(p,r,&result);return cc?cc:apply(p,r,&result,output,capacity,out);
}
uint16_t sc_crop_mils(const struct tw_page *p,const struct sc_crop_rect *r,void *output,uint32_t capacity,struct tw_page *out) {
    struct sc_crop_rect pixels;uint16_t cc=physical(p,r,&pixels);struct sc_crop_plan result;if(!cc)cc=plan(p,&pixels,&result);return cc?cc:apply(p,r,&result,output,capacity,out);
}
