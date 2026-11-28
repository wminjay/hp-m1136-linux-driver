/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_saturation.h"
static unsigned hue(unsigned high,unsigned low,int h) {
    if(h<0)h+=255;else if(h>=256)h-=255;
    if(h<42) {unsigned value=low+((high-low)*(unsigned)h*6)/255;return value>255?255:value;}
    if(h<127)return high;
    if(h<170) {unsigned value=low+((high-low)*(170-(unsigned)h)*6)/255;return value>255?255:value;}
    return low;
}
static void pixel(unsigned b,unsigned g,unsigned r,int32_t delta,unsigned char *out) {
    unsigned hi=b>g?b:g;if(r>hi)hi=r;
    unsigned lo=b<g?b:g;if(r<lo)lo=r;
    unsigned sum=hi+lo,light=sum/2,sat=0;int angle=0;
    if(hi!=lo) {
        unsigned difference=hi-lo;sat=difference*255/(light>127?510-sum:sum);
        if(sat) {
            int denominator=(int)(6*difference);
            if(hi==r)angle=((int)g-(int)b)*255/denominator;
            else if(hi==g)angle=((int)b-(int)r)*255/denominator+85;
            else angle=((int)r-(int)g)*255/denominator+170;
            if(angle<0)angle+=255;
        }
    }
    int32_t product=(int32_t)sat*delta;
    int32_t shifted=product>=0?product/256:-((-product+255)/256);
    int32_t value=(int32_t)sat+shifted;if(value<0)value=0;else if(value>255)value=255;
    if(!value) {out[0]=out[1]=out[2]=(unsigned char)light;return;}
    unsigned s=(unsigned)value;
    hi=light<128?(s+255)*light/255:light+s-s*light/255;if(hi>255)hi=255;
    lo=2*light-hi;
    out[0]=(unsigned char)hue(hi,lo,angle-85);out[1]=(unsigned char)hue(hi,lo,angle);out[2]=(unsigned char)hue(hi,lo,angle+85);
}
static uint16_t valid(const void *in,uint32_t count,int32_t level,void *output,uint32_t capacity,unsigned components) {
    if(!in || !output || !count || count>TWC_MAX_PAGE/components || level< -1000 || level>1000)return TWC_CC_BADVALUE;
    uint32_t n=count*components;uintptr_t a=(uintptr_t)in,b=(uintptr_t)output;
    if(capacity<n || a>UINTPTR_MAX-n || b>UINTPTR_MAX-n || (a!=b && a<b+n && b<a+n))return TWC_CC_BADVALUE;
    return 0;
}
uint16_t ss_rgb8(const void *in,uint32_t count,int32_t level,void *output,uint32_t capacity) {
    uint16_t cc=valid(in,count,level,output,capacity,3);if(cc)return cc;
    const unsigned char *src=in;unsigned char *out=output;int32_t delta=(level*255+500)/1000;
    for(uint32_t i=0;i<count;i++) {unsigned char bgr[3];pixel(src[3*i+2],src[3*i+1],src[3*i],delta,bgr);out[3*i]=bgr[2];out[3*i+1]=bgr[1];out[3*i+2]=bgr[0];}
    return 0;
}
uint16_t ss_palette4(const void *in,uint32_t count,int32_t level,void *output,uint32_t capacity) {
    if(count>256)return TWC_CC_BADVALUE;
    uint16_t cc=valid(in,count,level,output,capacity,4);if(cc)return cc;
    const unsigned char *src=in;unsigned char *out=output;int32_t delta=(level*255+500)/1000;
    for(uint32_t i=0;i<count;i++) {unsigned char bgr[3];unsigned char flags=src[4*i+3];pixel(src[4*i],src[4*i+1],src[4*i+2],delta,bgr);out[4*i]=bgr[0];out[4*i+1]=bgr[1];out[4*i+2]=bgr[2];out[4*i+3]=flags;}
    return 0;
}
