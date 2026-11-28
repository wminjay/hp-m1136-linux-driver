/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "image_filter.h"
#if defined(_WIN32)
#define IMF_MATH __declspec(dllimport)
#define IMF_CDECL __cdecl
#else
#define IMF_MATH
#define IMF_CDECL
#endif
IMF_MATH double IMF_CDECL cos(double);
IMF_MATH double IMF_CDECL atan2(double,double);
IMF_MATH double IMF_CDECL sqrt(double);
static float from_bits(uint32_t bits) {union {uint32_t u;float f;} v;v.u=bits;return v.f;}
static uint32_t bits(float f) {union {uint32_t u;float f;} v;v.f=f;return v.u;}
/* Correctly round 0.5 - a*b once. The original x86 x87 product/subtraction
 * fits its 64-bit significand for these valid inputs; x64 rounds the product
 * to binary32 first. Explicit integers preserve that difference on ARM too. */
static float x87_offset(float a,float b) {
    if(b==0.0f)return 0.5f;
    uint32_t aa=bits(a),bb=bits(b);
    uint64_t product=(uint64_t)((aa&0x7fffffu)|0x800000u)*((bb&0x7fffffu)|0x800000u);
    int exponent=(int)(aa>>23)+(int)(bb>>23)-254-46;
    unsigned shift=(unsigned)(-1-exponent),sign=0;
    uint64_t magnitude;
    if(shift==64)magnitude=(UINT64_MAX-product)+1;
    else {uint64_t half=UINT64_C(1)<<shift;sign=product>half;magnitude=sign?product-half:half-product;}
    if(!magnitude)return 0.0f;
    unsigned high=0;for(uint64_t n=magnitude;n>>1;n>>=1)high++;
    uint64_t mantissa;
    if(high>23) {
        unsigned drop=high-23;mantissa=magnitude>>drop;
        uint64_t tail=magnitude&((UINT64_C(1)<<drop)-1),half=UINT64_C(1)<<(drop-1);
        if(tail>half || (tail==half && (mantissa&1)))mantissa++;
        if(mantissa==0x1000000u) {mantissa>>=1;high++;}
    } else mantissa=magnitude<<(23-high);
    return from_bits((sign<<31)|((uint32_t)((int)high+exponent+127)<<23)|((uint32_t)mantissa&0x7fffffu));
}
int32_t imf_tone(uint32_t mode,int32_t brightness,int32_t contrast,struct imf_tone *out) {
    if(!out || (mode!=IMF_X86 && mode!=IMF_X64) || brightness< -1000 || brightness>1000 || contrast< -1000 || contrast>1000)return IMF_INVALIDARG;
    int32_t b=(brightness+1000)/2,c=(contrast+1000)/2;if(b<1)b=1;if(c<1)c=1;
    volatile float black=(float)(1000-b)/1000.0f,level=(float)c/1000.0f;
    if(black>0.95f)black=0.95f;
    if(level>1.0f)level=1.0f;
    float scale;
    if(level>0.5f) {if(level==1.0f)level=0.9999f;volatile float denominator=1.0f-level;scale=0.5f/denominator;}
    else scale=level/0.5f;
    float offset;
    if(mode==IMF_X86)offset=x87_offset(scale,black);
    else {volatile float product=scale*black;offset=0.5f-product;}
    struct imf_tone value;value.scale=scale;value.offset=offset;
    for(unsigned i=0;i<25;i++)value.matrix[i]=0.0f;
    value.matrix[0]=value.matrix[6]=value.matrix[12]=scale;value.matrix[18]=value.matrix[24]=1.0f;
    value.matrix[20]=value.matrix[21]=value.matrix[22]=offset;*out=value;return 0;
}
int32_t imf_geometry(const struct imf_request *r,uint32_t input_width,uint32_t input_height,struct imf_geometry *out) {
    if(!r || !out || !input_width || !input_height || input_width>INT32_MAX || input_height>INT32_MAX ||
       r->rotation<0 || r->rotation>3 || r->deskew_x<0 || r->deskew_y<0 || r->width<0 || r->height<0 || r->max_output_bytes<54)return IMF_INVALIDARG;
    int32_t width=r->width,height=r->height,left=r->left,x=0,y=0;double angle=0;
    if(!width || !height) {left=0;width=(int32_t)input_width;height=(int32_t)input_height;}
    int32_t dx=r->deskew_x,dy=r->deskew_y;
    if(dx && dy) {
        int64_t sum=(int64_t)dx*dx+(int64_t)dy*dy;if(sum>INT32_MAX)return IMF_INVALIDARG;
        double distance=sqrt((double)sum),w,h;
        if(dy<dx) {y=dy;angle=atan2((double)dy,(double)dx);w=distance;h=(double)(height-dy)/cos(angle);}
        else {x=dx;angle=atan2((double)dx,(double)dy);w=(double)(width-dx)/cos(angle);h=distance;angle=1.5707963267948966-angle;}
        if(!(w>=1 && w<=INT32_MAX && h>=1 && h<=INT32_MAX))return IMF_INVALIDARG;
        width=(int32_t)w;height=(int32_t)h;
    }
    int64_t tx= -((int64_t)left+x),ty= -((int64_t)r->top+y);
    if(tx<INT32_MIN || tx>INT32_MAX || ty<INT32_MIN || ty>INT32_MAX)return IMF_INVALIDARG;
    uint32_t rotated_width=(r->rotation&1)?(uint32_t)height:(uint32_t)width;
    uint32_t rotated_height=(r->rotation&1)?(uint32_t)width:(uint32_t)height;
    if(rotated_width>(UINT32_MAX-3)/3)return IMF_NOMEM;
    uint32_t row=(rotated_width*3+3)&~3u;
    if(row>131072 || rotated_height>(r->max_output_bytes-54)/row)return IMF_NOMEM;
    const struct imf_geometry value={width,height,(int32_t)tx,(int32_t)ty,(float)((angle*180.0)/3.141592653589793),r->rotation?(uint32_t)(4-r->rotation):0};
    *out=value;return 0;
}
int32_t imf_status(uint32_t status,uint32_t last_error) {
    switch(status) {
    case 0:return 0;case 2:return IMF_INVALIDARG;case 3:return IMF_NOMEM;
    case 4:return (int32_t)0x8000000au;case 5:return (int32_t)0x8007007au;
    case 6:return (int32_t)0x80004001u;case 7:return (int32_t)last_error<=0?(int32_t)last_error:(int32_t)(0x80070000u|(last_error&65535));
    case 9:return (int32_t)0x80004004u;case 10:return (int32_t)0x80070002u;
    case 12:return (int32_t)0x80070005u;case 13:return (int32_t)0x800707d0u;
    default:return (int32_t)0x80004005u;
    }
}
