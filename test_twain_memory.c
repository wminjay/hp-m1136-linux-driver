/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic MEMORY owner/ABI tests.
 * The bridge emits normalized public fields and the entire guarded caller
 * buffer. It never touches devices, Windows, documents or a real UI. */
#include "twain_core.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct {
    struct tw_source s;unsigned char *pixels,*output;uint32_t width,height,stride,seed;
    unsigned pixel,released,release_fail,fail_lock,locks,unlocks,locked,progress,cancel;
    int32_t cancel_after;uintptr_t token;size_t capacity;
} f;
static const struct tw_identity app={.id=42},identity={.id=77};
static uint16_t call(uint32_t dg,uint16_t dat,uint16_t msg,void *p) {return tw_source_entry(&f.s,&app,dg,dat,msg,p);}
static uint16_t acquire(void *c,struct tw_page *p) {
    assert(c==&f && f.s.acquiring);*p=(struct tw_page){f.pixels,&f,f.height*f.stride,f.width,f.height,f.stride,150,150,(uint16_t)f.pixel};
    if(f.pixel==3) {struct tw_palette palette={256,{{0}}};for(unsigned i=0;i<256;i++)for(unsigned j=0;j<3;j++)palette.colors[i][j]=(unsigned char)i;assert(!tw_source_attach_palette(&f.s,p,&palette));}
    return 0;
}
static int release_page(void *c,const struct tw_page *p) {assert(c==&f && p->lease==&f);f.released++;return f.release_fail?-1:0;}
static int event(void *c,const void *p) {return c==p;}
static void *lock(void *c,void *h) {assert(c==&f && h==&f.token && !f.locked);f.locks++;if(f.fail_lock)return NULL;f.locked=1;return f.output;}
static void unlock(void *c,void *h) {assert(c==&f && h==&f.token && f.locked);f.locked=0;f.unlocks++;}
static size_t handle_size(void *h) {assert(h==&f.token && f.locked);return f.capacity;}
static int cancelled(void *c) {assert(c==&f);return (int)f.cancel;}
static void progress(void *c,uint32_t rows,uint32_t total) {assert(c==&f && rows && rows<=total && total==f.height);f.progress++;if(f.cancel_after>=0 && rows>=(uint32_t)f.cancel_after)f.cancel=1;}
static uint32_t logical(void) {return f.pixel==0?(f.width+7)/8:f.width*(f.pixel==2?3u:1u);}
int tm_begin(uint32_t pixel,uint32_t width,uint32_t height,uint32_t extra,uint32_t seed,int32_t cancel_after,uint32_t release_fail) {
    assert(!f.pixels && pixel<=3 && width && width<=65535 && height && height<=65535);memset(&f,0,sizeof(f));
    f.pixel=pixel;f.width=width;f.height=height;f.seed=seed;f.cancel_after=cancel_after;f.cancel=cancel_after==0;f.release_fail=release_fail;
    f.stride=(pixel==0?(logical()+3)&~3u:logical())+extra;assert(f.stride<=16384 && height<=TWC_MAX_PAGE/f.stride);
    f.pixels=malloc(f.stride*height);assert(f.pixels);memset(f.pixels,0xe7,f.stride*height);
    for(uint32_t y=0;y<height;y++) {
        for(uint32_t x=0;x<logical();x++)f.pixels[y*f.stride+x]=(unsigned char)(x*37u+y*19u+seed);
        if(pixel==0 && (width&7))f.pixels[y*f.stride+logical()-1]&=(unsigned char)(0xffu<<(8-(width&7)));
    }
    const struct tw_backend b={&f,acquire,release_page,event,NULL,lock,unlock,NULL};tw_source_initialize(&f.s,&b,(struct tw_profile){(uint16_t)pixel,150,150});
    f.s.memory_handle_size=handle_size;f.capacity=SIZE_MAX;
    const struct tw_memory_control control={&f,cancelled,progress};assert(tw_source_enable_memory_control(&f.s,&control));assert(!tw_source_enable_memory_control(&f.s,&control));
    assert(!call(1,3,TWC_OPENDS,(void *)&identity));struct tw_ui ui={0};assert(!call(1,9,TWC_ENABLEDS,&ui));struct tw_event e={&f,0};assert(call(1,2,TWC_PROCESSEVENT,&e)==4 && f.s.state==6);return 0;
}
static void put32(unsigned char *p,uint32_t n) {for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(n>>(8*i));}
uint32_t tm_step(uint32_t flags,uint32_t capacity,uint32_t fail_lock,unsigned char *wire,uint32_t wire_capacity) {
    assert(f.pixels && wire && capacity>=16384 && capacity<=1048576 && wire_capacity>=capacity+86);
    unsigned char *buffer=malloc(capacity+32);assert(buffer);memset(buffer,0xa5,capacity+32);f.output=buffer+16;
    f.fail_lock=fail_lock;unsigned locks=f.locks,unlocks=f.unlocks,reported=f.progress;
    struct tw_image_memory x;memset(&x,0xa5,sizeof(x));x.memory=(struct tw_memory){flags,capacity,(flags&8)?(void *)f.output:(void *)&f.token};
    uint16_t rc=call(2,TWC_IMAGE_MEMORY,TWC_GET,&x);assert(!f.locked);
    put32(wire,rc|((uint32_t)f.s.condition<<16));memcpy(wire+4,&x,26);put32(wire+30,x.memory.flags);put32(wire+34,x.memory.length);
    put32(wire+38,f.locks-locks);put32(wire+42,f.unlocks-unlocks);put32(wire+46,f.progress-reported);put32(wire+50,f.s.state);memcpy(wire+54,buffer,capacity+32);
    f.output=NULL;free(buffer);return capacity+86;
}
uint32_t tm_observe(unsigned index) {switch(index) {case 0:return f.s.row;case 1:return f.s.held;case 2:return f.s.uncertain;case 3:return f.released;case 4:return f.s.done;default:abort();}}
uint32_t tm_close(void) {
    assert(f.pixels && !f.locked);uint16_t rc=call(1,3,TWC_CLOSEDS,NULL);uint32_t result=rc|((uint32_t)f.s.condition<<16);
    free(f.pixels);f.pixels=NULL;return result;
}
#ifndef TM_BRIDGE_ONLY
int main(void) {
    unsigned groups=0;unsigned char wire[16470];
    struct tw_source s;tw_source_initialize(&s,NULL,(struct tw_profile){1,150,150});struct tw_memory_control c={&f,cancelled,progress},empty={0};
    assert(!tw_source_enable_memory_control(NULL,&c) && !tw_source_enable_memory_control(&s,NULL) && !tw_source_enable_memory_control(&s,&empty));
    assert(tw_source_enable_memory_control(&s,&c) && !tw_source_enable_memory_control(&s,&c));groups++;
    for(unsigned pixel=0;pixel<4;pixel++)for(unsigned handle=0;handle<2;handle++) {
        tm_begin(pixel,3,4097,pixel==0?4:5,29,-1,0);unsigned rows=0;uint16_t rc=0;
        while(rc!=6) {assert(tm_step(handle?17:9,16384,0,wire,sizeof(wire))==sizeof(wire));memcpy(&rc,wire,2);assert(rc==0 || rc==6);uint32_t n;memcpy(&n,wire+14,4);assert(n);rows+=n;}
        assert(rows==4097 && f.s.done && !f.released && f.locks==f.unlocks && (handle?f.locks>0:f.locks==0));assert(!tm_close() && f.released==1);groups++;
    }
    for(unsigned point=0;point<4;point++) {
        tm_begin(2,3,7,5,29,point==0?0:point==1?1:point==2?5:7,0);tm_step(17,16384,0,wire,sizeof(wire));
        assert(wire[0]==(point==3?6:3) && !wire[2] && f.s.state==7 && f.s.done && f.locks==1 && f.unlocks==1);
        assert(point==3?f.released==0 && f.s.held:f.released==1 && !f.s.held);assert(!tm_close() && f.released==1);groups++;
    }
    tm_begin(1,3,7,5,29,-1,0);tm_step(17,16384,1,wire,sizeof(wire));assert(wire[0]==1 && wire[2]==2 && !f.s.row && f.s.state==7 && f.s.held && !f.s.done && f.locks==1 && !f.unlocks);tm_step(17,16384,0,wire,sizeof(wire));assert(wire[0]==6 && f.locks==2 && f.unlocks==1);assert(!tm_close());groups++;
    tm_begin(1,3,7,5,29,-1,0);f.s.xfer_mech=0;tm_step(8,16384,0,wire,sizeof(wire));assert(wire[0]==6 && !f.locks);assert(!tm_close());groups++;
    tm_begin(1,3,7,5,29,-1,0);unsigned char bytes[16384];struct tw_image_memory x={0};x.memory=(struct tw_memory){9,sizeof(bytes),bytes};
    f.s.state=4;assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,NULL)==1 && f.s.condition==10);assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&x)==1 && f.s.condition==11);f.s.state=6;
    const uint32_t invalid[]={0,1,24,25};for(unsigned i=0;i<4;i++) {x.memory.flags=invalid[i];assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&x)==1 && f.s.condition==10 && !f.s.row);}
    x.memory.flags=9;x.memory.data=f.pixels;assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&x)==1 && f.s.condition==10 && !f.s.row);
    x.memory.flags=17;x.memory.data=&f.token;f.output=f.pixels;assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&x)==1 && f.s.condition==10 && f.locks==1 && f.unlocks==1 && !f.locked);f.output=NULL;assert(!tm_close());groups++;
    tm_begin(3,3,7,5,29,1,1);tm_step(17,16384,0,wire,sizeof(wire));assert(wire[0]==1 && wire[2]==5 && f.released==1 && f.s.uncertain && f.s.held && f.s.palette.count==256 && !tw_source_page_palette(&f.s,&f.s.page));
    tm_step(17,16384,0,wire,sizeof(wire));assert(wire[0]==1 && wire[2]==5 && f.released==1 && f.locks==1);assert(tm_close()==(1u|(5u<<16)) && f.released==1);groups++;
    tm_begin(1,3,7,5,29,-1,0);f.s.backend.lock=NULL;tm_step(17,16384,0,wire,sizeof(wire));assert(wire[0]==1 && wire[2]==2 && !f.locks && !f.s.row);assert(!tm_close());groups++;
    tm_begin(1,3,7,5,29,-1,0);f.capacity=0;
    tm_step(17,16384,0,wire,sizeof(wire));
    assert(wire[0]==1 && wire[2]==10 && !f.s.row && f.s.held && !f.s.done && !f.progress && f.locks==1 && f.unlocks==1);
    for(unsigned i=54;i<sizeof(wire);i++)assert(wire[i]==0xa5);
    f.capacity=16383;tm_step(17,16384,0,wire,sizeof(wire));
    assert(wire[0]==1 && wire[2]==10 && !f.s.row && !f.progress && f.locks==2 && f.unlocks==2);
    for(unsigned i=54;i<sizeof(wire);i++)assert(wire[i]==0xa5);
    f.capacity=16384;tm_step(17,16384,0,wire,sizeof(wire));
    assert(wire[0]==6 && f.s.row==7 && f.locks==3 && f.unlocks==3);assert(!tm_close());groups++;
    assert(groups==19);puts("19 MEMORY alignment, handle, progress, cancel and ownership groups passed; synthetic only");return 0;
}
#endif
