/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic pixels only. */
#include "twain_core.h"
#include "twain_scan_settings.h"
#include "twain_dib.h"
#include "twain_bmp.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned char pixels[40960],output[65536],scratch[65536];
static struct {unsigned live,releases,fail_alloc,fail_release;uint32_t used;} f;
static void *allocate(void *c,uint32_t n) {(void)c;if(f.fail_alloc)return NULL;void *p=malloc(n);assert(p);f.live++;return p;}
static void *lock(void *c,void *p) {(void)c;return p;}
static void unlock(void *c,void *p) {(void)c;(void)p;}
static void free_memory(void *c,void *p) {(void)c;assert(f.live);f.live--;free(p);}
static uint16_t acquire(void *c,struct tw_page *p) {(void)c;*p=(struct tw_page){pixels,&f,8,13,2,4,150,150,0};return 0;}
static int release(void *c,const struct tw_page *p) {(void)c;assert(p->lease==&f);f.releases++;return f.fail_release?-1:0;}
static int event(void *c,const void *p) {(void)c;return p==&f;}
static struct tw_identity app={.id=42},identity={.id=77};
static uint16_t call(struct tw_source *s,unsigned dg,unsigned dat,unsigned msg,void *p) {return tw_source_entry(s,&app,dg,dat,msg,p);}
static void open_source(struct tw_source *s) {
    struct tw_backend b={NULL,acquire,release,event,allocate,lock,unlock,free_memory};
    tw_source_initialize(s,&b,(struct tw_profile){0,150,150});assert(tw_source_enable_scan_settings(s));
    assert(!call(s,1,3,TWC_OPENDS,&identity));
}
static void set(struct tw_source *s,unsigned cap,uint32_t item) {
    struct tw_onevalue v={4,item};struct tw_capability c={(uint16_t)cap,5,&v};assert(!call(s,1,1,TWC_SET,&c));
}
static uint32_t value(struct tw_source *s,unsigned cap) {
    struct tw_capability c={(uint16_t)cap,0,NULL};assert(!call(s,1,1,TWC_GETCURRENT,&c));
    assert(c.container==4);unsigned char *p=c.handle;uint32_t index,n=0;memcpy(&index,p+6,4);
    assert(index<3);memcpy(&n,p+14+index*2,2);free_memory(NULL,c.handle);return n;
}
static void ready(struct tw_source *s) {
    struct tw_ui ui={0};assert(!call(s,1,9,TWC_ENABLEDS,&ui));
    struct tw_event e={&f,0};assert(call(s,1,2,TWC_PROCESSEVENT,&e)==TWC_DSEVENT && e.message==TWC_XFERREADY);
}
static uint16_t sink(void *c,const void *p,uint32_t n) {(void)c;assert(n<=sizeof(output)-f.used);memcpy(output+f.used,p,n);f.used+=n;return 0;}
int main(void) {
    unsigned groups=0;
    for(uint32_t width=1;width<=65;width++) {
        uint32_t stride=width+2,total=stride*3,packed=(((width+7)/8)+3)&~3u;
        for(uint32_t i=0;i<total;i++)pixels[i]=(unsigned char)(i*37);
        struct tw_page gray={pixels,&f,total,width,3,stride,150,150,1};
        memcpy(scratch,pixels,total);memset(output,0xa5,sizeof(output));
        assert(!tw_bw_pack_gray(&gray,output,3*packed,127));
        for(uint32_t y=0;y<3;y++)for(uint32_t x=0;x<width;x++)
            assert(!!(output[y*packed+x/8]&(128u>>(x&7)))==(pixels[y*stride+x]>=127));
        assert(!memcmp(scratch,pixels,total) && output[3*packed]==0xa5);
        assert(!tw_bw_pack_gray(&gray,pixels,sizeof(pixels),127));assert(!memcmp(output,pixels,3*packed));
    }
    /* Also exercise exact in-place expansion when input rows have no padding. */
    for(uint32_t w=1;w<=3;w++) {
        for(uint32_t i=0;i<3*w;i++)pixels[i]=(unsigned char)(i*73);
        struct tw_page gray={pixels,&f,3*w,w,3,w,150,150,1};
        assert(!tw_bw_pack_gray(&gray,output,12,127) && !tw_bw_pack_gray(&gray,pixels,sizeof(pixels),127));
        assert(!memcmp(output,pixels,12));
    }
    groups++;
    for(unsigned threshold=0;threshold<256;threshold++) {
        for(unsigned i=0;i<256;i++)pixels[i]=(unsigned char)i;
        struct tw_page gray={pixels,&f,256,256,1,256,150,150,1};
        assert(!tw_bw_pack_gray(&gray,output,32,(uint16_t)threshold));
        for(unsigned i=0;i<256;i++)assert(!!(output[i/8]&(128u>>(i&7)))==(i>=threshold));
    }
    groups++;
    struct tw_page gray={pixels,&f,6,3,2,3,150,150,1};memset(output,0x5a,sizeof(output));
    assert(tw_bw_pack_gray(&gray,output,7,127)==10 && output[0]==0x5a);
    assert(tw_bw_pack_gray(&gray,pixels+1,8,127)==10);
    assert(tw_bw_pack_gray(&gray,output,sizeof(output),256)==10 && output[0]==0x5a);
    gray.bytes=5;assert(tw_bw_pack_gray(&gray,output,sizeof(output),127)==10 && output[0]==0x5a);groups++;
    const unsigned char raw[8]={0xaa,0xff,0xe7,0xe7,0x55,0xff,0xe7,0xe7};memcpy(pixels,raw,8);
    struct tw_page bw={pixels,&f,8,13,2,4,150,150,0};uint32_t bytes,row;
    assert(!tw_dib_size(&bw,&bytes) && bytes==56);memset(output,0xa5,sizeof(output));
    assert(!tw_dib_encode(&bw,output,bytes) && output[14]==1 && output[32]==2 && output[44]==255);
    assert(output[48]==0x55 && output[49]==0xf8 && !output[50] && !output[51] && output[52]==0xaa && output[56]==0xa5);
    assert(!memcmp(pixels,raw,8));groups++;
    assert(!tw_bmp_size(&bw,&bytes,&row) && bytes==134 && row==40);f.used=0;
    assert(!tw_bmp_encode(&bw,scratch,sizeof(scratch),NULL,sink) && f.used==134 && output[28]==24);
    for(unsigned y=0;y<2;y++)for(unsigned x=0;x<13;x++) {
        unsigned char expected=(raw[(1-y)*4+x/8]&(128u>>(x&7)))?255:0;
        assert(output[54+y*40+x*3]==expected && output[55+y*40+x*3]==expected && output[56+y*40+x*3]==expected);
    }
    groups++;
    struct tw_source s;open_source(&s);assert(value(&s,0x101)==0 && value(&s,0x112b)==1);
    set(&s,0x112b,8);assert(value(&s,0x101)==0 && value(&s,0x112b)==8);
    set(&s,0x112b,24);assert(value(&s,0x101)==2 && value(&s,0x112b)==8);
    set(&s,0x101,1);assert(value(&s,0x112b)==8);set(&s,0x101,2);assert(value(&s,0x112b)==8);
    set(&s,0x112b,1);assert(value(&s,0x101)==0 && value(&s,0x112b)==1);groups++;
    struct tw_scan_request request;assert(!tw_source_scan_request(&s,&request) && request.pixel_type==0 && request.pixel_capacity==8u*1024*1024);
    s.profile.x_dpi=s.profile.y_dpi=600;assert(!tw_source_scan_request(&s,&request) && request.pixel_capacity==40u*1024*1024);
    s.profile.x_dpi=s.profile.y_dpi=1200;assert(tw_source_scan_request(&s,&request)==2);s.profile.x_dpi=s.profile.y_dpi=150;groups++;
    ready(&s);struct tw_image_info info;assert(!call(&s,2,TWC_IMAGE_INFO,TWC_GET,&info));
    assert(info.pixel_type==0 && info.samples==1 && info.bits[0]==1 && !info.bits[1] && info.bits_per_pixel==1);
    f.fail_alloc=1;void *handle=NULL;assert(call(&s,2,TWC_IMAGE_NATIVE,TWC_GET,&handle)==1 && !handle && s.state==6);
    f.fail_alloc=0;assert(call(&s,2,TWC_IMAGE_NATIVE,TWC_GET,&handle)==6 && handle && s.state==7);
    assert(((unsigned char *)handle)[14]==1);struct tw_pending pending;
    assert(!call(&s,1,5,TWC_ENDXFER,&pending) && !pending.count);assert(((unsigned char *)handle)[44]==255);
    free_memory(NULL,handle);assert(!call(&s,1,9,TWC_DISABLEDS,NULL));groups++;
    set(&s,0x103,2);ready(&s);struct tw_image_memory transfer={0};transfer.memory=(struct tw_memory){9,sizeof(output),output};
    assert(call(&s,2,TWC_IMAGE_MEMORY,TWC_GET,&transfer)==6 && transfer.bytes_written==8 && transfer.bytes_per_row==4 && !memcmp(output,raw,8));
    assert(!call(&s,1,5,TWC_ENDXFER,&pending) && !call(&s,1,9,TWC_DISABLEDS,NULL));groups++;
    ready(&s);f.fail_release=1;unsigned before=f.releases;
    assert(!call(&s,1,5,TWC_RESET,&pending) && !s.uncertain && s.reset_held && f.releases==before);
    assert(call(&s,1,5,TWC_ENDXFER,&pending)==1 && s.uncertain && s.reset_held && f.releases==before+1);
    assert(call(&s,1,3,TWC_CLOSEDS,NULL)==1 && f.releases==before+1);groups++;
    assert(!f.live && groups==10);puts("10 TWAIN BW groups passed; synthetic pixels only");return 0;
}
