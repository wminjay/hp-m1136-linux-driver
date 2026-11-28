/* SPDX-License-Identifier: GPL-2.0-or-later
 * Actual C state, memory and ownership tests. Synthetic image backend only.
 */
#include "twain_core.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct fixture { unsigned char *pixels;uint32_t bytes;unsigned acquired,released,allocated,freed,live;
    int acquisition_error,dirty_error,release_error,lock_error,allocation_error,bad_page;uint16_t pixel; };
static uint16_t acquire(void *context,struct tw_page *p) {
    struct fixture *f=context;f->acquired++;
    if(f->acquisition_error) {
        if(f->dirty_error)p->lease=f;
        return (uint16_t)f->acquisition_error;
    }
    p->data=f->pixels;p->lease=f;p->width=3;p->height=10000;p->stride=f->pixel==1?4:12;
    p->bytes=f->bytes;p->x_dpi=150;p->y_dpi=150;p->pixel_type=f->pixel;
    if(f->bad_page)p->bytes--;
    return 0;
}
static int release(void *context,const struct tw_page *page) {
    struct fixture *f=context;assert(page->lease==f);f->released++;return f->release_error;
}
static int is_event(void *context,const void *event) {(void)context;return event && *(const unsigned *)event==0x8136;}
static void *allocate(void *context,uint32_t size) {
    struct fixture *f=context;if(f->allocation_error)return NULL;
    void *p=malloc(size);assert(p);f->allocated++;f->live++;return p;
}
static void *lock(void *context,void *memory) {return ((struct fixture *)context)->lock_error?NULL:memory;}
static void unlock(void *context,void *memory) {(void)context;(void)memory;}
static void free_memory(void *context,void *memory) {struct fixture *f=context;f->freed++;assert(f->live--);free(memory);}
static struct tw_identity app={.id=42},identity={.id=77};
static uint16_t call(struct tw_source *s,uint32_t dg,uint16_t dat,uint16_t msg,void *p) {return tw_source_entry(s,&app,dg,dat,msg,p);}
static void initialize(struct fixture *f,struct tw_source *s,unsigned pixel) {
    memset(f,0,sizeof(*f));f->pixel=(uint16_t)pixel;f->bytes=(pixel==1?4u:12u)*10000u;f->pixels=malloc(f->bytes);assert(f->pixels);
    for(unsigned i=0;i<f->bytes;i++)f->pixels[i]=(unsigned char)(i*37u);
    struct tw_backend b={f,acquire,release,is_event,allocate,lock,unlock,free_memory};
    struct tw_profile profile={(uint16_t)pixel,150,150};tw_source_initialize(s,&b,profile);
    assert(call(s,1,3,TWC_OPENDS,&identity)==0 && s->state==4);
}
static void finish(struct fixture *f,struct tw_source *s) {
    if(!s->uncertain)assert(call(s,1,3,TWC_CLOSEDS,NULL)==0 && s->state==3);
    assert(f->live==0);free(f->pixels);
}
static void enable(struct tw_source *s) {
    struct tw_ui ui={0,1,NULL};assert(call(s,1,9,TWC_ENABLEDS,&ui)==0 && s->state==5 && ui.modal_ui==0);
    unsigned other=7,ready=0x8136;struct tw_event e={&other,123};
    assert(call(s,1,2,TWC_PROCESSEVENT,&e)==5 && e.message==0 && s->state==5);
    e.event=&ready;assert(call(s,1,2,TWC_PROCESSEVENT,&e)==4 && e.message==TWC_XFERREADY && s->state==6);
}
static uint16_t status(struct tw_source *s) {
    struct tw_status v={65535,65535};assert(call(s,1,8,TWC_GET,&v)==0 && !v.reserved);return v.condition;
}
int main(void) {
    unsigned cases=0;struct fixture f;struct tw_source s;
    assert(sizeof(struct tw_identity)==156 && sizeof(struct tw_image_info)==42 && sizeof(struct tw_pending)==6);
    assert(offsetof(struct tw_image_memory,memory)==26 && sizeof(struct tw_image_memory)==34+sizeof(void *));cases++;

    struct tw_profile profile={1,150,150};tw_source_initialize(&s,NULL,profile);
    struct tw_identity found;memset(&found,0xa5,sizeof(found));
    assert(tw_source_entry(&s,NULL,1,3,1,&found)==0 && found.protocol_major==1 && found.protocol_minor==9 && found.groups==3);
    assert(!strcmp(found.product,"Independent M1136 source"));
    assert(call(&s,1,3,TWC_OPENDS,&identity)==0);struct tw_ui ui={0};
    assert(call(&s,1,9,TWC_ENABLEDS,&ui)==1 && status(&s)==3 && status(&s)==0 && s.state==4);
    assert(call(&s,1,3,TWC_CLOSEDS,NULL)==0);cases++;

    initialize(&f,&s,1);assert(call(&s,99,123,456,NULL)==1 && s.condition==9);
    struct tw_identity foreign={.id=43};struct tw_status out;
    assert(tw_source_entry(&s,&foreign,1,8,1,&out)==1 && s.condition==9 && s.owner==42);
    assert(status(&s)==9 && status(&s)==0);
    assert(call(&s,1,3,TWC_OPENDS,&identity)==1 && status(&s)==11);finish(&f,&s);cases++;

    for(unsigned pixel=1;pixel<=2;pixel++) {
        initialize(&f,&s,pixel);struct tw_setup_memory m;
        assert(call(&s,1,6,1,&m)==0 && m.minimum==0x4000 && m.maximum==0x7fffffff && m.preferred==0x200000);
        enable(&s);struct tw_image_info info;
        assert(call(&s,2,0x101,1,&info)==0 && info.width==3 && info.height==10000 && info.samples==(pixel==1?1:3));
        assert(info.bits_per_pixel==(pixel==1?8:24) && !info.planar && !info.compression && info.x_dpi.whole==150);
        unsigned char buffer[16384+32];uint32_t offset=0,rows=0;uint16_t rc;
        do {
            memset(buffer,0xa5,sizeof(buffer));struct tw_image_memory x={0};x.memory.flags=9;x.memory.length=16384;x.memory.data=buffer+16;
            rc=call(&s,2,0x103,1,&x);assert(rc==0 || rc==6);
            assert(x.columns==3 && x.y_offset==rows && x.x_offset==0 && x.rows>0 && x.bytes_written==x.rows*x.bytes_per_row);
            unsigned logical=pixel==1?3:9;
            for(unsigned y=0;y<x.rows;y++) {
                assert(!memcmp(buffer+16+y*x.bytes_per_row,f.pixels+offset+y*x.bytes_per_row,logical));
                for(unsigned i=logical;i<x.bytes_per_row;i++)assert(buffer[16+y*x.bytes_per_row+i]==0xa5);
            }
            for(unsigned i=0;i<16;i++)assert(buffer[i]==0xa5);
            for(unsigned i=16+x.bytes_written;i<sizeof(buffer);i++)assert(buffer[i]==0xa5);
            offset+=x.bytes_written;rows+=x.rows;
        } while(rc!=6);
        assert(offset==f.bytes && rows==10000 && s.done && f.released==0);
        struct tw_image_memory again={0};again.memory=(struct tw_memory){9,16384,buffer+16};assert(call(&s,2,0x103,1,&again)==1 && status(&s)==11);
        struct tw_pending p={9,9};assert(call(&s,1,5,TWC_ENDXFER,&p)==0 && !p.count && p.eoj==9 && s.state==6 && f.released==1);
        assert(call(&s,1,9,TWC_DISABLEDS,&ui)==0 && s.state==4);finish(&f,&s);cases++;
    }
    initialize(&f,&s,1);enable(&s);unsigned char buffer[16384];
    struct tw_image_memory x={0};x.memory.data=buffer;x.memory.flags=9;x.memory.length=16383;
    assert(call(&s,2,0x103,1,&x)==1 && status(&s)==10 && s.row==0);
    x.memory.length=16384;x.memory.flags=17;f.lock_error=1;assert(call(&s,2,0x103,1,&x)==1 && status(&s)==2 && s.row==0);f.lock_error=0;
    x.memory.flags=9;x.memory.data=f.pixels;assert(call(&s,2,0x103,1,&x)==1 && status(&s)==10 && s.row==0);
    struct tw_pending p={9,9};assert(call(&s,1,5,TWC_RESET,&p)==0 && !f.released && s.reset_held && s.state==5);finish(&f,&s);assert(f.released==1);cases++;

    initialize(&f,&s,1);const uint16_t caps[]={1,0x100e,0x101,0x102,0x103,0x1118,0x1119,0x112b};
    struct tw_capability listed={0x1005,0,NULL};assert(call(&s,1,1,1,&listed)==0 && listed.container==3);
    uint16_t listed_type;uint32_t listed_count;memcpy(&listed_type,listed.handle,2);memcpy(&listed_count,(unsigned char *)listed.handle+2,4);
    assert(listed_type==4 && listed_count==11);free_memory(&f,listed.handle);
    for(unsigned i=0;i<8;i++) {
        struct tw_capability cap={caps[i],0,NULL};assert(call(&s,1,1,1,&cap)==0 && cap.container==5 && cap.handle);
        struct tw_onevalue *v=cap.handle;
        if(caps[i]==0x1118 || caps[i]==0x1119) {struct tw_fix value;memcpy(&value,&v->item,4);assert(v->type==7 && value.whole==150 && value.fraction==0);}
        assert(call(&s,1,1,TWC_SET,&cap)==0);free_memory(&f,cap.handle);
    }
    struct tw_onevalue value={1,0xffff};struct tw_capability cap={1,5,&value};
    unsigned frees=f.freed;assert(call(&s,1,1,TWC_SET,&cap)==0 && s.xfer_count==-1 && f.freed==frees);
    value.item=2;assert(call(&s,1,1,TWC_SET,&cap)==1 && status(&s)==10 && s.xfer_count==-1);
    f.allocation_error=1;cap.handle=NULL;assert(call(&s,1,1,1,&cap)==1 && status(&s)==2 && cap.handle==NULL);f.allocation_error=0;
    f.lock_error=1;assert(call(&s,1,1,1,&cap)==1 && status(&s)==2 && f.live==0);f.lock_error=0;
    finish(&f,&s);cases++;

    for(unsigned mode=0;mode<4;mode++) {
        initialize(&f,&s,1);f.acquisition_error=mode==0?3:mode==1?TWC_ACQUIRE_CANCEL:0;f.dirty_error=(mode==2);f.bad_page=(mode==3);
        if(mode==2)f.acquisition_error=5;
        uint16_t result=call(&s,1,9,TWC_ENABLEDS,&ui);
        assert(result==(mode==1?3:1));
        if(mode==2) {assert(s.uncertain && f.released==0);assert(call(&s,1,3,TWC_CLOSEDS,NULL)==1 && f.released==0);}
        else if(mode==3)assert(f.released==1 && !s.held);
        finish(&f,&s);cases++;
    }
    initialize(&f,&s,1);enable(&s);f.release_error=1;
    assert(!call(&s,1,5,TWC_RESET,&p) && !s.uncertain && !f.released && s.reset_held);
    assert(call(&s,1,5,TWC_ENDXFER,&p)==1 && s.uncertain && f.released==1);
    assert(call(&s,1,5,TWC_RESET,&p)==1 && call(&s,1,3,TWC_CLOSEDS,NULL)==1 && f.released==1);
    finish(&f,&s);cases++;
    assert(cases==12);puts("12 native TWAIN groups passed; synthetic snapshots only");return 0;
}
