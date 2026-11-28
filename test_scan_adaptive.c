/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_adaptive.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct {unsigned char before[16];struct qa_palette out;unsigned char after[16];} guarded;
static struct qa_palette saved;
static struct tw_palette_system system_palette;
static unsigned char *work;
static uint32_t work_bytes;
static void guards(void) {for(unsigned i=0;i<16;i++)assert(guarded.before[i]==0xa5 && guarded.after[i]==0xa5);}
static void build(const unsigned char *p,uint32_t bytes,uint32_t w,uint32_t h,uint32_t stride,uint16_t maximum,uint16_t fast,const struct tw_palette_system *system) {
    memset(&guarded,0xa5,sizeof(guarded));assert(!qa_palette_build(p,bytes,w,h,stride,maximum,fast,system,&guarded.out,work,work_bytes));guards();
    for(unsigned i=0;i<32768;i++)assert(guarded.out.match[i]<=256);
}
static void os_colors(unsigned n) {
    system_palette.reserved=n;
    for(unsigned i=0;i<256;i++) {system_palette.colors[i][0]=(unsigned char)(i*69+91);system_palette.colors[i][1]=(unsigned char)(i*43+52);system_palette.colors[i][2]=(unsigned char)(i*17+13);system_palette.colors[i][3]=0;}
}
int main(void) {
    unsigned cases=0;assert(qa_palette_workspace(NULL)==10 && !qa_palette_workspace(&work_bytes) && work_bytes==2099204);work=malloc(work_bytes);assert(work);cases++;
    const unsigned char exact[]={255,255,255,0,0,0,255,255,255};build(exact,sizeof(exact),3,1,9,256,0,NULL);assert(guarded.out.palette.count==2 && !guarded.out.has_match && !guarded.out.dither_required && !guarded.out.palette.colors[0][0] && guarded.out.palette.colors[1][2]==255);cases++;
    const unsigned char fine[]={0,0,1,1,0,0,0,1,0};build(fine,9,3,1,9,256,0,NULL);assert(guarded.out.palette.count==3 && !guarded.out.has_match && guarded.out.palette.colors[0][0]==1 && guarded.out.palette.colors[1][1]==1 && guarded.out.palette.colors[2][2]==1);cases++;
    const unsigned char weighted[]={0,0,0,0,0,0,0,0,0,255,255,255};build(weighted,12,4,1,12,1,0,NULL);assert(guarded.out.palette.count==1 && guarded.out.has_match && guarded.out.dither_required && guarded.out.palette.colors[0][0]==57 && guarded.out.palette.colors[0][1]==57 && guarded.out.palette.colors[0][2]==57 && guarded.out.match[0]==1 && guarded.out.match[32767]==1);cases++;
    os_colors(20);build(exact,9,3,1,9,256,0,&system_palette);assert(guarded.out.palette.count==22 && !guarded.out.has_match && guarded.out.dither_required && !memcmp(guarded.out.palette.colors[0],system_palette.colors[0],4) && !guarded.out.palette.colors[10][0] && guarded.out.palette.colors[11][0]==255 && !guarded.out.palette.colors[21][0]);cases++;
    os_colors(1);build(exact,9,3,1,9,256,0,&system_palette);assert(guarded.out.palette.count==3 && !guarded.out.dither_required && !guarded.out.palette.colors[2][0]);cases++;
    os_colors(2);build(exact,9,3,1,9,256,0,&system_palette);assert(guarded.out.palette.count==4 && guarded.out.dither_required && !guarded.out.has_match && !memcmp(guarded.out.palette.colors[0],system_palette.colors[0],4) && guarded.out.palette.colors[2][0]==255);cases++;
    os_colors(256);build(exact,9,3,1,9,256,0,&system_palette);assert(guarded.out.palette.count==256 && !guarded.out.has_match && guarded.out.dither_required && !memcmp(guarded.out.palette.colors,system_palette.colors,1024));cases++;
    os_colors(20);build(exact,9,3,1,9,3,0,&system_palette);assert(guarded.out.palette.count==3 && !memcmp(guarded.out.palette.colors[0],system_palette.colors[0],4) && !memcmp(guarded.out.palette.colors[1],system_palette.colors[254],4) && !memcmp(guarded.out.palette.colors[2],system_palette.colors[255],4));cases++;
    unsigned char many[512*3];for(unsigned i=0;i<512;i++) {many[3*i]=(unsigned char)i;many[3*i+1]=(unsigned char)(i>>8);many[3*i+2]=(unsigned char)(i*71);}
    for(unsigned fast=0;fast<2;fast++) {build(many,sizeof(many),512,1,sizeof(many),16,(uint16_t)fast,NULL);assert(guarded.out.palette.count==16 && guarded.out.has_match && guarded.out.dither_required);for(unsigned i=0;i<32768;i++)assert(guarded.out.match[i]<=16);}cases++;
    unsigned char padded[28];memset(padded,0xe7,sizeof(padded));memcpy(padded,fine,9);memcpy(padded+14,fine,9);build(padded,sizeof(padded),3,2,14,256,0,NULL);saved=guarded.out;unsigned char packed[18];memcpy(packed,fine,9);memcpy(packed+9,fine,9);build(packed,18,3,2,9,256,0,NULL);assert(!memcmp(&saved,&guarded.out,sizeof(saved)));cases++;
    saved=guarded.out;memset(work,0x5a,work_bytes);unsigned char *original=malloc(work_bytes);assert(original);memcpy(original,work,work_bytes);
    assert(qa_palette_build(exact,9,0,1,9,256,0,NULL,&guarded.out,work,work_bytes)==10 && qa_palette_build(exact,9,3,0,9,256,0,NULL,&guarded.out,work,work_bytes)==10 && qa_palette_build(exact,9,3,1,8,256,0,NULL,&guarded.out,work,work_bytes)==10 && qa_palette_build(exact,9,3,1,9,0,0,NULL,&guarded.out,work,work_bytes)==10 && qa_palette_build(exact,9,3,1,9,257,0,NULL,&guarded.out,work,work_bytes)==10 && qa_palette_build(exact,9,3,1,9,256,2,NULL,&guarded.out,work,work_bytes)==10);assert(!memcmp(original,work,work_bytes) && !memcmp(&saved,&guarded.out,sizeof(saved)));cases++;
    assert(qa_palette_build(exact,8,3,1,9,256,0,NULL,&guarded.out,work,work_bytes)==10 && qa_palette_build(exact,9,3,1,9,256,0,NULL,&guarded.out,work,work_bytes-1)==10 && qa_palette_build(exact,9,3,1,9,256,0,NULL,&guarded.out,work+1,work_bytes)==10 && qa_palette_build(exact,UINT32_MAX,3,65535,65535,256,0,NULL,&guarded.out,work,work_bytes)==10);assert(!memcmp(original,work,work_bytes) && !memcmp(&saved,&guarded.out,sizeof(saved)));cases++;
    assert(qa_palette_build(work,9,3,1,9,256,0,NULL,&guarded.out,work,work_bytes)==10 && qa_palette_build((const unsigned char *)&guarded.out,9,3,1,9,256,0,NULL,&guarded.out,work,work_bytes)==10 && qa_palette_build(exact,9,3,1,9,256,0,NULL,(struct qa_palette *)work,work,work_bytes)==10);assert(!memcmp(original,work,work_bytes) && !memcmp(&saved,&guarded.out,sizeof(saved)));cases++;
    os_colors(257);assert(qa_palette_build(exact,9,3,1,9,256,0,&system_palette,&guarded.out,work,work_bytes)==10 && !memcmp(original,work,work_bytes) && !memcmp(&saved,&guarded.out,sizeof(saved)));cases++;
    os_colors(20);build(exact,9,3,1,9,256,0,&system_palette);saved=guarded.out;memset(work,0x33,work_bytes);memset(&system_palette,0x44,sizeof(system_palette));assert(!memcmp(&saved,&guarded.out,sizeof(saved)));cases++;
    unsigned char *wide=calloc(65535,3);assert(wide);build(wide,65535*3,65535,1,65535*3,256,0,NULL);assert(guarded.out.palette.count==1 && !guarded.out.has_match);cases++;
    build(wide,65535*3,1,65535,3,256,0,NULL);assert(guarded.out.palette.count==1 && !guarded.out.has_match);cases++;
    guards();free(wide);free(original);free(work);assert(cases==18);puts("18 adaptive palette, reservation and ownership groups passed; synthetic only");return 0;
}
