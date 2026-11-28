/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_sharpen.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static void vectors(void) {
    uint32_t header[2];assert(fread(header,1,8,stdin)==8 && header[0]==0x31504853 && header[1]<20000);
    for(uint32_t i=0;i<header[1];i++) {
        int32_t a[6];unsigned char raw[4096],saved[4096],out[4128],work[2*TWC_MIN_BUFFER+32];assert(fread(a,1,sizeof(a),stdin)==sizeof(a) && a[5]>0 && a[5]<=(int32_t)sizeof(raw));uint32_t n=(uint32_t)a[5];assert(fread(raw,1,n,stdin)==n);memcpy(saved,raw,n);memset(out,0xa5,sizeof(out));memset(work,0xa5,sizeof(work));
        struct tw_page p={raw,NULL,n,(uint32_t)a[0],(uint32_t)a[1],(uint32_t)a[3],150,150,a[2]==3?2:1};uint32_t need=0;assert(!sh_workspace(&p,a[4],&need) && need==(a[4]?2*(uint32_t)a[0]*(uint32_t)a[2]:0));assert(!sh_apply(&p,a[4],out,n,work,need) && !memcmp(raw,saved,n));
        for(uint32_t j=0;j<32;j++)assert(out[n+j]==0xa5 && work[need+j]==0xa5);
        memset(work,0xa5,sizeof(work));assert(!sh_apply(&p,a[4],raw,n,work,need) && !memcmp(raw,out,n));for(uint32_t j=0;j<32;j++)assert(work[need+j]==0xa5);assert(fwrite(out,1,n,stdout)==n);
    }
    assert(getchar()==EOF);
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors")) {vectors();return 0;}
    assert(argc==1);unsigned char raw[9]={0,0,0,0,255,0,0,0,0},out[64],work[64];struct tw_page p={raw,NULL,9,3,3,3,150,150,1};uint32_t need=99;assert(!sh_workspace(&p,-1000,&need) && need==6 && !sh_apply(&p,-1000,out,9,work,6));for(unsigned i=0;i<9;i++)assert(out[i]==28);assert(!sh_apply(&p,1000,out,9,work,6) && !memcmp(out,raw,9));
    unsigned char padded[5]={10,20,30,0xe7,0xe8};p.data=padded;p.bytes=p.stride=5;p.height=1;assert(!sh_workspace(&p,0,&need) && !need && !sh_apply(&p,0,out,5,NULL,0) && !memcmp(out,padded,5));
    memset(out,0xa5,sizeof(out));assert(sh_apply(&p,1001,out,5,work,64)==10 && out[0]==0xa5);assert(sh_apply(&p,1,out,4,work,64)==10 && out[0]==0xa5);assert(sh_apply(&p,1,out,5,work,5)==2 && out[0]==0xa5);assert(sh_apply(&p,1,out,5,out,6)==10 && out[0]==0xa5);assert(sh_apply(&p,1,out,5,padded,6)==10 && out[0]==0xa5);assert(sh_apply(&p,1,padded+1,5,work,64)==10 && padded[0]==10);struct tw_page prior=p;assert(sh_apply(&p,1,&p,sizeof(p),work,64)==10 && !memcmp(&p,&prior,sizeof(p)));assert(sh_workspace(&p,1,&p.stride)==10 && !memcmp(&p,&prior,sizeof(p)));p.pixel_type=3;assert(sh_apply(&p,1,out,5,work,64)==10 && out[0]==0xa5);p=prior;p.stride=2;assert(sh_apply(&p,1,out,5,work,64)==10 && out[0]==0xa5);p=prior;p.data=(const unsigned char *)(UINTPTR_MAX-2);assert(sh_apply(&p,1,out,5,work,64)==10 && out[0]==0xa5);
    memset(out,0xa5,sizeof(out));assert(!sh_filter_row(raw,raw+3,raw+6,3,1,-1000,out,3) && out[0]==28 && out[1]==28 && out[2]==28 && out[3]==0xa5);assert(sh_filter_row(raw,raw+3,raw+6,3,1,1,raw,3)==10 && raw[4]==255);assert(sh_filter_row(raw,raw+3,raw+6,3,1,1,out,2)==10);assert(sh_filter_row(raw,raw+3,raw+6,3,2,1,out,6)==10);assert(sh_filter_row(NULL,raw+3,raw+6,3,1,1,out,3)==10);assert(!sh_filter_row(raw,raw+3,raw+6,3,1,0,out,3) && !memcmp(out,raw+3,3));
    puts("3 original sharpening, in-place padding and validation groups passed; synthetic only");return 0;
}
