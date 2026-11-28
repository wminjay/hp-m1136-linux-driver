/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "image_filter_raw.h"
#define IFR_FAIL ((int32_t)0x80004005u)
static uint32_t u32(const unsigned char *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static void put(unsigned char *p,uint32_t n) {for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(n>>(8*i));}
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static int32_t dpi_to_ppm(uint32_t mode,uint32_t n,int32_t *out) {
    if(mode==IMF_X86) {uint64_t product=(uint64_t)n*10320609u;product>>=18;if(product>INT32_MAX)return IMF_INVALIDARG;*out=(int32_t)product;}
    else {volatile float input=(float)n,result=input*0x1.3af5c2p+5f;if(result>=2147483648.0f)return IMF_INVALIDARG;*out=(int32_t)result;}
    return 0;
}
static int32_t ppm_to_dpi(uint32_t mode,int32_t n) {
    if(mode==IMF_X86) {
        uint64_t numerator=(uint64_t)(n<0?-(int64_t)n:n)<<18,divisor=UINT64_C(10320609)<<31;uint32_t quotient=0;
        for(uint32_t bit=0x80000000u;bit;bit>>=1,divisor>>=1)if(numerator>=divisor) {numerator-=divisor;quotient|=bit;}
        return n<0?-(int32_t)quotient:(int32_t)quotient;
    }
    volatile float input=(float)n,result=input/0x1.3af5c2p+5f;return (int32_t)result;
}
int32_t ifr_header(uint32_t mode,uint32_t direction,const unsigned char *in,unsigned char *out) {
    if(!in||!out||(mode!=IMF_X86 && mode!=IMF_X64))return IMF_INVALIDARG;
    if(direction==IFR_RAW_TO_BMP) {
        if(u32(in)!=0x57415257 || u32(in+4)!=0x10000 || u32(in+8)!=80 || u32(in+32)!=24 || u32(in+36)!=3 ||
           in[44]!=8 || in[45]!=8 || in[46]!=8 || u32(in+52) || u32(in+76))return IFR_FAIL;
        uint32_t w=u32(in+20),h=u32(in+24);int32_t x,y;
        if(!w||!h||w>INT32_MAX||h>INT32_MAX)return IMF_INVALIDARG;
        int32_t hr=dpi_to_ppm(mode,u32(in+12),&x);if(hr<0)return hr;
        hr=dpi_to_ppm(mode,u32(in+16),&y);if(hr<0)return hr;
        zero(out,54);out[0]='B';out[1]='M';put(out+2,14);put(out+10,54);put(out+14,40);put(out+18,w);
        put(out+22,u32(in+60)==2?h:(uint32_t)(-(int32_t)h));out[26]=1;out[28]=24;put(out+34,u32(in+68));put(out+38,(uint32_t)x);put(out+42,(uint32_t)y);
        return 0;
    }
    if(direction!=IFR_BMP_TO_RAW)return IMF_INVALIDARG;
    uint32_t w=u32(in+18),h=u32(in+22);
    if(in[0]!='B'||in[1]!='M'||u32(in+10)!=54||u32(in+14)!=40||!w||!h||w>INT32_MAX/3u||h>INT32_MAX||
       in[26]!=1||in[27]||in[28]!=24||in[29]||u32(in+30))return IFR_FAIL;
    zero(out,80);put(out,0x57415257);put(out+4,0x10000);put(out+8,80);
    put(out+12,(uint32_t)ppm_to_dpi(mode,(int32_t)u32(in+38)));put(out+16,(uint32_t)ppm_to_dpi(mode,(int32_t)u32(in+42)));
    put(out+20,w);put(out+24,h);put(out+28,w*3);put(out+32,24);put(out+36,3);put(out+40,6);out[44]=out[45]=out[46]=8;
    /* Acquired converters wrote biSizeImage to BOTH PhotometricInterp and
     * RawDataSize; retained here, along with tight row length and BGR payload.
     */
    put(out+56,u32(in+34));put(out+60,2);put(out+64,80);put(out+68,u32(in+34));return 0;
}
