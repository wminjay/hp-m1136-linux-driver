/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_contrast.h"
#include <stddef.h>
/* Integer transition magnitudes for trunc(5.34 * 1.5^log2(128*m/1000)).
 * Derived at 100 decimal digits from the acquired binary64 constants;
 * all 1..1000 magnitudes are >=0.0000788 away from an integer boundary.
 * Freeze the integer result, avoiding host log/pow/FPU rounding variation.
 * Reproduce with analysis/reimplementation/scan-contrast reference evidence. */
static const uint16_t cut_at[]={0,1,2,3,5,7,10,13,16,20,23,27,32,36,41,46,51,57,63,69,75,82,88,95,102,110,117,125,133,141,150,158,167,176,185,195,204,214,224,234,245,255,266,277,288,299,311,322,334,346,358,370,383,396,408,421,435,448,461,475,489,503,517,531,546,561,575,590,605,621,636,652,668,684,700,716,732,749,765,782,799,816,834,851,869,886,904,922,941,959,977,996};
static int domain(uint32_t n) {return n>=2 && n<=65536 && !(n&(n-1));}
static int span(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlap(const void *a,uint32_t an,const void *b,uint32_t bn) {
    return (uintptr_t)a<(uintptr_t)b+bn && (uintptr_t)b<(uintptr_t)a+an;
}
static void interval(uint32_t *table,uint32_t start,uint32_t end,uint32_t low,uint32_t high) {
    uint32_t length=end-start;
    for(uint32_t i=0;i<length;i++) {
        /* The acquired RemapInterval uses Win32 MulDiv, with nearest/half-up
         * rounding. The maximum numerator plus half fits in uint32_t here. */
        uint32_t value=(i*(high-low)+length/2)/length;
        if(value>high)value=high;
        table[start+i]=low+value;
    }
}
uint16_t sc_contrast_table(int32_t value,uint32_t n,uint32_t *table,uint32_t capacity) {
    if(value< -1000 || value>1000 || !domain(n) || capacity<n ||
       !span(table,n*4) || ((uintptr_t)table&3))return 10;
    if(!value) {for(uint32_t i=0;i<n;i++)table[i]=i;return 0;}
    uint32_t magnitude=(uint32_t)(value<0?-value:value),cut=0;
    for(uint32_t i=1;i<sizeof(cut_at)/sizeof(cut_at[0]) && magnitude>=cut_at[i];i++)cut=i;
    uint32_t low=(magnitude*128+2000)/4000,high=256-cut;
    if(high<low)high=low;
    low*=n>>8;high*=n>>8;
    if(value<0)interval(table,0,n,low,high);
    else {interval(table,0,low,0,0);interval(table,low,high,0,n);interval(table,high,n,n-1,n-1);}
    return 0;
}
uint16_t sc_signed_lut(uint32_t *table,uint32_t n,uint32_t capacity) {
    if(!domain(n) || capacity<n || !span(table,n*4) || ((uintptr_t)table&3))return 10;
    for(uint32_t i=0;i<n;i++)if(table[i]>=n)return 10;
    uint32_t half=n/2;
    for(uint32_t i=0;i<half;i++) {
        uint32_t a=table[i],b=table[i+half];
        table[i]=(b+half)&(n-1);table[i+half]=(a+half)&(n-1);
    }
    return 0;
}
static uint16_t remap(const void *source,uint32_t samples,const uint32_t *table,
                       uint32_t n,void *output,uint32_t capacity,uint32_t unit) {
    if(!samples || samples>64u*1024*1024/unit || !domain(n) || (unit==1 && n!=256) ||
       !span(source,samples*unit) || !span(output,samples*unit) || !span(table,n*4) ||
       ((uintptr_t)table&3) || (unit==2 && (((uintptr_t)source|(uintptr_t)output)&1)) ||
       capacity<samples*unit)return 10;
    uint32_t bytes=samples*unit;
    if((source!=output && overlap(source,bytes,output,bytes)) ||
       overlap(table,n*4,source,bytes) || overlap(table,n*4,output,bytes))return 10;
    for(uint32_t i=0;i<n;i++)if(table[i]>=n)return 10;
    if(unit==2)for(uint32_t i=0;i<samples;i++)if(((const uint16_t *)source)[i]>=n)return 10;
    if(unit==1)for(uint32_t i=0;i<samples;i++)((unsigned char *)output)[i]=(unsigned char)table[((const unsigned char *)source)[i]];
    else for(uint32_t i=0;i<samples;i++)((uint16_t *)output)[i]=(uint16_t)table[((const uint16_t *)source)[i]];
    return 0;
}
uint16_t sc_remap8(const void *s,uint32_t samples,const uint32_t *t,uint32_t n,void *o,uint32_t capacity) {
    return remap(s,samples,t,n,o,capacity,1);
}
uint16_t sc_remap16(const void *s,uint32_t samples,const uint32_t *t,uint32_t n,void *o,uint32_t capacity) {
    return remap(s,samples,t,n,o,capacity,2);
}
uint16_t sc_remap_palette4(const void *source,uint32_t colors,const uint32_t *table,
                            uint32_t channel,void *output,uint32_t capacity) {
    if(!colors || colors>256 || channel>3 || capacity<4*colors ||
       !span(source,4*colors) || !span(output,4*colors) || !span(table,1024) ||
       ((uintptr_t)table&3))return 10;
    if((source!=output && overlap(source,4*colors,output,4*colors)) ||
       overlap(table,1024,source,4*colors) || overlap(table,1024,output,4*colors))return 10;
    for(uint32_t i=0;i<256;i++)if(table[i]>=256)return 10;
    const unsigned char *s=source;unsigned char *d=output;
    for(uint32_t i=0;i<colors;i++) {
        for(unsigned c=0;c<3;c++)d[4*i+c]=(!channel || channel==3-c)?(unsigned char)table[s[4*i+c]]:s[4*i+c];
        d[4*i+3]=s[4*i+3];
    }
    return 0;
}
