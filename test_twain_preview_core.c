/* SPDX-License-Identifier: GPL-2.0-or-later. Private retained-mode adapter. */
#include "twain_core.h"
#include "twain_scan_settings.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static struct {
    struct tw_source source;
    unsigned count,taken,released,clears,ready,closed,completed;
    const char *mode;unsigned char pixels[2][8];
} f;
static const struct tw_identity app={.id=42},identity={.id=77};
static uint16_t call(uint32_t dg,uint16_t dat,uint16_t msg,void *p) {return tw_source_entry(&f.source,&app,dg,dat,msg,p);}
static int is(const char *s) {return !strcmp(f.mode,s);}
static void guarded(void) {uint16_t cc=f.source.condition;assert(f.source.callback_busy && call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==TWC_FAILURE && f.source.condition==cc);}
static uint16_t acquire(void *c,struct tw_page *p) {(void)c;(void)p;assert(0);return 0;}
static int wrong_release(void *c,const struct tw_page *p) {(void)c;(void)p;assert(0);return -1;}
static uint16_t start(void *c,const struct tw_source *s,void *parent) {(void)c;(void)s;(void)parent;assert(0);return 0;}
static uint16_t collect(void *c,int mode,const struct tw_source **s) {(void)c;(void)mode;(void)s;assert(0);return 0;}
static uint16_t finish(void *c) {(void)c;guarded();return 0;}
static uint16_t windows(void *c) {(void)c;guarded();f.closed++;return 0;}
static uint16_t opened(void *c,struct tw_source *s,void *parent) {(void)c;(void)s;(void)parent;guarded();return 0;}
static uint16_t command(void *c,struct tw_source *s,uint16_t action) {(void)c;(void)s;(void)action;assert(0);return 0;}
static uint16_t completed(void *c,struct tw_source *s,uint16_t job,uint16_t cc) {
    (void)c;assert(s==&f.source && job==TWC_SETTINGS_ACCEPT && !cc);guarded();f.completed++;return is("complete-fail")?TWC_CC_LOWMEMORY:0;
}
static uint16_t counted(void *c,uint32_t *n) {(void)c;guarded();*n=f.count;return is("count-fail")?TWC_ASYNC_UNCERTAIN:0;}
static uint16_t described(void *c,const struct tw_source *s,struct tw_image_info *out) {
    (void)c;guarded();assert(s==&f.source && f.count);
    const struct tw_page geometry={.width=3,.height=2,.x_dpi=150,.y_dpi=150,.pixel_type=1};
    return tw_source_describe_page(&geometry,out);
}
static uint16_t take(void *c,const struct tw_source *s,struct tw_page *p,struct tw_palette *palette,struct tw_palette8 caches[4]) {
    (void)c;(void)caches;assert(s==&f.source && f.count && f.taken<2);guarded();
    if(is("take-fail"))return TWC_CC_LOWMEMORY;
    *p=(struct tw_page){f.pixels[f.taken],f.pixels[f.taken],8,3,2,4,150,150,1};memset(palette,0,sizeof(*palette));
    f.count--;f.taken++;return is("dirty-fail")?TWC_CC_LOWMEMORY:0;
}
static int released(void *c,const struct tw_page *p) {(void)c;guarded();assert(p->lease==f.pixels[f.released]);f.released++;return is("release-fail")?-1:0;}
static uint16_t cleared(void *c) {(void)c;guarded();f.clears++;if(is("clear-fail"))return TWC_ASYNC_UNCERTAIN;f.count=0;return 0;}
static uint16_t notify(void *c,const struct tw_identity *s,const struct tw_identity *a,uint16_t msg) {
    (void)c;assert(s->id==77 && a->id==42 && !f.source.callback_busy);
    if(msg==TWC_XFERREADY) {
        assert(f.source.state==6);f.ready++;
        struct tw_pending p={0};assert(!call(1,TWC_PENDING,TWC_GET,&p) && p.count==65535);
    } else assert(msg==0x102);
    return 0;
}
int main(int argc,char **argv) {
    assert(argc==2);f.mode=argv[1];f.count=is("empty")?0:2;
    const struct tw_backend backend={NULL,acquire,wrong_release,NULL,NULL,NULL,NULL,NULL};
    tw_source_initialize(&f.source,&backend,(struct tw_profile){1,150,150});
    assert(tw_source_enable_scan_settings(&f.source));
    const struct tw_event_backend events={NULL,notify,NULL,NULL};assert(tw_source_enable_events(&f.source,&events));
    const struct tw_async_backend async={NULL,start,collect,finish};assert(tw_source_enable_async(&f.source,&async));
    const struct tw_window_backend window={NULL,windows};assert(tw_source_enable_windows(&f.source,&window));
    const struct tw_settings_backend settings={NULL,opened,command,completed};assert(tw_source_enable_settings(&f.source,&settings));
    const struct tw_preview_backend preview={NULL,counted,take,released,cleared,described};assert(tw_source_enable_preview(&f.source,&preview));
    assert(!tw_source_enable_preview(&f.source,&preview));assert(tw_source_accept_preview(&f.source)==TWC_CC_SEQERROR);
    struct tw_identity id=identity;assert(!call(1,TWC_IDENTITY,TWC_OPENDS,&id));
    struct tw_ui ui={1,1,NULL};assert(!call(1,TWC_UI,TWC_ENABLEDS,&ui));f.source.pending_unknown=1;f.source.xfer_mech=2;
    uint16_t cc=tw_source_accept_preview(&f.source);
    if(is("empty")) {assert(cc==TWC_CC_BADVALUE && !f.completed && !f.ready);return 0;}
    if(is("count-fail")) {assert(cc==TWC_CC_OPERATIONERROR && f.source.uncertain && !f.completed && !f.ready);return 0;}
    if(is("complete-fail")) {assert(cc==TWC_CC_LOWMEMORY && !f.source.uncertain && f.source.state==5 && !f.ready && f.count==2);return 0;}
    assert(!cc && f.ready==1 && f.completed==1 && f.source.preview_active);
    for(unsigned i=0;i<2;i++) {
        struct tw_image_info info;uint16_t rc=call(2,TWC_IMAGE_INFO,TWC_GET,&info);
        assert(!rc && info.width==3 && info.height==2 && f.taken==i && f.count==2-i && !f.source.held);
        unsigned char pixels[16384]={0};struct tw_image_memory x={0};x.memory=(struct tw_memory){8,sizeof(pixels),pixels};
        rc=call(2,TWC_IMAGE_MEMORY,TWC_GET,&x);
        if(is("take-fail")) {
            assert(rc==TWC_FAILURE && !f.taken && f.count==2 && !f.source.uncertain);f.mode="normal";
            rc=call(2,TWC_IMAGE_MEMORY,TWC_GET,&x);
        }
        if(is("dirty-fail")) {assert(rc==TWC_FAILURE && f.source.uncertain && f.source.held && f.source.preview_held && f.count==1);return 0;}
        assert(rc==TWC_XFERDONE && x.rows==2 && f.taken==i+1);
        struct tw_pending p={42,0xa5a5a5a5};
        if(is("reset") || is("clear-fail")) {
            rc=call(1,TWC_PENDING,TWC_RESET,&p);
            if(is("clear-fail"))assert(rc==TWC_FAILURE && f.source.uncertain && !f.released && f.source.reset_held && f.count==1 && f.clears==1);
            else {
                assert(!rc && !f.released && f.source.reset_held && !f.count && !p.count && f.source.state==5 && p.eoj==0xa5a5a5a5);
                assert(!call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL) && f.released==1 && !f.source.reset_held);
            }
            return 0;
        }
        rc=call(1,TWC_PENDING,TWC_ENDXFER,&p);
        if(is("release-fail")) {
            assert(rc==TWC_FAILURE && f.released==1 && f.source.uncertain && f.source.held);
            assert(call(1,TWC_UI,TWC_DISABLEDS,&ui)==TWC_FAILURE && f.released==1);return 0;
        }
        assert(!rc && p.count==1-i && p.eoj==0xa5a5a5a5 && f.released==i+1);
    }
    assert(!f.count && f.clears==1 && !f.source.preview_active);
    assert(!call(1,TWC_UI,TWC_DISABLEDS,&ui) && !call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL));assert(f.closed==2);
    return 0;
}
