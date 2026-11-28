/* SPDX-License-Identifier: GPL-2.0-or-later. Resident synthetic ownership only. */
#include "twain_core.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static const struct tw_identity app={.id=42};
struct fixture {
    struct tw_source source;
    struct tw_page_slot slots[3];
    unsigned char pixels[4][4];
    unsigned attempts,released,order[4],mask,fail,finished,reentry,preview_releases;
};
static int release(void *ctx,const struct tw_page *p) {
    struct fixture *f=ctx;unsigned i=(unsigned)(uintptr_t)p->lease;
    assert(i>=1 && i<=4 && p->data==f->pixels[i-1]);
    assert(f->source.callback_busy && !(f->mask&(1u<<i)));
    uint16_t condition=f->source.condition;struct tw_status status;
    assert(tw_source_entry(&f->source,&app,1,TWC_STATUS,TWC_GET,&status)==TWC_FAILURE);
    assert(f->source.condition==condition);f->reentry++;f->attempts++;
    if(i==f->fail)return -1;
    f->mask|=1u<<i;f->order[f->released++]=i;return 0;
}
static int release_preview(void *ctx,const struct tw_page *p) {
    struct fixture *f=ctx;f->preview_releases++;return release(ctx,p);
}
static uint16_t finish(void *ctx) {
    struct fixture *f=ctx;assert(!f->source.held && !f->source.reset_held && !f->source.pending_count);
    assert(f->source.callback_busy);f->finished++;return 0;
}
static struct tw_page page(struct fixture *f,unsigned i) {
    return (struct tw_page){f->pixels[i-1],(void *)(uintptr_t)i,4,1,1,4,150,150,1};
}
static void setup(struct fixture *f,unsigned state,unsigned count,unsigned flag,unsigned active) {
    memset(f,0,sizeof(*f));struct tw_backend b={.context=f,.release=release};
    tw_source_initialize(&f->source,&b,(struct tw_profile){1,150,150});
    assert(tw_source_enable_page_queue(&f->source,f->slots,3));
    f->source.state=(uint16_t)state;f->source.owner=42;f->source.pending_unknown=(uint16_t)flag;
    for(unsigned i=0;i<count;i++)f->slots[i].page=page(f,i+1);
    f->source.pending_count=count;f->source.pending_bytes=count*4;
    if(active) {f->source.page=page(f,4);f->source.held=1;}
}
static uint16_t call(struct fixture *f,unsigned msg,struct tw_pending *p) {
    return tw_source_entry(&f->source,&app,1,TWC_PENDING,(uint16_t)msg,p);
}
static void matrix(void) {
    unsigned msg,state,count,flag,active,initial;
    while(scanf("%u %u %u %u %u %u",&msg,&state,&count,&flag,&active,&initial)==6) {
        struct fixture f;setup(&f,state,count,flag,active);
        unsigned char raw[38];memset(raw,0xa5,sizeof(raw));struct tw_pending *p=(void *)(raw+16);p->count=(uint16_t)initial;
        uint16_t rc=call(&f,msg,p);
        for(unsigned i=0;i<sizeof(raw);i++)if(i<16 || i>=18)assert(raw[i]==0xa5);
        printf("%u %u %u %u %u %u %u",rc,f.source.condition,p->count,f.source.state,p->eoj,
               f.released,f.source.reset_held);
        for(unsigned i=0;i<f.released;i++)printf(" %u",f.order[i]);
        putchar('\n');
        assert(f.reentry==f.attempts);f.source.state=4;
        assert(!tw_source_entry(&f.source,&app,1,TWC_IDENTITY,TWC_CLOSEDS,NULL));
        assert(f.released==count+active);
    }
}
static void lifecycle(void) {
    for(unsigned preview=0;preview<2;preview++)for(unsigned state=6;state<=7;state++)
    for(unsigned initial=0;initial<2;initial++)for(unsigned failure=0;failure<3;failure++) {
        struct fixture f;setup(&f,state,3,1,1);
        f.source.async_backend.context=&f;f.source.async_backend.finish=finish;
        if(preview) {f.source.preview_held=1;f.source.preview_backend.context=&f;f.source.preview_backend.release=release_preview;}
        f.fail=failure==1?2:failure==2?4:0;
        struct tw_pending p={42,0xa5a5a5a5};uint16_t rc=call(&f,TWC_RESET,&p);
        if(failure==1) {
            assert(rc==TWC_FAILURE && f.source.uncertain && f.released==1 && f.source.reset_held);
        } else {
            assert(!rc && !p.count && f.source.state==5 && f.released==3 && !f.finished);
            assert(f.source.reset_held && f.source.reset_page.lease==(void *)(uintptr_t)4 && !f.source.held);
            assert(f.source.pending_unknown==1 && !call(&f,TWC_GET,&p) && !p.count);
            p.count=42;assert(call(&f,TWC_RESET,&p)==TWC_FAILURE && f.released==3 && p.count==42);
            p.count=(uint16_t)initial;rc=call(&f,TWC_ENDXFER,&p);
            if(failure==2)assert(rc==TWC_FAILURE && f.source.uncertain && f.released==3 && f.source.reset_held && !f.finished);
            else {
                assert(rc==(initial?TWC_SUCCESS:TWC_FAILURE) && p.count==initial);
                assert(f.released==4 && !f.source.reset_held && f.finished==1);
                assert(f.preview_releases==preview && f.source.state==(initial?6:5));
            }
        }
        if(f.source.uncertain) {
            unsigned attempts=f.attempts;
            assert(call(&f,TWC_ENDXFER,&p)==TWC_FAILURE);
            assert(tw_source_entry(&f.source,&app,1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==TWC_FAILURE && f.attempts==attempts);
        }
    }
    puts("24 retained RESET lifecycle cases passed");
}
int main(int argc,char **argv) {
    assert(argc==2);
    if(!strcmp(argv[1],"matrix"))matrix();else {assert(!strcmp(argv[1],"lifecycle"));lifecycle();}
    return 0;
}
