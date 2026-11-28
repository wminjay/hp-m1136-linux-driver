/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic scalar data only. */
#include "scan_contrast.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint32_t table[65536],saved[65536];
static void identical(uint32_t n) {assert(!memcmp(table,saved,n*4));}
int main(void) {
    unsigned groups=0;
    for(uint32_t i=0;i<65536;i++)table[i]=saved[i]=0xdeadbeef;
    const uint32_t invalid[]={0,1,3,255,257,65537,0x80000000u};
    for(unsigned i=0;i<sizeof(invalid)/sizeof(*invalid);i++)assert(sc_contrast_table(500,invalid[i],table,65536)==10);
    assert(sc_contrast_table(-1001,256,table,65536)==10 && sc_contrast_table(1001,256,table,65536)==10);
    assert(sc_contrast_table(0,256,NULL,256)==10 && sc_contrast_table(0,256,table,255)==10);
    assert(sc_contrast_table(0,256,(uint32_t *)((unsigned char *)table+1),256)==10);
    assert(sc_contrast_table(0,256,(uint32_t *)(UINTPTR_MAX-31),256)==10);identical(65536);groups++;
    for(uint32_t n=2;n<=65536;n*=2)for(int value=-1000;value<=1000;value+=1) {
        assert(!sc_contrast_table(value,n,table,n));
        /* Sweep every value for the 8-bit domain; endpoints elsewhere. */
        for(uint32_t i=0;i<n;i++) {
            assert(table[i]<n && (!i || table[i]>=table[i-1]));
            if(!value)assert(table[i]==i);
        }
        if(n!=256 && value!=-1000 && value!=0 && value!=1000)value=value<0?-1:999;
    }
    groups++;
    assert(!sc_contrast_table(1000,256,table,256));
    const unsigned indices[]={0,32,64,127,128,164,165,255};
    const unsigned positive[]={0,0,62,183,185,254,255,255};
    for(unsigned i=0;i<8;i++)assert(table[indices[i]]==positive[i]);
    assert(!sc_contrast_table(-1000,256,table,256));
    const unsigned negative[]={32,49,65,98,99,117,118,164};
    for(unsigned i=0;i<8;i++) {assert(table[indices[i]]==negative[i]);}
    groups++;
    uint32_t random=1136;
    for(uint32_t n=2;n<=65536;n*=2) {
        for(uint32_t i=0;i<n;i++) {random=random*1664525u+1013904223u;table[i]=saved[i]=random&(n-1);}
        assert(!sc_signed_lut(table,n,n));
        for(uint32_t i=0;i<n;i++)assert(table[i]==((saved[(i+n/2)&(n-1)]+n/2)&(n-1)));
        assert(!sc_signed_lut(table,n,n));identical(n);
    }
    assert(sc_signed_lut(table,3,3)==10 && sc_signed_lut(table,256,255)==10);groups++;
    unsigned char source[259],out[259];for(unsigned i=0;i<256;i++)source[i]=(unsigned char)i;
    memset(out,0xa5,sizeof(out));assert(!sc_contrast_table(1000,256,table,256));
    assert(!sc_remap8(source,256,table,256,out,sizeof(out)));
    for(unsigned i=0;i<256;i++) {assert(out[i]==table[i]);}
    assert(out[256]==0xa5);
    assert(!sc_remap8(source,256,table,256,source,sizeof(source)) && !memcmp(source,out,256));groups++;
    memset(out,0xa5,sizeof(out));table[255]=256;assert(sc_remap8(source,256,table,256,out,sizeof(out))==10);
    for(unsigned i=0;i<sizeof(out);i++)assert(out[i]==0xa5);
    assert(!sc_contrast_table(500,256,table,256));
    assert(sc_remap8(source,256,table,256,source+1,256)==10);
    assert(sc_remap8(source,256,table,256,table,1024)==10);
    assert(sc_remap8(table,256,table,256,out,sizeof(out))==10);
    assert(sc_remap8(source,256,table,128,out,sizeof(out))==10);
    assert(sc_remap8(source,0,table,256,out,sizeof(out))==10);
    assert(sc_remap8(source,256,table,256,out,255)==10);groups++;
    uint16_t *wide=malloc(65536*2+8),*mapped=malloc(65536*2+8);assert(wide && mapped);
    for(uint32_t n=2;n<=65536;n*=2) {
        for(uint32_t i=0;i<n;i++)wide[i]=(uint16_t)i;
        memset(mapped,0xa5,n*2+8);assert(!sc_contrast_table(-683,n,table,n));assert(!sc_signed_lut(table,n,n));
        assert(!sc_remap16(wide,n,table,n,mapped,n*2+8));
        for(uint32_t i=0;i<n;i++) {assert(mapped[i]==table[i]);}
        assert(mapped[n]==0xa5a5);
        assert(!sc_remap16(wide,n,table,n,wide,n*2) && !memcmp(wide,mapped,n*2));
    }
    groups++;
    assert(!sc_contrast_table(500,4096,table,65536));memset(mapped,0xa5,8192);for(unsigned i=0;i<4096;i++)wide[i]=(uint16_t)i;
    wide[4095]=4096;assert(sc_remap16(wide,4096,table,4096,mapped,8192)==10);
    for(unsigned i=0;i<4096;i++)assert(mapped[i]==0xa5a5);
    assert(sc_remap16(wide,4096,table,4096,(unsigned char *)wide+1,8192)==10);
    assert(sc_remap16(wide,4096,table,4096,wide+1,8192)==10);
    table[4095]=4096;memcpy(saved,table,4096*4);assert(sc_signed_lut(table,4096,4096)==10);identical(4096);
    free(wide);free(mapped);groups++;
    unsigned char palette[8]={0,0,0,7,255,255,255,0xa9},mapped_palette[8];
    assert(!sc_contrast_table(-1000,256,table,256));
    for(unsigned channel=0;channel<4;channel++) {
        assert(!sc_remap_palette4(palette,2,table,channel,mapped_palette,8));
        for(unsigned c=0;c<3;c++) {assert(mapped_palette[c]==(!channel || channel==3-c?32:0));assert(mapped_palette[4+c]==(!channel || channel==3-c?164:255));}
        assert(mapped_palette[3]==7 && mapped_palette[7]==0xa9);
    }
    memcpy(mapped_palette,palette,8);assert(sc_remap_palette4(mapped_palette,2,table,4,mapped_palette,8)==10 && !memcmp(mapped_palette,palette,8));
    assert(sc_remap_palette4(palette,2,table,0,palette+1,8)==10);
    assert(!sc_remap_palette4(palette,2,table,0,palette,8) && palette[0]==32 && palette[4]==164 && palette[3]==7 && palette[7]==0xa9);groups++;
    assert(groups==9);puts("9 scan contrast and scalar remap groups passed; synthetic data only");return 0;
}
