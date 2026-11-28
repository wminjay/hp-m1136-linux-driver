/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_preview_sharpen.h"
#include <float.h>
_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024,"binary64 required");
static double root(double ratio) {
    union {double d;uint64_t u;} bits={.d=ratio};
    int32_t exponent=(int32_t)(bits.u>>52)-1023;
    uint64_t mantissa=(bits.u&UINT64_C(0x000fffffffffffff))|UINT64_C(0x0010000000000000);
    if(exponent%2) {mantissa<<=1;exponent--;}
    uint64_t remainder=0,value=0;
    for(int32_t i=52;i>=0;i--) {
        uint64_t pair=i>=26?(mantissa>>(2*i-52))&3:0;
        remainder=(remainder<<2)|pair;uint64_t trial=(value<<2)|1;value<<=1;
        if(remainder>=trial) {remainder-=trial;value++;}
    }
    /* A midpoint square has a fractional quarter, so the integer remainder
     * cannot be tied. Correct nearest rounding increments iff rem>floorroot. */
    if(remainder>value)value++;
    exponent=exponent/2+1023;
    if(value==UINT64_C(0x0020000000000000)) {value>>=1;exponent++;}
    bits.u=((uint64_t)(uint32_t)exponent<<52)|(value&UINT64_C(0x000fffffffffffff));return bits.d;
}
uint16_t ps_level(int32_t level,uint32_t height,uint32_t master,uint16_t pixel,int32_t *out) {
    if(level< -1000 || level>1000 || !height || height>65535 || master>65535 || pixel>3 ||
       !out || (uintptr_t)out>UINTPTR_MAX-sizeof(*out))return TWC_CC_BADVALUE;
    int32_t result=level;
    if(master && height<master && pixel!=3 && level) {
        volatile double ratio=(double)height/(double)master;
        volatile double effective=(double)level*root(ratio);result=(int32_t)effective;
    }
    *out=result;return 0;
}
