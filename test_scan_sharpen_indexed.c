/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_sharpen_indexed.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static void guard(const unsigned char *p) {for(unsigned i=0;i<32;i++)assert(p[i]==0xa5);}
static void vectors(void) {
    uint32_t header[2];assert(fread(header,1,8,stdin)==8 && header[0]==0x31494853 && header[1]<10000);
    for(uint32_t i=0;i<header[1];i++) {
        int32_t a[7];unsigned char raw[4128],saved[4096],out[4128];struct tw_palette palette={0};assert(fread(a,1,sizeof(a),stdin)==sizeof(a) && a[5]>0 && a[5]<=256 && a[6]>0 && a[6]<=4096);palette.count=(uint32_t)a[5];uint32_t n=(uint32_t)a[6];assert(fread(palette.colors,4,palette.count,stdin)==palette.count && fread(raw,1,n,stdin)==n);memcpy(saved,raw,n);memset(raw+n,0xa5,32);memset(out,0xa5,n+32);struct tw_palette before=palette;
        struct tw_page p={raw,NULL,n,(uint32_t)a[0],(uint32_t)a[1],(uint32_t)a[3],150,150,(uint16_t)a[2]},prior=p;uint32_t need=0;assert(!shi_workspace(&p,&palette,a[4],&need) && need<2000000);unsigned char *work=malloc(need+32);assert(work);memset(work,0xa5,need+32);
        assert(!shi_apply(&p,&palette,a[4],out,n,a[4]?work:NULL,need) && !memcmp(raw,saved,n) && !memcmp(&p,&prior,sizeof(p)) && !memcmp(&palette,&before,sizeof(palette)));guard(raw+n);guard(out+n);guard(work+need);
        memset(work,0xa5,need+32);assert(!shi_apply(&p,&palette,a[4],raw,n,a[4]?work:NULL,need) && !memcmp(raw,out,n) && !memcmp(&palette,&before,sizeof(palette)));guard(raw+n);guard(work+need);assert(fwrite(out,1,n,stdout)==n);free(work);
    }
    assert(getchar()==EOF);
}
static void wide(void) {
    uint32_t stream=0;assert(!shi_stream_workspace(65535,0,&stream) && stream>1600000);
    stream=0x51515151;assert(shi_stream_workspace(0,0,&stream)==10 && stream==0x51515151);
    assert(shi_stream_workspace(65536,1,&stream)==10 && stream==0x51515151);
    assert(shi_stream_workspace(3,2,&stream)==10 && stream==0x51515151);
    assert(shi_stream_workspace(3,1,(void *)(UINTPTR_MAX-2))==10);
    struct tw_palette palette={0};palette.count=2;for(unsigned c=0;c<3;c++)palette.colors[1][c]=255;uint32_t width=65535,n=(width+7)/8,need=0;unsigned char *raw=calloc(n+32,1),*out=malloc(n+32);assert(raw && out);raw[n-1]=1;memset(raw+n,0xa5,32);memset(out,0xa5,n+32);struct tw_page p={raw,NULL,n,width,1,n,150,150,0};assert(!shi_workspace(&p,&palette,1000,&need));unsigned char *work=malloc(need+32);assert(work);memset(work,0xa5,need+32);assert(!shi_apply(&p,&palette,1000,out,n,work,need) && !memcmp(out,raw,n));guard(raw+n);guard(out+n);guard(work+need);free(work);free(out);free(raw);
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors")) {vectors();return 0;}
    assert(argc==1);unsigned char raw[9]={0,0,0,0,255,0,0,0,0},out[64];struct tw_palette palette={0};palette.count=256;for(unsigned i=0;i<256;i++){for(unsigned c=0;c<3;c++)palette.colors[i][c]=(unsigned char)i;palette.colors[i][3]=(unsigned char)(i&3);}struct tw_palette saved=palette;struct tw_page p={raw,NULL,9,3,3,3,150,150,3};uint32_t need=0;assert(!shi_workspace(&p,&palette,-1000,&need));unsigned char *work=malloc(need+32);assert(work);memset(work,0xa5,need+32);assert(!shi_apply(&p,&palette,-1000,out,9,work,need) && !memcmp(&palette,&saved,sizeof(palette)));for(unsigned i=0;i<9;i++)assert(out[i]==28);guard(work+need);
    assert(!shi_workspace(&p,&palette,0,&need) && !need && !shi_apply(&p,&palette,0,out,9,NULL,0) && !memcmp(out,raw,9));assert(!shi_workspace(&p,&palette,1,&need));memset(out,0xa5,sizeof(out));struct tw_page prior=p;
    assert(shi_apply(&p,&palette,1001,out,9,work,need)==10 && out[0]==0xa5);assert(shi_apply(&p,&palette,1,out,8,work,need)==10 && out[0]==0xa5);assert(shi_apply(&p,&palette,1,out,9,work,need-1)==2 && out[0]==0xa5);assert(shi_apply(&p,&palette,1,out,9,out,need)==10 && out[0]==0xa5);assert(shi_apply(&p,&palette,1,out,9,&palette,need)==10 && !memcmp(&palette,&saved,sizeof(palette)));assert(shi_apply(&p,&palette,1,&p,sizeof(p),work,need)==10 && !memcmp(&p,&prior,sizeof(p)));assert(shi_apply(&p,&palette,1,&palette,sizeof(palette),work,need)==10 && !memcmp(&palette,&saved,sizeof(palette)));assert(shi_apply(&p,&palette,1,raw+1,9,work,need)==10 && raw[4]==255);assert(shi_workspace(&p,&palette,1,&palette.count)==10 && !memcmp(&palette,&saved,sizeof(palette)));assert(shi_apply(&p,&palette,1,out,9,(void *)(UINTPTR_MAX-3),need)==10 && out[0]==0xa5);
    p.stride=0;assert(shi_apply(&p,&palette,1,out,9,work,need)==10);p=prior;p.pixel_type=2;assert(shi_apply(&p,&palette,1,out,9,work,need)==10);p=prior;palette.count=0;assert(shi_apply(&p,&palette,1,out,9,work,need)==10);palette=saved;
    unsigned char bw[3]={0xa1,0x4b,0xff};p.data=bw;p.bytes=3;p.stride=1;p.pixel_type=0;palette.count=2;memset(palette.colors,0,sizeof(palette.colors));for(unsigned c=0;c<3;c++)palette.colors[1][c]=255;assert(!shi_workspace(&p,&palette,-1000,&need));free(work);work=malloc(need+32);assert(work);memset(work,0xa5,need+32);assert(!shi_apply(&p,&palette,-1000,out,3,work,need) && out[0]==0xa1 && out[1]==0xcb && out[2]==0xbf);guard(work+need);palette.count=1;assert(shi_apply(&p,&palette,1,out,3,work,need)==10);free(work);wide();
    puts("3 palette-aware sharpening, stream boundaries and validation groups passed; synthetic only");return 0;
}
