/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic metadata/transfer only. */
#include "twain_core.h"
#include "twain_dib.h"
#include "twain_bmp.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
struct fixture {struct tw_source s;struct tw_palette palette;unsigned char pixels[6],file[128];unsigned used,releases,missing,release_fail;};
static const struct tw_identity app={.id=42},identity={.id=77};
static uint16_t call(struct fixture *f,uint32_t dg,uint16_t dat,uint16_t msg,void *p) {return tw_source_entry(&f->s,&app,dg,dat,msg,p);}
static void *allocate(void *c,uint32_t n) {(void)c;return malloc(n);}
static void *lock(void *c,void *p) {(void)c;return p;}
static void unlock(void *c,void *p) {(void)c;(void)p;}
static void free_memory(void *c,void *p) {(void)c;free(p);}
static int event(void *c,const void *p) {return c==p;}
static uint16_t acquire(void *c,struct tw_page *p) {
    struct fixture *f=c;assert(f->s.acquiring && !f->s.held);*p=(struct tw_page){f->pixels,f,6,3,2,3,150,150,3};
    assert(!tw_source_palette8_conversion(&f->s,&f->palette));
    if(!f->missing) {assert(!tw_source_attach_palette(&f->s,p,&f->palette));memset(&f->palette,0xa5,sizeof(f->palette));}
    return 0;
}
static int release_page(void *c,const struct tw_page *p) {struct fixture *f=c;assert((p==&f->s.page || p==&f->s.reset_page) && p->lease==f);f->releases++;return f->release_fail?-1:0;}
static uint16_t prepare(void *c,const char *name,uint16_t *p) {(void)c;assert(name[0]=='C');p[0]='C';p[1]=0;return 0;}
static uint16_t temporary(void *c,uint16_t *p) {(void)c;(void)p;abort();}
static uint16_t sink(void *c,const void *p,uint32_t n) {struct fixture *f=c;assert(n<=sizeof(f->file)-f->used);memcpy(f->file+f->used,p,n);f->used+=n;return 0;}
static uint16_t write_page(void *c,const uint16_t *name,const struct tw_page *p) {struct fixture *f=c;unsigned char scratch[12];assert(name[0]=='C');return tw_bmp_palette_encode(p,tw_source_page_palette(&f->s,p),scratch,sizeof(scratch),f,sink);}
static uint32_t u32(const void *p) {uint32_t n;memcpy(&n,p,4);return n;}
static void set(struct fixture *f,unsigned cap,uint32_t value) {struct tw_onevalue v={4,value};struct tw_capability c={(uint16_t)cap,5,&v};assert(!call(f,1,1,TWC_SET,&c));}
static void setup(struct fixture *f,unsigned xfer) {
    memset(f,0,sizeof(*f));struct tw_backend b={f,acquire,release_page,event,allocate,lock,unlock,free_memory};tw_source_initialize(&f->s,&b,(struct tw_profile){2,150,150});assert(tw_source_enable_scan_settings(&f->s));struct tw_file_backend file={f,prepare,temporary,write_page};assert(tw_source_enable_file_transfer(&f->s,&file));assert(!call(f,1,3,TWC_OPENDS,(void *)&identity));set(f,0x101,3);set(f,0x103,xfer);
    assert(!tw_source_palette8_selector(&f->s,1004));f->palette.count=3;
    for(unsigned i=0;i<3;i++) {f->palette.colors[i][0]=(unsigned char)(i*37+1);f->palette.colors[i][1]=(unsigned char)(i*51+2);f->palette.colors[i][2]=(unsigned char)(i*71+3);f->palette.colors[i][3]=0xe7;}
    const unsigned char indices[6]={0,1,2,2,1,0};memcpy(f->pixels,indices,6);
    for(unsigned i=0;i<256;i++)f->s.palette8[TWC_PALETTE_SYSTEM].colors[i].index=(unsigned char)(i^0xa5);
    if(xfer==1) {struct tw_setup_file file_setup={0};memcpy(file_setup.name,"C:\\x.bmp",9);assert(!call(f,1,TWC_SETUP_FILE,TWC_SET,&file_setup));}
}
int main(void) {
    _Static_assert(sizeof(struct tw_scan_request)==48,"request ABI retained");unsigned groups=0;
    for(unsigned xfer=0;xfer<3;xfer++) {
        struct fixture f;setup(&f,xfer);struct tw_palette expected=f.palette;struct tw_ui ui={0};assert(!call(&f,1,9,TWC_ENABLEDS,&ui));assert(f.s.palette.count==3 && !memcmp(f.s.palette.colors,expected.colors,12));for(unsigned i=3;i<256;i++)assert(!u32(f.s.palette.colors[i]));
        struct tw_palette8 cache;assert(!call(&f,2,TWC_PALETTE8,TWC_GET,&cache) && cache.count==256);for(unsigned i=0;i<256;i++) {assert(cache.colors[i].index==(unsigned char)(i^0xa5));assert(cache.colors[i].red==(i<3?expected.colors[i][2]:0));}
        struct tw_event e={&f,0};assert(call(&f,1,TWC_EVENT,TWC_PROCESSEVENT,&e)==4);struct tw_image_info info;assert(!call(&f,2,TWC_IMAGE_INFO,TWC_GET,&info) && info.pixel_type==3 && info.samples==1 && info.bits[0]==8 && info.bits_per_pixel==8);
        void *dib=NULL;
        if(!xfer) {assert(call(&f,2,TWC_IMAGE_NATIVE,TWC_GET,&dib)==6);unsigned char *p=dib;assert(u32(p+32)==3 && p[14]==8 && u32(p+20)==8);for(unsigned i=0;i<3;i++)assert(!memcmp(p+40+4*i,expected.colors[i],3) && !p[43+4*i]);assert(!memcmp(p+52,"\2\1\0\0\0\1\2\0",8));}
        else if(xfer==1) {assert(call(&f,2,TWC_IMAGE_FILE,TWC_GET,NULL)==6 && f.used==78);for(unsigned y=0;y<2;y++)for(unsigned x=0;x<3;x++)assert(!memcmp(f.file+54+(1-y)*12+3*x,expected.colors[f.pixels[y*3+x]],3));}
        else {unsigned char data[16384];memset(data,0xa5,sizeof(data));struct tw_image_memory m={0};m.memory=(struct tw_memory){9,sizeof(data),data};assert(call(&f,2,TWC_IMAGE_MEMORY,TWC_GET,&m)==6 && m.bytes_per_row==4 && m.bytes_written==8 && !memcmp(data,"\0\1\2\xa5\2\1\0\xa5",8));}
        struct tw_pending pending;assert(!call(&f,1,TWC_PENDING,TWC_ENDXFER,&pending) && f.releases==1 && !f.s.palette.count && !tw_source_page_palette(&f.s,&f.s.page));assert(!call(&f,2,TWC_PALETTE8,TWC_GET,&cache) && cache.colors[1].red==expected.colors[1][2]);if(dib)free(dib);assert(!call(&f,1,TWC_UI,TWC_DISABLEDS,&ui) && !call(&f,1,TWC_IDENTITY,TWC_CLOSEDS,NULL));groups++;
    }
    struct fixture f;setup(&f,2);set(&f,0x101,0xdead0003);assert(f.s.profile.pixel_type==3 && f.s.bit_depth==24);set(&f,0x112b,8);assert(f.s.profile.pixel_type==3 && f.s.bit_depth==8);set(&f,0x112b,24);assert(f.s.profile.pixel_type==2 && f.s.bit_depth==8);set(&f,0x101,3);
    f.s.profile.x_dpi=f.s.profile.y_dpi=19200;f.s.scan_roi=(struct tw_rect_mils){0,0,250,250};struct tw_scan_request r;assert(!tw_source_scan_request(&f.s,&r) && r.pixel_type==3 && r.dpi==1200 && r.source_capacity==24u*1024*1024 && r.pixel_capacity==8u*1024*1024);f.s.profile.pixel_type=2;assert(tw_source_scan_request(&f.s,&r)==2);groups++;
    setup(&f,2);f.s.condition=77;assert(tw_source_palette8_conversion(&f.s,&f.palette)==11 && f.s.condition==77);f.s.acquiring=1;f.palette.count=0;assert(tw_source_palette8_conversion(&f.s,&f.palette)==10);f.palette.count=257;assert(tw_source_palette8_conversion(&f.s,&f.palette)==10);assert(tw_source_palette8_conversion(&f.s,&f.s.palette)==10);f.palette.count=3;f.s.palette_selector=1005;assert(!tw_source_palette8_conversion(&f.s,&f.palette) && f.s.palette8[0].colors[1].red==f.palette.colors[1][2] && !f.s.palette8[2].count && f.s.condition==77);f.s.acquiring=0;groups++;
    setup(&f,2);f.missing=1;struct tw_ui ui={0};assert(call(&f,1,TWC_UI,TWC_ENABLEDS,&ui)==1 && f.s.condition==10 && !f.s.held && f.releases==1);groups++;
    setup(&f,2);assert(!call(&f,1,TWC_UI,TWC_ENABLEDS,&ui));struct tw_event e={&f,0};assert(call(&f,1,TWC_EVENT,TWC_PROCESSEVENT,&e)==4);f.release_fail=1;struct tw_pending pending;
    assert(!call(&f,1,TWC_PENDING,TWC_RESET,&pending) && !f.s.uncertain && f.s.reset_held && !f.releases);
    assert(call(&f,1,TWC_PENDING,TWC_ENDXFER,&pending)==1 && f.s.uncertain && f.s.reset_held && f.s.reset_page.lease && !tw_source_page_palette(&f.s,&f.s.page) && f.releases==1);
    assert(call(&f,1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==1 && f.releases==1);groups++;
    unsigned char indices[3]={0,1,2},out[128];struct tw_page page={indices,NULL,3,3,1,3,150,150,3};struct tw_palette pal={3,{{0}}};uint32_t size=123;memset(out,0xa5,sizeof(out));assert(tw_dib_size(&page,&size)==10 && size==123);assert(tw_dib_palette_encode(&page,NULL,out,sizeof(out))==10);assert(tw_dib_palette_encode(&page,&pal,&pal,sizeof(pal))==10);for(unsigned i=0;i<sizeof(out);i++)assert(out[i]==0xa5);groups++;
    assert(groups==8);puts("8 indexed TWAIN ownership, cache and transfer groups passed; synthetic only");return 0;
}
