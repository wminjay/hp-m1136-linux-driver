/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_indexed.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
enum { ERRORS=67616,CACHE=2080 };
static unsigned char *make(uint32_t w,const struct tw_palette *p,uint32_t *n) {
    assert(!ix_dither_size(w,n));unsigned char *s=malloc(*n);assert(s && !ix_dither_init(w,p,s,*n));return s;
}
static void put(unsigned char *p,uint32_t n) {memcpy(p,&n,4);}
static uint16_t nearest(const struct tw_palette *p,unsigned r,unsigned g,unsigned b) {uint16_t out=999;assert(!ix_palette_nearest(p,r,g,b,&out));return out;}
int main(void) {
    unsigned cases=0;struct tw_palette p,backup;uint32_t n;unsigned char input[96],output[64];
    for(unsigned bits=1;bits<=8;bits++) {
        assert(!ix_palette_fixed((uint16_t)bits,&p) && p.count==(1u<<bits));
        for(unsigned c=0;c<4;c++)assert(!p.colors[0][c]);
        assert(p.colors[p.count-1][0]==255 && p.colors[p.count-1][1]==255 && p.colors[p.count-1][2]==255);
    }
    assert(!ix_palette_web(&p) && p.count==256 && p.colors[215][0]==255 && !p.colors[216][0]);
    cases++;
    backup=p;assert(ix_palette_fixed(0,&p)==10 && ix_palette_fixed(9,&p)==10 && ix_palette_web(NULL)==10 && !memcmp(&p,&backup,sizeof(p)));
    cases++;
    memset(&p,0,sizeof(p));p.count=3;memset(p.colors[0],255,3);memset(p.colors[2],255,3);assert(nearest(&p,255,255,255)==2);p.colors[0][0]=p.colors[0][1]=p.colors[0][2]=13;assert(nearest(&p,0,0,0)==1);
    cases++;
    memset(&p,0,sizeof(p));p.count=2;p.colors[0][2]=2;p.colors[1][1]=p.colors[1][2]=1;assert(nearest(&p,1,0,0)==1);
    cases++;
    uint16_t index=999;backup=p;assert(ix_palette_nearest(NULL,0,0,0,&index)==10 && ix_palette_nearest(&p,256,0,0,&index)==10 && ix_palette_nearest(&p,0,0,0,NULL)==10 && index==999);
    assert(ix_palette_nearest(&p,0,0,0,(uint16_t *)&p.count)==10 && !memcmp(&p,&backup,sizeof(p)));p.count=0;assert(ix_palette_nearest(&p,0,0,0,&index)==10);
    cases++;
    n=999;assert(ix_dither_size(0,&n)==10 && ix_dither_size(65536,&n)==10 && ix_dither_size(1,NULL)==10 && n==999);
    cases++;
    assert(!ix_palette_web(&p));unsigned char *s=make(17,&p,&n),*t=malloc(n),*saved=malloc(n);assert(t && saved);memcpy(t,s,n);
    for(unsigned i=0;i<51;i++)input[i]=(unsigned char)(i*71+3);
    assert(!ix_dither_row(input,17,output,17,s,n));unsigned char in_place[64];memcpy(in_place,input,51);memset(in_place+51,0xa5,13);memset(&p,0,sizeof(p));
    assert(!ix_dither_row(in_place,17,in_place,17,t,n) && !memcmp(in_place,output,17) && !memcmp(s,t,n));
    for(unsigned i=17;i<51;i++)assert(in_place[i]==input[i]);
    for(unsigned i=51;i<64;i++)assert(in_place[i]==0xa5);
    cases++;
    assert(!ix_palette_fixed(8,&p) && !ix_dither_init(17,&p,s,n) && !ix_dither_init(17,&p,t,n));
    unsigned char expected[3][17];
    for(unsigned y=0;y<3;y++) {
        for(unsigned i=0;i<51;i++)input[i]=(unsigned char)(i*47+y*31);
        assert(!ix_dither_row(input,17,expected[y],17,s,n));
    }
    for(unsigned y=0;y<3;y++) {
        for(unsigned i=0;i<51;i++)input[i]=(unsigned char)(i*47+y*31);
        assert(!ix_dither_row(input,17,output,17,t,n) && !memcmp(output,expected[y],17));
    }
    assert(!memcmp(s,t,n));
    cases++;
    memcpy(saved,s,n);memset(output,0xa5,sizeof(output));assert(ix_dither_row(input,17,output,16,s,n)==10 && ix_dither_row(input,17,output,17,s,n-1)==10 && ix_dither_row(input,17,input+1,17,s,n)==10 && ix_dither_row(s,17,output,17,s,n)==10 && ix_dither_row(input,17,s,17,s,n)==10 && !memcmp(s,saved,n));
    for(unsigned i=0;i<sizeof(output);i++)assert(output[i]==0xa5);
    cases++;
    backup=p;assert(ix_dither_init(17,&p,s,n-1)==10 && ix_dither_init(17,(const struct tw_palette *)s,s,n)==10 && !memcmp(saved,s,n) && !memcmp(&p,&backup,sizeof(p)));p.count=257;assert(ix_dither_init(17,&p,s,n)==10 && !memcmp(saved,s,n));
    cases++;
    const unsigned offsets[]={0,4,8,12,16,20,24,28};const uint32_t invalid[]={0,18,65535,11,257,257,1,1};
    for(unsigned i=0;i<8;i++) {memcpy(s,saved,n);put(s+offsets[i],invalid[i]);memcpy(t,s,n);assert(ix_dither_row(input,17,output,17,s,n)==10 && !memcmp(s,t,n));}cases++;
    memcpy(s,saved,n);put(s+ERRORS,50136001);memcpy(t,s,n);assert(ix_dither_row(input,17,output,17,s,n)==10 && !memcmp(s,t,n));
    free(s);
    free(t);
    free(saved);
    cases++;
    assert(!ix_palette_web(&p) && !ix_dither_size(65535,&n));unsigned char *base=malloc(n+34),*line=calloc(65535,3),*wide=malloc(65535+32);assert(base && line && wide);memset(base,0xa5,n+34);s=base+17;memset(wide,0xa5,65535+32);assert(!ix_dither_init(65535,&p,s,n) && !ix_dither_row(line,65535,wide+16,65535,s,n));
    for(unsigned i=0;i<65535;i++)assert(!wide[16+i]);
    for(unsigned i=0;i<17;i++)assert(base[i]==0xa5 && base[n+17+i]==0xa5);
    for(unsigned i=0;i<16;i++)assert(wide[i]==0xa5 && wide[65535+16+i]==0xa5);
    free(base);
    free(line);
    free(wide);
    cases++;
    s=make(1,&p,&n);put(s+8,65534);memset(input,0,3);assert(!ix_dither_row(input,1,output,1,s,n));t=malloc(n);assert(t);memcpy(t,s,n);output[0]=0xa5;assert(ix_dither_row(input,1,output,1,s,n)==10 && output[0]==0xa5 && !memcmp(s,t,n));
    free(t);
    free(s);
    cases++;
    memset(&p,0,sizeof(p));p.count=2;p.colors[0][0]=7;assert(nearest(&p,0,0,0)==1);s=make(1,&p,&n);memset(input,0,3);assert(!ix_dither_row(input,1,output,1,s,n) && !output[0]);
    free(s);
    cases++;
    memset(&p,0,sizeof(p));p.count=2;p.colors[1][2]=20;assert(nearest(&p,14,0,0)==1);s=make(1,&p,&n);input[0]=input[1]=0;input[2]=14;assert(!ix_dither_row(input,1,output,1,s,n) && !output[0]);
    free(s);
    cases++;
    assert(!ix_palette_fixed(1,&p));p.colors[0][3]=1;s=make(1,&p,&n);memset(input,0,3);assert(!ix_dither_row(input,1,output,1,s,n) && output[0]==1);uint16_t bad_cache=257;memcpy(s+CACHE,&bad_cache,2);t=malloc(n);assert(t);memcpy(t,s,n);assert(ix_dither_row(input,1,output,1,s,n)==10 && !memcmp(s,t,n));
    free(s);
    free(t);
    cases++;
    p.colors[1][3]=2;s=make(1,&p,&n);memset(input,255,3);assert(!ix_dither_row(input,1,output,1,s,n) && !output[0]);
    free(s);
    cases++;
    assert(!ix_palette_fixed(1,&p));s=make(1,&p,&n);input[0]=input[2]=255;input[1]=0;assert(!ix_dither_row(input,1,output,1,s,n) && !output[0]);
    free(s);p.colors[0][3]=p.colors[1][3]=64;s=make(1,&p,&n);assert(!ix_dither_row(input,1,output,1,s,n) && output[0]==1);
    free(s);
    cases++;
    assert(!ix_palette_fixed(1,&p));p.count=1;s=make(1,&p,&n);memset(input,255,3);assert(!ix_dither_row(input,1,output,1,s,n) && output[0]==1);
    free(s);
    cases++;
    assert(!ix_palette_fixed(1,&p));s=make(1,&p,&n);uint32_t *match=calloc(32768,4);assert(match);match[0]=2;assert(!ix_dither_init_match(1,&p,match,s,n));memset(input,0,3);assert(!ix_dither_row(input,1,output,1,s,n) && output[0]==1 && match[0]==2 && !match[1]);
    free(s);
    cases++;
    s=make(1,&p,&n);t=malloc(n);assert(t);memcpy(t,s,n);match[17]=257;assert(ix_dither_init_match(1,&p,match,s,n)==10 && !memcmp(s,t,n));match[17]=0;assert(ix_dither_init_match(1,&p,(const uint32_t *)s,s,n)==10 && !memcmp(s,t,n));
    free(s);
    free(t);
    free(match);
    cases++;
    assert(cases==22);puts("22 indexed palette, cache and mode1 ownership cases passed; synthetic only");return 0;
}
