/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic scan rows only. */
#include "twain_color.h"
#include "twain_resample.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static unsigned char input[1024],output[4096],state[4096],saved[4096];
static float scratch[32768];
static uint32_t word(const unsigned char *p) {uint32_t n;memcpy(&n,p,4);return n;}
static void put(unsigned char *p,uint32_t n) {memcpy(p,&n,4);}
int main(void) {
    unsigned groups=0;uint32_t n=0xdeadbeef;
    const unsigned char gray[4]={0,127,128,255},bgr[12]={0,0,0,127,127,127,128,128,128,255,255,255};
    memset(output,0xa5,sizeof(output));assert(!tw_color_gray_to_bgr24(gray,4,output,sizeof(output)) && !memcmp(output,bgr,12) && output[12]==0xa5);
    memcpy(input,gray,4);assert(!tw_color_gray_to_bgr24(input,4,input,sizeof(input)) && !memcmp(input,bgr,12));groups++;
    const unsigned char primaries[9]={255,0,0,0,255,0,0,0,255},luminance[3]={32,159,64};
    assert(!tw_color_bgr_to_gray8(primaries,3,output,sizeof(output)) && !memcmp(output,luminance,3));
    memcpy(input,primaries,9);assert(!tw_color_bgr_to_gray8(input,3,input,sizeof(input)) && !memcmp(input,luminance,3));
    memcpy(input,primaries,9);assert(!tw_color_swap24(input,3,input,sizeof(input)) && input[0]==0 && input[2]==255 && input[6]==255 && input[8]==0);groups++;
    for(uint32_t width=1;width<=73;width++) {
        memset(input,0xa5,sizeof(input));memcpy(saved,input,sizeof(input));assert(!tw_color_bw_to_bgr24(input,width,output,sizeof(output)));
        for(uint32_t x=0;x<width;x++)for(unsigned c=0;c<3;c++)assert(output[3*x+c]==((saved[x/8]&(128u>>(x&7)))?255:0));
        assert(!tw_color_bw_to_bgr24(input,width,input,sizeof(input)) && !memcmp(input,output,3*width));
    }
    groups++;
    memset(output,0x5a,sizeof(output));assert(tw_color_gray_to_bgr24(gray,4,output,11)==10 && output[0]==0x5a);
    assert(tw_color_gray_to_bgr24(gray,0,output,sizeof(output))==10 && tw_color_bw_to_bgr24(gray,65536,output,sizeof(output))==10);
    assert(tw_color_swap24(input,3,input+1,sizeof(input)-1)==10);
    assert(tw_color_bgr_to_gray8(input,3,input+1,sizeof(input)-1)==10);groups++;
    assert(tw_bw_dither_size(0,&n)==10 && n==0xdeadbeef && tw_bw_dither_size(1,NULL)==10);
    assert(!tw_bw_dither_size(9,&n) && n==148);memset(state,0xa5,sizeof(state));assert(tw_bw_dither_init(9,state,n-1)==10 && state[0]==0xa5);
    assert(!tw_bw_dither_init(9,state,sizeof(state)) && state[n]==0xa5 && word(state+4)==9 && !word(state+8));groups++;
    memset(input,128,27);
    const unsigned char expected[6][2]={{0xaa,0x80},{0x55,0},{0xaa,0x80},{0x55,0},{0xaa,0x80},{0x55,0}};
    for(unsigned y=0;y<6;y++) {
        if(y==3)memset(input,127,27);
        memset(output,0xa5,sizeof(output));assert(!tw_bw_dither_row(input,9,output,sizeof(output),state,sizeof(state)));
        assert(!memcmp(output,expected[y],2) && output[2]==0xa5 && word(state+8)==y+1);
    }
    groups++;
    assert(!tw_bw_dither_init(9,state,sizeof(state)));memcpy(saved,state,sizeof(state));memset(output,0x5a,sizeof(output));
    assert(tw_bw_dither_row(input,9,output,1,state,sizeof(state))==10 && output[0]==0x5a && !memcmp(state,saved,sizeof(state)));
    assert(tw_bw_dither_row(input,9,input,sizeof(input),state,sizeof(state))==10 && !memcmp(state,saved,sizeof(state)));
    put(state+8,65535);assert(tw_bw_dither_row(input,9,output,sizeof(output),state,sizeof(state))==10 && output[0]==0x5a);
    memcpy(state,saved,sizeof(state));put(state+16,0x7fffffff);assert(tw_bw_dither_row(input,9,output,sizeof(output),state,sizeof(state))==10 && output[0]==0x5a);
    memcpy(state,saved,sizeof(state));put(state+12,1);assert(tw_bw_dither_row(input,9,output,sizeof(output),state,sizeof(state))==10);groups++;
    uint32_t stride=0,bytes=0;assert(!tw_scan_enlarge_output(6,4,0,&stride,&bytes) && stride==4 && bytes==16);
    assert(!tw_scan_enlarge_output(6,4,1,&stride,&bytes) && stride==6 && bytes==24);
    assert(!tw_scan_enlarge_output(6,4,2,&stride,&bytes) && stride==18 && bytes==72);
    assert(tw_scan_enlarge_output(65535,65535,2,&stride,&bytes)==10 && tw_scan_enlarge_workspace(3,2,0,&n)==10);
    assert(!tw_scan_enlarge_workspace(65535,65535,0,&n) && n<8*1024*1024);groups++;
    const unsigned char packed[8]={0xa0,0xe7,0xe7,0xe7,0x60,0xe7,0xe7,0xe7};
    struct tw_page page={packed,NULL,8,3,2,4,150,150,0};
    memset(output,0xa5,sizeof(output));assert(!tw_scan_enlarge(&page,6,4,output,sizeof(output),scratch,sizeof(scratch)));
    const unsigned char bw4[16]={0xc4,0,0,0,0xc4,0,0,0,0x5c,0,0,0,0x3c,0,0,0};assert(!memcmp(output,bw4,16) && output[16]==0xa5);groups++;
    const unsigned char gray2[10]={0,64,255,0xe7,0xe7,128,50,70,0xe7,0xe7};
    page=(struct tw_page){gray2,NULL,10,3,2,5,150,150,1};
    const unsigned char gray4[24]={0,0,20,64,148,255,0,0,20,64,148,255,64,64,50,57,99,162,128,128,80,50,51,70};
    assert(!tw_scan_enlarge(&page,6,4,output,sizeof(output),scratch,sizeof(scratch)) && !memcmp(output,gray4,24));groups++;
    memset(input,53,sizeof(input));
    for(uint16_t pixel=0;pixel<=2;pixel++) {
        uint32_t source_stride=pixel==0?4:3*(pixel==1?1:3)+2;
        if(pixel==0)memset(input,0xff,sizeof(input));else memset(input,53,sizeof(input));
        page=(struct tw_page){input,input,2*source_stride,3,2,source_stride,150,150,pixel};assert(!tw_scan_enlarge_output(12,8,pixel,&stride,&bytes));
        assert(!tw_scan_enlarge(&page,12,8,output,sizeof(output),scratch,sizeof(scratch)));
        if(pixel==0)for(uint32_t y=0;y<8;y++)assert(output[4*y]==255 && output[4*y+1]==0xf0 && !output[4*y+2] && !output[4*y+3]);
        else for(uint32_t i=0;i<bytes;i++)assert(output[i]==53);
    }
    groups++;
    page=(struct tw_page){packed,NULL,8,3,2,4,150,150,0};assert(!tw_scan_enlarge_workspace(3,6,0,&n));memset(output,0x5a,sizeof(output));memset(scratch,0xa5,sizeof(scratch));
    assert(tw_scan_enlarge(&page,6,4,output,15,scratch,sizeof(scratch))==10 && output[0]==0x5a);
    assert(tw_scan_enlarge(&page,6,4,output,sizeof(output),scratch,n-1)==10 && output[0]==0x5a);
    assert(tw_scan_enlarge(&page,2,4,output,sizeof(output),scratch,sizeof(scratch))==10);
    assert(tw_scan_enlarge(&page,6,4,(void *)packed,sizeof(output),scratch,sizeof(scratch))==10);
    assert(tw_scan_enlarge(&page,6,4,&page,sizeof(output),scratch,sizeof(scratch))==10);
    page.stride=3;page.bytes=6;assert(tw_scan_enlarge(&page,6,4,output,sizeof(output),scratch,sizeof(scratch))==10);
    assert(((unsigned char *)scratch)[0]==0xa5);groups++;
    assert(groups==12);puts("12 scan color and enlargement groups passed; synthetic pixels only");return 0;
}
