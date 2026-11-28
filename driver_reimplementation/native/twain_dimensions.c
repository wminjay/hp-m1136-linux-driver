/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_dimensions.h"
#if defined(_WIN32)
__declspec(selectany) int _fltused=0;
#endif
_Static_assert(sizeof(double)==8,"binary64 storage");
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static void zero(void *p,uint32_t n) {unsigned char *out=p;for(uint32_t i=0;i<n;i++)out[i]=0;}
static void copy(void *out,const void *in,uint32_t n) {unsigned char *to=out;const unsigned char *from=in;for(uint32_t i=0;i<n;i++)to[i]=from[i];}
static double stored(double value) {volatile double out=value;return out;}
static uint64_t bits(double value) {
    uint64_t out=0;unsigned char *to=(unsigned char *)&out;const unsigned char *from=(const unsigned char *)&value;
    for(unsigned i=0;i<8;i++)to[i]=from[i];
    return out;
}
static uint32_t truncate(double value) {
    uint32_t high=(uint32_t)(bits(value)>>32);int exponent=(int)((high>>20)&2047)-1023;
    if(exponent<0)return 0;
    uint64_t mantissa=(bits(value)&UINT64_C(0xfffffffffffff))|UINT64_C(0x10000000000000);
    return (uint32_t)(mantissa>>(52-exponent));
}
static uint32_t nearest(double value) {uint32_t out=truncate(value);return out+(stored(value-out)>=0.5);}
uint16_t td_plan(uint32_t width,uint32_t height,uint32_t dpi,uint32_t percent,uint16_t unit,uint16_t orientation,uint16_t legal,struct td_values *out) {
    if(!range(out,sizeof(*out)) || !width || width>15000 || !height || height>15000 ||
       !dpi || dpi>32767 || !percent || percent>600 || unit>3 || orientation>7 || legal>1)return TWC_CC_BADVALUE;
    /* SetRotation stores1 for0/180 and0 for+/-90. DDX maps the first
     * numeric field to Height and the second to Width. Keep the asymmetric
     * points snapping in this internal order, then publish logical W/H. */
    if(!(orientation&1)) {uint32_t swap=width;width=height;height=swap;}
    double sw=stored((double)width/1000.0),sh=stored((double)height/1000.0);
    uint32_t mask=0;
    if(unit==1) {sw=stored(sw*2.54);sh=stored(sh*2.54);}
    else if(unit==2) {
        double limit=legal?15.0:11.69;
        if(sw>=stored(limit-0.03))sw=limit;
        if(sh>=8.47)sh=8.5;
        sw=truncate(stored(stored(sw*72.0)+0.5));sh=truncate(stored(stored(sh*72.0)+0.5));mask=3;
    } else if(unit==3) {sw=stored(sw*dpi);sh=stored(sh*dpi);mask=15;}
    double ow=stored(stored(percent*sw)/100.0),oh=stored(stored(percent*sh)/100.0);
    if(unit==3) {sw=nearest(sw);sh=nearest(sh);ow=nearest(ow);oh=nearest(oh);}
    struct td_values result;zero(&result,sizeof(result));result.size[0]=sh;result.size[1]=sw;result.size[2]=oh;result.size[3]=ow;result.integral_mask=mask;copy(out,&result,sizeof(result));return 0;
}
static uint32_t decimal_cent(double value) {
    if(value<0.004)return 0;
    uint64_t raw=bits(value);int exponent=(int)((raw>>52)&2047)-1023;
    unsigned shift=(unsigned)(52-exponent); /* domain implies31..60 */
    uint64_t mantissa=(raw&UINT64_C(0xfffffffffffff))|UINT64_C(0x10000000000000);
    uint64_t mask=(UINT64_C(1)<<shift)-1,remainder=mantissa&mask;
    uint32_t whole=(uint32_t)(mantissa>>shift);unsigned char digit[18];unsigned n=0;int point=0;
    if(whole) {
        unsigned char reverse[8];unsigned count=0;do {reverse[count++]=(unsigned char)(whole%10);whole/=10;}while(whole);
        point=(int)count;while(count)digit[n++]=reverse[--count];
    } else {
        do {remainder*=10;unsigned d=(unsigned)(remainder>>shift);remainder&=mask;if(d) {digit[n++]=(unsigned char)d;break;}point--;}while(1);
    }
    while(n<18) {remainder*=10;digit[n++]=(unsigned char)(remainder>>shift);remainder&=mask;}
    if(digit[17]>=5) {
        unsigned at=17;while(at && digit[at-1]==9)digit[--at]=0;
        if(at)digit[at-1]++;else {digit[0]=1;point++;}
    }
    int count=point+2;if(count<0)return 0;
    uint32_t result=0;for(int i=0;i<count;i++)result=result*10+digit[i];
    if(digit[count]>=5)result++;
    return result;
}
static unsigned unsigned_text(uint32_t value,uint16_t *out) {
    uint16_t reverse[12];unsigned n=0;do {reverse[n++]=(uint16_t)('0'+value%10);value/=10;}while(value);
    for(unsigned i=0;i<n;i++)out[i]=reverse[n-1-i];
    out[n]=0;return n;
}
uint16_t td_format2(double value,uint16_t *out,uint32_t capacity) {
    if(!(value>=0.0 && value<=3000000.0) || !range(out,capacity>24?48:capacity*2))return TWC_CC_BADVALUE;
    uint32_t cent=decimal_cent(value);uint16_t text[24];unsigned n=0;
    if(bits(value)>>63)text[n++]='-'; /* preserve the original negative zero */
    n+=unsigned_text(cent/100,text+n);
    text[n++]='.';text[n++]=(uint16_t)('0'+cent/10%10);text[n++]=(uint16_t)('0'+cent%10);text[n]=0;
    if(capacity<=n)return TWC_CC_BADVALUE;
    for(unsigned i=0;i<=n;i++)out[i]=text[i];
    return 0;
}
uint16_t td_prepare(uint32_t width,uint32_t height,uint32_t dpi,uint32_t percent,uint16_t unit,uint16_t orientation,uint16_t legal,struct td_layout *out) {
    if(!range(out,sizeof(*out)))return TWC_CC_BADVALUE;
    struct td_layout next;zero(&next,sizeof(next));uint16_t cc=td_plan(width,height,dpi,percent,unit,orientation,legal,&next.values);if(cc)return cc;
    for(unsigned i=0;i<4;i++) {
        if(next.values.integral_mask&(1u<<i))unsigned_text(truncate(next.values.size[i]),next.text[i]);
        else {cc=td_format2(next.values.size[i],next.text[i],24);if(cc)return cc;}
    }
    copy(out,&next,sizeof(next));return 0;
}
