/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_preview_sharpen.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static void vectors(void) {
    uint32_t head[2];assert(fread(head,4,2,stdin)==2 && head[0]==0x314c5350 && head[1]<100000);
    for(uint32_t i=0;i<head[1];i++) {
        int32_t a[4],out=0x51515151;assert(fread(a,4,4,stdin)==4 && !ps_level(a[0],(uint32_t)a[1],(uint32_t)a[2],(uint16_t)a[3],&out));assert(fwrite(&out,4,1,stdout)==1);
    }
    assert(getchar()==EOF);
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors")) {vectors();return 0;}
    assert(argc==1);int32_t out=0x51515151;
#define BAD(level,h,m,p) do {assert(ps_level(level,h,m,p,&out)==10 && out==0x51515151);}while(0)
    BAD(-1001,1,2,0);BAD(1001,1,65535,1);BAD(1,0,2,2);BAD(0,65536,0,3);BAD(0,1,65536,2);BAD(0,1,0,4);
    assert(ps_level(1,1,2,2,NULL)==10 && ps_level(1,1,2,2,(void *)(UINTPTR_MAX-2))==10);
    assert(!ps_level(65,1,4225,2,&out) && !out);assert(!ps_level(-65,1,4225,2,&out) && !out);
    assert(!ps_level(-683,1,4,2,&out) && out==-341);assert(!ps_level(683,1,4,3,&out) && out==683);
    assert(!ps_level(683,1,0,2,&out) && out==683);assert(!ps_level(683,4,4,2,&out) && out==683);assert(!ps_level(683,5,4,2,&out) && out==683);
    assert(!ps_level(-1000,1,65535,0,&out) && out==-3);
    puts("Preview sharpen compensation, floating-point boundaries and validation passed; synthetic only");return 0;
}
