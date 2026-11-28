/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_color.h"
static void copy(void *d,const void *s,uint32_t n) {unsigned char *a=d;const unsigned char *b=s;for(uint32_t i=0;i<n;i++)a[i]=b[i];}
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlap(const void *a,uint32_t na,const void *b,uint32_t nb) {return (uintptr_t)a<(uintptr_t)b+nb && (uintptr_t)b<(uintptr_t)a+na;}
static int conversion(const void *p,uint32_t input,void *out,uint32_t output,uint32_t capacity,uint32_t width) {
    return width && width<=65535 && capacity>=output && range(p,input) && range(out,output) &&
        (p==out || !overlap(p,input,out,output));
}
uint16_t tw_color_gray_to_bgr24(const unsigned char *p,uint32_t width,void *output,uint32_t capacity) {
    if(width>65535 || !conversion(p,width,output,3*width,capacity,width))return TWC_CC_BADVALUE;
    unsigned char *out=output;
    for(uint32_t i=width;i;i--) {unsigned char value=p[i-1];out[3*i-3]=out[3*i-2]=out[3*i-1]=value;}
    return 0;
}
uint16_t tw_color_bw_to_bgr24(const unsigned char *p,uint32_t width,void *output,uint32_t capacity) {
    if(width>65535 || !conversion(p,(width+7)/8,output,3*width,capacity,width))return TWC_CC_BADVALUE;
    unsigned char *out=output;
    for(uint32_t i=width;i;i--) {uint32_t x=i-1;unsigned char value=(p[x/8]&(128u>>(x&7)))?255:0;out[3*x]=out[3*x+1]=out[3*x+2]=value;}
    return 0;
}
uint16_t tw_color_bgr_to_gray8(const unsigned char *p,uint32_t width,void *output,uint32_t capacity) {
    if(width>65535 || !conversion(p,3*width,output,width,capacity,width))return TWC_CC_BADVALUE;
    unsigned char *out=output;
    for(uint32_t x=0;x<width;x++)out[x]=(unsigned char)((p[3*x]+5u*p[3*x+1]+2u*p[3*x+2]+4)/8);
    return 0;
}
uint16_t tw_color_swap24(const unsigned char *p,uint32_t width,void *output,uint32_t capacity) {
    if(width>65535 || !conversion(p,3*width,output,3*width,capacity,width))return TWC_CC_BADVALUE;
    unsigned char *out=output;
    for(uint32_t x=0;x<width;x++) {unsigned char first=p[3*x],middle=p[3*x+1],last=p[3*x+2];out[3*x]=last;out[3*x+1]=middle;out[3*x+2]=first;}
    return 0;
}
enum { DITHER_MAGIC=0x31574454,DITHER_HEADER=16,DITHER_BOUND=50136000 };
static uint32_t word(const unsigned char *p) {uint32_t n;copy(&n,p,4);return n;}
static int32_t signed_word(const unsigned char *p) {int32_t n;copy(&n,p,4);return n;}
static void put(unsigned char *p,uint32_t n) {copy(p,&n,4);}
static void put_signed(unsigned char *p,int32_t n) {copy(p,&n,4);}
uint16_t tw_bw_dither_size(uint32_t width,uint32_t *bytes) {
    if(!bytes || !width || width>65535)return TWC_CC_BADVALUE;
    *bytes=DITHER_HEADER+12*(width+2);return 0;
}
uint16_t tw_bw_dither_init(uint32_t width,void *memory,uint32_t capacity) {
    uint32_t bytes;uint16_t cc=tw_bw_dither_size(width,&bytes);if(cc)return cc;
    if(capacity<bytes || !range(memory,bytes))return TWC_CC_BADVALUE;
    unsigned char *p=memory;for(uint32_t i=0;i<bytes;i++)p[i]=0;
    put(p,DITHER_MAGIC);put(p+4,width);return 0;
}
static int32_t clamp(int32_t v) {return v<0?0:v>255?255:v;}
uint16_t tw_bw_dither_row(const unsigned char *input,uint32_t width,void *output,uint32_t capacity,void *memory,uint32_t state_capacity) {
    uint32_t bytes;uint16_t cc=tw_bw_dither_size(width,&bytes);if(cc)return cc;
    uint32_t n=(width+7)/8;unsigned char *state=memory,*out=output;
    if(capacity<n || state_capacity<bytes || !range(input,3*width) || !range(out,n) || !range(state,bytes) ||
       overlap(input,3*width,out,n) || overlap(input,3*width,state,bytes) || overlap(out,n,state,bytes))return TWC_CC_BADVALUE;
    if(word(state)!=DITHER_MAGIC || word(state+4)!=width || word(state+8)>=65535 || word(state+12))return TWC_CC_BADVALUE;
    /* Checking the opaque state also avoids signed overflow if a caller has
     * changed its contents. Valid 65535-row contexts stay within this bound. */
    for(uint32_t i=DITHER_HEADER;i<bytes;i+=4) {int32_t value=signed_word(state+i);if(value < -DITHER_BOUND || value>DITHER_BOUND)return TWC_CC_BADVALUE;}
    int32_t carry[3];unsigned char *errors[3];
    for(unsigned c=0;c<3;c++) {errors[c]=state+DITHER_HEADER+c*(width+2)*4;carry[c]=signed_word(errors[c]+4)/16;put_signed(errors[c]+4,0);}
    for(uint32_t i=0;i<n;i++)out[i]=0;
    for(uint32_t x=0;x<width;x++) {
        int32_t value[3]={clamp(input[3*x+2]+carry[0]),clamp(input[3*x+1]+carry[1]),clamp(input[3*x]+carry[2])};
        uint32_t bit=(uint32_t)(2*value[0]+5*value[1]+value[2]+4)>>10;
        if(bit)out[x/8]|=(unsigned char)(128u>>(x&7));
        for(unsigned c=0;c<3;c++) {
            int32_t error=value[c]-(int32_t)(255*bit);unsigned char *p=errors[c]+4*x;
            carry[c]=(signed_word(p+8)+7*error)/16;
            put_signed(p+8,error);put_signed(p+4,signed_word(p+4)+5*error);put_signed(p,signed_word(p)+3*error);
        }
    }
    put(state+8,word(state+8)+1);return 0;
}
