/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic capability requests. */
#include "twain_scan_settings.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct {unsigned live,allocations,fail_alloc,fail_lock;} f;
static struct tw_source source;
static const struct tw_identity app={.id=42},identity={.id=77};
static void *allocate(void *c,uint32_t n) {(void)c;if(f.fail_alloc)return NULL;void *p=malloc(n);assert(p);f.live++;f.allocations++;return p;}
static void *lock(void *c,void *p) {(void)c;return f.fail_lock?NULL:p;}
static void unlock(void *c,void *p) {(void)c;(void)p;}
static void release(void *c,void *p) {(void)c;assert(f.live);f.live--;free(p);}
static uint16_t prepare(void *c,const char *p,uint16_t *out) {(void)c;(void)p;(void)out;abort();}
static uint16_t temporary(void *c,uint16_t *out) {(void)c;(void)out;abort();}
static uint16_t write_file(void *c,const uint16_t *path,const struct tw_page *page) {(void)c;(void)path;(void)page;abort();}
static uint32_t u32(const void *p) {uint32_t n;memcpy(&n,p,4);return n;}
static uint16_t u16(const void *p) {uint16_t n;memcpy(&n,p,2);return n;}
static void put(void *p,uint32_t n) {memcpy(p,&n,4);}
static uint16_t call(uint16_t msg,struct tw_capability *cap) {return tw_source_entry(&source,&app,1,1,msg,cap);}
void cap_neg_open(void) {
    assert(!f.live);memset(&f,0,sizeof(f));
    const struct tw_backend b={NULL,NULL,NULL,NULL,allocate,lock,unlock,release};
    const struct tw_file_backend file={NULL,prepare,temporary,write_file};
    tw_source_initialize(&source,&b,(struct tw_profile){2,150,150});
    assert(tw_source_enable_scan_settings(&source) && tw_source_enable_file_transfer(&source,&file));
    assert(!tw_source_entry(&source,&app,1,3,TWC_OPENDS,(void *)&identity));
}
/* Reference bridge: returned descriptor is {container,size,payload,padding}.
 * Every source call uses the public entry, never a settings implementation. */
uint32_t cap_neg_step(uint16_t cap,uint16_t msg,uint16_t container,void *input,unsigned char out[64]) {
    memset(out,0,64);struct tw_capability c={cap,container,input};uint16_t rc=call(msg,&c);
    if(!rc && msg!=TWC_SET) {
        assert(c.handle && (c.container==3 || c.container==4 || c.container==5));
        unsigned char *p=c.handle;uint32_t size=6;
        if(c.container==3)size=6+2*u32(p+2);
        if(c.container==4)size=14+(u16(p)==7?4:2)*u32(p+2);
        assert(size<=60);memcpy(out,&c.container,2);uint16_t n=(uint16_t)size;memcpy(out+2,&n,2);memcpy(out+4,p,size);
        release(NULL,c.handle);
    }
    return rc|((uint32_t)source.condition<<16);
}
void cap_neg_state(uint32_t out[9]) {
    out[0]=source.profile.pixel_type;out[1]=source.bit_depth;out[2]=source.profile.x_dpi;out[3]=source.profile.y_dpi;
    out[4]=source.units;out[5]=source.xfer_mech;out[6]=(uint32_t)(int32_t)source.xfer_count;
    out[7]=source.physical_width;out[8]=source.physical_height;
}
static uint16_t set(uint16_t cap,uint16_t type,uint32_t item) {
    struct tw_onevalue v={type,item};struct tw_capability c={cap,5,&v};return call(TWC_SET,&c);
}
static uint32_t get(uint16_t cap,uint16_t msg,uint16_t type,uint32_t *def) {
    unsigned char out[64];assert(!cap_neg_step(cap,msg,5,NULL,out));const unsigned char *p=out+4;assert(u16(p)==type);
    if(u16(out)==5)return u32(p+2);
    assert(u16(out)==4);uint32_t count=u32(p+2),index=u32(p+6);assert(index<count);
    if(def)*def=u32(p+10);
    return type==7?u32(p+14+4*index):u16(p+14+2*index);
}
static void enum_input(unsigned char p[54],uint16_t type,uint32_t count,uint32_t index) {
    memset(p,0,54);memcpy(p,&type,2);put(p+2,count);put(p+6,index);
}
int main(void) {
    unsigned groups=0;cap_neg_open();uint32_t def=99;
    assert(source.xfer_count==-1);
    const uint16_t caps[]={0x100,0x101,0x103,0x110c,0x1118,0x1119,0x112b};
    const uint32_t defaults[]={0,2,0,0,2,2,2};
    for(unsigned i=0;i<7;i++)for(uint16_t msg=1;msg<=3;msg++) {
        unsigned char out[64];assert(!cap_neg_step(caps[i],msg,5,NULL,out) && u16(out)==4);
        assert(u16(out+4)==(i==4 || i==5?7:1) && u32(out+14)==defaults[i]);
    }
    groups++;
    assert(!set(0x101,99,1) && source.bit_depth==24);
    assert(get(0x101,TWC_GETDEFAULT,1,&def)==1 && def==2);
    assert(!set(0x112b,99,8) && source.profile.pixel_type==1);
    assert(!set(0x101,99,2) && source.bit_depth==8);
    assert(!set(0x112b,99,1) && !source.profile.pixel_type);
    assert(!set(0x112b,99,24) && source.profile.pixel_type==2 && source.bit_depth==1);
    groups++;
    f.fail_alloc=1;struct tw_capability c={0x101,5,NULL};source.profile.pixel_type=1;
    assert(call(TWC_RESET,&c)==1 && source.condition==2 && !c.handle && source.profile.pixel_type==2 && source.bit_depth==1);
    f.fail_alloc=0;source.profile.pixel_type=1;assert(get(0x112b,TWC_RESET,1,NULL)==24 && source.profile.pixel_type==1);
    groups++;
    assert(!set(0x1119,0,600) && get(0x1118,TWC_GETDEFAULT,7,&def)==600 && def==2);
    f.fail_lock=1;c=(struct tw_capability){0x1118,5,NULL};assert(call(TWC_RESET,&c)==1 && source.condition==2 && !c.handle && !f.live);
    assert(source.profile.x_dpi==150 && source.profile.y_dpi==600);f.fail_lock=0;
    struct tw_scan_request request;assert(tw_source_scan_request(&source,&request)==10);
    assert(get(0x1119,TWC_GETCURRENT,7,NULL)==600 && get(0x1119,TWC_RESET,7,NULL)==150);
    assert(!set(0x1118,0,300) && source.profile.y_dpi==300);groups++;
    cap_neg_open();assert(!set(0x102,0,5));uint32_t width=source.physical_width,height=source.physical_height;
    assert(!set(0x1118,0,300) && get(0x1111,TWC_GET,7,NULL)==width && source.physical_height==height);
    assert(set(0x102,0,9)==1 && source.condition==10 && source.units==5 && source.physical_width!=width);
    width=source.physical_width;assert(get(0x1118,TWC_RESET,7,NULL)==150 && source.physical_width==width);
    assert(get(0x1111,TWC_RESET,7,NULL)==width && source.physical_width==width);
    source.state=5;assert(set(0x102,0,5)==1 && source.condition==11 && source.physical_width==width);source.state=4;
    assert(!set(0x102,0,5) && source.physical_height==height);
    assert(get(0x102,TWC_RESET,4,NULL)==0 && source.physical_width!=width);groups++;
    assert(!set(0x101,65535,0xdead0001) && source.profile.pixel_type==1);
    assert(set(0x112b,4,0x00010001)==1 && source.condition==10 && source.bit_depth==24);
    assert(!set(0x100,65535,0xabcd0000) && !set(0x110c,65535,0xabcd0002) && !set(0x111c,65535,0xabcd0001));
    unsigned char input[54];
    for(uint16_t type=0;type<5;type++)if(type!=2) {
        enum_input(input,type,2,1);if(type==0 || type==3)input[15]=1;else {input[16]=1;input[17]=0;}
        c=(struct tw_capability){0x101,4,input};assert(!call(TWC_SET,&c) && source.profile.pixel_type==1);
    }
    enum_input(input,1,2,2);c=(struct tw_capability){0x101,4,input};assert(call(TWC_SET,&c)==1 && source.condition==10);
    enum_input(input,7,2,0);assert(call(TWC_SET,&c)==1 && source.condition==10);groups++;
    const uint32_t resolutions[]={75,100,150,200,300,600,1200};
    for(uint32_t index=0;index<7;index++) {
        enum_input(input,7,7,index);for(unsigned i=0;i<7;i++)put(input+14+4*i,resolutions[i]);
        c=(struct tw_capability){0x1118,4,input};uint16_t rc=call(TWC_SET,&c);
        if(index&1)assert(rc==1 && source.condition==10);
        else assert(!rc && source.profile.x_dpi==resolutions[index/2] && source.profile.y_dpi==resolutions[index/2]);
    }
    enum_input(input,7,11,0);assert(call(TWC_SET,&c)==1 && source.condition==10);
    assert(set(0x1118,7,2401)==1 && source.condition==10);groups++;
    const uint32_t counts[]={0xffffffffu,0,1,2,65535,65536,0x80000000u,0x7fffffffu};
    int16_t expected=-1;
    for(unsigned i=0;i<sizeof(counts)/sizeof(*counts);i++) {
        assert(!set(1,65535,counts[i]));if(i<3)expected=(int16_t)i-1;
        assert(source.xfer_count==expected && get(1,TWC_GETCURRENT,1,NULL)==(uint32_t)(int32_t)expected && get(1,TWC_GETDEFAULT,1,NULL)==0xffffffffu);
    }
    assert(get(1,TWC_RESET,4,NULL)==0xffffffffu && source.xfer_count==-1);
    c=(struct tw_capability){1,4,input};assert(!call(TWC_SET,&c) && !source.condition && source.xfer_count==-1);
    f.fail_lock=1;assert(!set(1,0,0) && !source.condition && source.xfer_count==-1);f.fail_lock=0;groups++;
    unsigned before=f.allocations;
    for(uint16_t cap=0;cap<0x1200;cap++) {
        c=(struct tw_capability){cap,0xdead,(void *)&source};
        assert(call(TWC_QUERYSUPPORT,&c)==1 && !source.condition && c.container==0xdead && c.handle==&source);
    }
    assert(f.allocations==before);groups++;
    for(uint16_t msg=1;msg<=3;msg++) {
        unsigned char out[64];assert(!cap_neg_step(0x1005,msg,5,NULL,out) && u16(out)==3 && u16(out+4)==4 && u32(out+6)==18);
    }
    c=(struct tw_capability){0x1005,0,NULL};assert(call(TWC_RESET,&c)==1 && source.condition==13 && !c.handle);
    assert(set(0x1111,7,8)==1 && source.condition==13 && set(0x100e,6,1)==1 && source.condition==13);groups++;
    assert(!f.live && groups==10);puts("10 TWAIN capability negotiation groups passed; synthetic inputs only");return 0;
}
