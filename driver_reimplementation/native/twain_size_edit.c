/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_size_edit.h"
#if defined(_WIN32)
__declspec(selectany) int _fltused=0;
#endif
_Static_assert(sizeof(struct tz_input)==64,"size input ABI");
_Static_assert(sizeof(struct tz_result)==64,"size result ABI");
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static void copy(void *out,const void *in,uint32_t n) {unsigned char *d=out;const unsigned char *s=in;for(uint32_t i=0;i<n;i++)d[i]=s[i];}
static double stored(double value) {volatile double result=value;return result;}
static int bounded(int32_t n) {return n>=-1000000 && n<=1000000;}
static double converted(double mils,uint16_t unit,uint32_t dpi) {
    if(unit==1)mils=stored(mils*2.54);
    else if(unit==2)mils=stored(mils*72.0);
    else if(unit==3)mils=stored(mils*dpi);
    return stored(mils/1000.0);
}
static double maximum(double value,uint16_t unit,uint32_t dpi,double epsilon) {
    if(unit==1)value=stored(value*2.54);
    else if(unit==2)value=stored(stored(value*72.0)+0.5);
    else if(unit==3)value=stored(value*dpi);
    return stored(value+epsilon);
}
static uint32_t nearest(double value) {
    uint64_t raw=0;copy(&raw,&value,8);int exponent=(int)((raw>>52)&2047)-1023;
    uint32_t whole=exponent<0?0:(uint32_t)(((raw&UINT64_C(0xfffffffffffff))|UINT64_C(0x10000000000000))>>(52-exponent));
    return whole+(stored(value-whole)>=0.5);
}
static int32_t mils(double value,uint16_t unit,uint32_t dpi) {
    value=stored(value*1000.0);
    if(unit==1)value=stored(value/2.54);
    else if(unit==2)value=stored(value/72.0);
    else if(unit==3)value=stored(value/dpi);
    return (int32_t)nearest(value);
}
static uint16_t edit(const struct tz_input *in,const double physical[2],struct tz_result *out) {
    if(!range(in,sizeof(*in)) || !range(out,sizeof(*out)))return TWC_CC_BADVALUE;
    struct tz_input v;copy(&v,in,sizeof(v));
    if(!v.selected_dpi || v.selected_dpi>32767 ||
       v.unit>3 || v.orientation>7 || v.axis>1 || v.constrain>1 ||
       !(v.ratio>0 && v.ratio<=1000000) || !bounded(v.region.left) || !bounded(v.region.top) ||
       !bounded(v.region.right) || !bounded(v.region.bottom) || v.region.left>=v.region.right || v.region.top>=v.region.bottom)return TWC_CC_BADVALUE;
    unsigned odd=v.orientation&1,primary=v.axis^odd,turns=v.orientation&3;
    int flip_x=((turns==2 || turns==3)?1:0)^((v.orientation>>2)&1),flip_y=turns==1 || turns==2;
    double epsilon=v.unit<2?0.01:1.0;
    double minimum=stored((v.unit==0?1.0:v.unit==1?2.54:v.unit==2?72.0:(double)v.selected_dpi)-epsilon);
    double max_x=maximum(physical[0],v.unit,v.selected_dpi,epsilon);
    double max_y=maximum(physical[1],v.unit,v.selected_dpi,epsilon);
    double left=converted(flip_x?v.region.right:v.region.left,v.unit,v.selected_dpi);
    double top=converted(flip_y?v.region.bottom:v.region.top,v.unit,v.selected_dpi);
    if(flip_x)left=stored(max_x-left);
    if(flip_y)top=stored(max_y-top);
    struct tz_result result;unsigned char *bytes=(unsigned char *)&result;for(unsigned i=0;i<sizeof(result);i++)bytes[i]=0;
    result.physical[0]=odd?v.height:v.width;result.physical[1]=odd?v.width:v.height;
    if(v.constrain) {
        if(primary==0)result.physical[1]=odd?stored(result.physical[0]*v.ratio):stored(result.physical[0]/v.ratio);
        else result.physical[0]=odd?stored(result.physical[1]/v.ratio):stored(v.ratio*result.physical[1]);
    }
    double w=result.physical[0],h=result.physical[1],sum=stored(top+h);
    if(sum>max_y && h<max_y && stored(sum-max_y)<0.02)sum=max_y;
    result.valid_width=w>=minimum && w<=max_x && stored(left+w)<=max_x;
    result.valid_height=h>=minimum && h<=max_y && sum<=max_y;
    result.region=v.region;
    unsigned primary_valid=primary?result.valid_height:result.valid_width,secondary_valid=primary?result.valid_width:result.valid_height;
    result.decision=!primary_valid?1:!secondary_valid?(v.constrain?3:2):0;
    if(!result.decision) {
        result.accepted=1;
        double x=stored(stored(w+stored(epsilon*0.5))/max_x),y=stored(stored(h+stored(epsilon*0.5))/max_y);
        result.tracker[0]=odd?y:x;result.tracker[1]=odd?x:y;
        int32_t width=mils(w,v.unit,v.selected_dpi),height=mils(h,v.unit,v.selected_dpi);
        if(flip_x)result.region.left=result.region.right-width;else result.region.right=result.region.left+width;
        if(flip_y)result.region.top=result.region.bottom-height;else result.region.bottom=result.region.top+height;
    }
    copy(out,&result,sizeof(result));return 0;
}
uint16_t tz_edit(const struct tz_input *in,struct tz_result *out) {
    if(!range(in,sizeof(*in)) || !range(out,sizeof(*out)))return TWC_CC_BADVALUE;
    if(!in->source_width || in->source_width>65535 || !in->source_height || in->source_height>65535 || !in->source_dpi || in->source_dpi>32767)return TWC_CC_BADVALUE;
    double physical[2]={stored((double)in->source_width/in->source_dpi),stored((double)in->source_height/in->source_dpi)};
    return edit(in,physical,out);
}
uint16_t tz_edit_physical(const struct tz_input *in,const double *physical,struct tz_result *out) {
    if(!range(in,sizeof(*in)) || !range(physical,16) || !range(out,sizeof(*out)))return TWC_CC_BADVALUE;
    double values[2];copy(values,physical,16);
    if(!(values[0]>0 && values[0]<=65535) || !(values[1]>0 && values[1]<=65535))return TWC_CC_BADVALUE;
    return edit(in,values,out);
}
uint16_t tz_scaled_ratio(uint32_t width,uint32_t height,uint32_t percent,uint16_t orientation,double *out) {
    if(!range(out,8) || !width || width>15000 || !height || height>15000 || !percent || percent>600 || orientation>7)return TWC_CC_BADVALUE;
    uint32_t w=nearest(stored(stored((double)width*percent)/100.0)),h=nearest(stored(stored((double)height*percent)/100.0));
    if(!w || !h)return TWC_CC_BADVALUE;
    double value=orientation&1?stored((double)h/w):stored((double)w/h);copy(out,&value,8);return 0;
}
