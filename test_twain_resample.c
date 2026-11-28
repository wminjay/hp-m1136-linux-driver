/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic image kernels only. */
#include "twain_resample.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned char output[65536],pixels[4096],before[4096];
static float coefficients[256],auxiliary[256],scratch[32768],left[256],right[256];
static void same(const unsigned char *p,const unsigned char *q,uint32_t n) {assert(!memcmp(p,q,n));}
static struct tw_page page(uint16_t type,uint32_t w,uint32_t h,uint32_t stride) {
    return (struct tw_page){pixels,pixels,h*stride,w,h,stride,150,150,type};
}
int main(void) {
    unsigned groups=0;uint32_t needed=0xdeadbeef;
    assert(tw_cubic_workspace(0,2,3,&needed)==10 && needed==0xdeadbeef);
    assert(tw_cubic_workspace(3,2,3,&needed)==10 && tw_cubic_workspace(1,65536,3,&needed)==10);
    assert(tw_cubic_workspace(1,2,2,&needed)==10 && tw_cubic_workspace(1,2,3,NULL)==10);
    assert(!tw_cubic_workspace(65535,65535,3,&needed) && needed<4*1024*1024);groups++;
    const unsigned char simple[]={0,255},simple4[]={0,0,128,255},simple8[]={0,0,0,64,128,191,255,255};
    assert(!tw_cubic_row8(simple,2,4,1,output,coefficients,auxiliary));same(output,simple4,4);
    assert(!tw_cubic_row8(simple,2,8,1,output,coefficients,auxiliary));same(output,simple8,8);groups++;
    const unsigned char alternate[]={0,255,0,255},expected[]={0,0,128,255,64,0,64,255};
    assert(!tw_cubic_row8(alternate,4,8,1,output,coefficients,auxiliary));same(output,expected,8);
    assert(coefficients[0]==0 && coefficients[1]==-.25f && coefficients[2]==1020.00006103515625f && coefficients[3]==0);groups++;
    const unsigned char curve[]={5,25,75,155,235,255},curve12[]={5,5,15,25,48,75,113,155,201,235,251,255};
    assert(!tw_cubic_row8(curve,6,12,1,output,coefficients,auxiliary));same(output,curve12,12);
    assert(coefficients[3]==0 && coefficients[4]==-90);groups++;
    memset(output,0xa5,sizeof(output));memset(coefficients,0xa5,sizeof(coefficients));memset(auxiliary,0xa5,sizeof(auxiliary));
    assert(tw_cubic_row8(simple,2,1,1,output,coefficients,auxiliary)==10 && output[0]==0xa5);
    assert(tw_cubic_row8(simple,2,4,1,(unsigned char *)simple,coefficients,auxiliary)==10);
    assert(tw_cubic_row8(simple,2,4,1,output,coefficients,coefficients)==10 && output[0]==0xa5);
    assert(tw_cubic_row8(simple,2,4,1,output,(float *)((unsigned char *)coefficients+1),auxiliary)==10);
    assert(tw_cubic_row8((const unsigned char *)(UINTPTR_MAX-1),2,4,1,output,coefficients,auxiliary)==10);groups++;
    const unsigned char zero[3]={0,0,0},full[3]={255,255,255};
    assert(!tw_cubic_vertical8(full,zero,zero,full,3,.5f,output,left,right));same(output,zero,3);
    assert(!tw_cubic_vertical8(zero,full,full,zero,3,.5f,output,left,right));same(output,full,3);
    assert(!tw_cubic_vertical8(full,zero,full,zero,3,0,output,left,right));same(output,zero,3);
    uint32_t nan_bits=0x7fc00000;float nan;memcpy(&nan,&nan_bits,4);
    assert(tw_cubic_vertical8(zero,zero,full,full,3,nan,output,left,right)==10);
    assert(tw_cubic_vertical8(zero,zero,full,full,3,-.1f,output,left,right)==10);
    assert(tw_cubic_vertical8(zero,zero,full,full,3,.5f,(unsigned char *)zero,left,right)==10);groups++;
    const unsigned char input2[]={0,50,255,255,200,0,24,75,125,250,125,10};
    const unsigned char image4[]={0,50,255,0,50,255,128,125,128,255,200,0,0,50,255,0,50,255,128,125,128,255,200,0,12,63,190,12,63,190,133,112,98,252,162,5,24,75,125,24,75,125,137,100,68,250,125,10};
    memcpy(pixels,input2,sizeof(input2));memcpy(before,pixels,sizeof(pixels));struct tw_page p=page(2,2,2,6);memset(output,0xa5,sizeof(output));
    assert(!tw_cubic_enlarge8(&p,4,4,output,sizeof(output),scratch,sizeof(scratch)));same(output,image4,48);same(pixels,before,sizeof(pixels));assert(output[48]==0xa5);groups++;
    /* Source padding never becomes an extra pixel or channel. */
    memcpy(pixels,input2,6);pixels[6]=0xe7;pixels[7]=0xe7;memcpy(pixels+8,input2+6,6);pixels[14]=0xe7;pixels[15]=0xe7;
    p=page(2,2,2,8);assert(!tw_cubic_enlarge8(&p,4,4,output,sizeof(output),scratch,sizeof(scratch)));same(output,image4,48);groups++;
    for(uint16_t type=1;type<=2;type++)for(uint32_t width=1;width<=7;width++)for(uint32_t height=1;height<=5;height++) {
        unsigned channels=type==1?1:3;uint32_t stride=width*channels+2;
        memset(pixels,0xe7,sizeof(pixels));for(uint32_t y=0;y<height;y++)for(uint32_t x=0;x<width;x++)for(unsigned c=0;c<channels;c++)pixels[y*stride+x*channels+c]=(unsigned char)(23+71*c);
        p=page(type,width,height,stride);assert(!tw_cubic_enlarge8(&p,width*4,height*3,output,sizeof(output),scratch,sizeof(scratch)));
        for(uint32_t i=0;i<width*height*12*channels;i++)assert(output[i]==23+71*(i%channels));
    }
    groups++;
    p=page(2,2,2,6);assert(!tw_cubic_workspace(2,4,3,&needed));memset(output,0x5a,sizeof(output));memset(scratch,0xa5,sizeof(scratch));
    assert(tw_cubic_enlarge8(&p,4,4,output,47,scratch,sizeof(scratch))==10 && output[0]==0x5a);
    assert(tw_cubic_enlarge8(&p,4,4,output,sizeof(output),scratch,needed-1)==10 && output[0]==0x5a);
    assert(tw_cubic_enlarge8(&p,1,4,output,sizeof(output),scratch,sizeof(scratch))==10 && output[0]==0x5a);
    assert(tw_cubic_enlarge8(&p,4,1,output,sizeof(output),scratch,sizeof(scratch))==10);
    assert(tw_cubic_enlarge8(&p,4,4,pixels,sizeof(pixels),scratch,sizeof(scratch))==10);
    assert(tw_cubic_enlarge8(&p,4,4,output,sizeof(output),output,sizeof(output))==10);
    assert(tw_cubic_enlarge8(&p,4,4,&p,sizeof(output),scratch,sizeof(scratch))==10);
    p.bytes--;assert(tw_cubic_enlarge8(&p,4,4,output,sizeof(output),scratch,sizeof(scratch))==10 && output[0]==0x5a);
    p=page(0,2,2,4);assert(tw_cubic_enlarge8(&p,4,4,output,sizeof(output),scratch,sizeof(scratch))==10);
    assert(((unsigned char *)scratch)[0]==0xa5);groups++;
    assert(groups==10);puts("10 cubic resample groups passed; synthetic pixels only");return 0;
}
