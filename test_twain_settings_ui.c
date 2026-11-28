/* SPDX-License-Identifier: GPL-2.0-or-later. Portable settings lifecycle,
 * synthetic acquisition/GUI/DSM callbacks; no OS, device or document. */
#include "twain_core.h"
#include "scan_edit_order.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct {
    struct tw_source source,snapshot;const char *mode;unsigned starts,collects,finishes,releases,opened,completed,closed,ready,close,available,active,cancels,command;
    unsigned char pixels[8],retained[8];uint16_t job;struct tw_scan_request request;
} f;
static const struct tw_identity app={.id=42},identity={.id=77};
static int is(const char *mode) {return !strcmp(f.mode,mode);}
static uint16_t call(uint32_t dg,uint16_t dat,uint16_t msg,void *data) {return tw_source_entry(&f.source,&app,dg,dat,msg,data);}
static uint16_t acquire(void *context,struct tw_page *page) {(void)context;(void)page;abort();}
static int release(void *context,const struct tw_page *page) {assert(context==&f && page->data==f.pixels && page->lease==&f);f.releases++;return is("release-fail")?-1:0;}
static uint16_t finish(void *context) {assert(context==&f && !f.active);f.finishes++;return is("finish-fail") && f.starts?TWC_ASYNC_UNCERTAIN:0;}
static uint16_t start(void *context,const struct tw_source *s,void *parent) {
    assert(context==&f && s==&f.source && parent==(void *)(uintptr_t)50 && s->callback_busy && s->acquiring && s->async_pending && s->state==5 && !f.active);
    f.snapshot=*s;f.snapshot.state=4;assert(!tw_source_scan_request(s,&f.request));f.starts++;f.job=s->settings_job;
    if(f.job==TWC_SETTINGS_PREVIEW)assert(s->profile.x_dpi==150 && s->profile.y_dpi==150 && s->scan_roi.left==0 && s->scan_roi.top==0 && s->scan_roi.right==8500 && s->scan_roi.bottom==11690 && !s->orientation && !s->brightness && !s->contrast && !s->edits.count && s->profile.pixel_type==(is("raw-indexed")?2:1));
    else assert(f.job==TWC_SETTINGS_ACCEPT && s->profile.x_dpi==300 && s->scan_roi.left==1000 && s->scan_roi.top==2000 && s->scan_roi.right==3000 && s->scan_roi.bottom==5000 && s->orientation==5);
    if(f.job==TWC_SETTINGS_ACCEPT)assert(te_get(&s->edits,0,0)==1 && te_get(&s->edits,7,0)==37 && te_get(&s->edits,8,0)==-37 && te_get(&s->edits,9,0)==1000 && te_get(&s->edits,10,0)==683 && te_get(&s->edits,3,0)==-683);
    uint16_t condition=f.source.condition;assert(call(1,TWC_STATUS,TWC_GET,NULL)==TWC_FAILURE && f.source.condition==condition);
    if(is("start-fail"))return TWC_CC_LOWMEMORY;
    if(is("start-uncertain"))return TWC_ASYNC_UNCERTAIN;
    f.active=1;return 0;
}
static uint16_t collect(void *context,int mode,const struct tw_source **snapshot) {
    assert(context==&f && f.active && snapshot);f.collects++;*snapshot=NULL;
    if(mode==1) {f.cancels++;if(!is("cancel-pending"))f.available=1;}
    if(!f.available)return TWC_ASYNC_PENDING;
    if(is("collect-uncertain"))return TWC_ASYNC_UNCERTAIN;
    f.active=0;*snapshot=&f.snapshot;
    if(is("wrong-generation"))f.snapshot.async_generation++;
    if(is("dirty")) {f.snapshot.page.lease=&f;return TWC_CC_OPERATIONERROR;}
    if(is("error"))return TWC_CC_NODS;
    if(f.cancels || is("cancelled"))return TWC_ACQUIRE_CANCEL;
    f.snapshot.page=(struct tw_page){f.pixels,&f,8,is("raw-indexed")?1:3,2,4,f.job==TWC_SETTINGS_PREVIEW?150:300,f.job==TWC_SETTINGS_PREVIEW?150:300,f.snapshot.profile.pixel_type};
    if(is("bad-page"))f.snapshot.page.width=0;
    return 0;
}
static uint16_t close_windows(void *context) {assert(context==&f && !f.source.held && !f.active && f.source.callback_busy);f.closed++;return is("close-uncertain")?TWC_ASYNC_UNCERTAIN:0;}
static uint16_t notify(void *context,const struct tw_identity *source,const struct tw_identity *application,uint16_t message) {
    assert(context==&f && source->id==77 && application->id==42 && !f.source.acquiring);
    if(message==0x101) {f.ready++;assert(f.source.state==6);}
    else {assert(message==0x102);f.close++;if(is("cancel-reentry"))assert(!call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL) && f.source.state==3);}
    return 0;
}
static uint16_t open_settings(void *context,struct tw_source *s,void *parent) {
    assert(context==&f && s==&f.source && parent==(void *)(uintptr_t)50 && s->state==5 && s->settings_active && s->callback_busy);f.opened++;
    assert(call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==TWC_FAILURE);
    return is("open-fail")?TWC_CC_LOWMEMORY:is("open-uncertain")?TWC_ASYNC_UNCERTAIN:0;
}
static uint16_t complete(void *context,struct tw_source *s,uint16_t job,uint16_t cc) {
    assert(context==&f && s==&f.source && s->callback_busy && !s->acquiring && !f.active && job==f.job);f.completed++;
    if(!cc) {assert(s->held && s->page.data==f.pixels);memcpy(f.retained,s->page.data,8);}
    uint16_t condition=s->condition;assert(call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==TWC_FAILURE && condition==s->condition);
    return is("view-fail")?TWC_CC_LOWMEMORY:is("view-uncertain")?TWC_ASYNC_UNCERTAIN:0;
}
static uint16_t command(void *context,struct tw_source *s,uint16_t action) {
    assert(context==&f && s==&f.source);f.command++;
    return action==3?tw_source_settings_cancel(s):tw_source_settings_scan(s,action,(void *)(uintptr_t)50);
}
static void event(uint32_t message,uint32_t session,uint32_t generation) {
    struct message {void *window;uint32_t message;uintptr_t session;intptr_t generation;} m={(void *)(uintptr_t)50,message,session,(intptr_t)generation};struct tw_event e={&m,0x7788};assert(call(1,TWC_EVENT,TWC_PROCESSEVENT,&e)==TWC_NOTDSEVENT && e.message==0x7788);
}
static void setup(void) {
    struct tw_backend b={.context=&f,.acquire=acquire,.release=release};struct tw_profile p={1,150,150};tw_source_initialize(&f.source,&b,p);
    const struct tw_event_backend events={&f,notify,NULL,NULL};const struct tw_async_backend async={&f,start,collect,finish};const struct tw_window_backend windows={&f,close_windows};const struct tw_settings_backend settings={&f,open_settings,command,complete};
    assert(!tw_source_enable_settings(&f.source,&settings));assert(tw_source_enable_scan_settings(&f.source) && tw_source_enable_events(&f.source,&events) && tw_source_enable_async(&f.source,&async) && tw_source_enable_windows(&f.source,&windows) && tw_source_enable_settings(&f.source,&settings));assert(!tw_source_enable_settings(&f.source,&settings));
    assert(!call(1,TWC_IDENTITY,TWC_OPENDS,(void *)&identity));f.source.profile.x_dpi=f.source.profile.y_dpi=300;f.source.scan_roi=(struct tw_rect_mils){1000,2000,3000,5000};f.source.brightness=37;f.source.contrast=19;assert(!tw_source_set_scan_orientation(&f.source,5));
    assert(!tw_source_set_scan_edit(&f.source,0,1) && !tw_source_set_scan_edit(&f.source,7,37) && !tw_source_set_scan_edit(&f.source,8,-37) && !tw_source_set_scan_edit(&f.source,9,1000) && !tw_source_set_scan_edit(&f.source,10,683) && !tw_source_set_scan_edit(&f.source,3,-683));
    if(is("raw-bw") || is("raw-indexed"))f.source.profile.pixel_type=is("raw-bw")?0:3;
    for(unsigned i=0;i<8;i++)f.pixels[i]=(unsigned char)(i*31+7);
}
int main(int argc,char **argv) {
    assert(argc==2);f.mode=argv[1];setup();struct tw_ui ui={1,1,(void *)(uintptr_t)50};uint16_t rc=call(1,TWC_UI,TWC_ENABLEDS,&ui);
    if(is("open-fail")) {assert(rc==1 && f.source.state==4 && !f.source.settings_active && !f.source.uncertain);goto done;}
    if(is("open-uncertain")) {assert(rc==1 && f.source.state==5 && f.source.uncertain && f.source.settings_active);goto done;}
    assert(!rc && !ui.modal_ui && f.opened==1 && !f.starts && f.source.state==5 && f.source.settings_active);
    uint32_t session=f.source.session_generation,generation=f.source.settings_generation;
    if(is("stale-command")) {event(0x108b,session+1,generation);event(0x108c,session,generation+1);assert(!f.command && !f.starts);goto cleanup;}
    if(is("idle-cancel") || is("cancel-reentry")) {event(0x108d,session,generation);assert(f.close==1 && !f.ready && !f.starts);if(is("cancel-reentry")) {assert(f.source.state==3);goto done;}goto cleanup;}
    if(is("invalid-final")) {f.source.profile.y_dpi=600;event(0x108c,session,generation);assert(!f.starts && !f.source.async_pending && !f.source.settings_job && f.source.state==5);goto cleanup;}
    int final=is("final") || is("final-error") || is("final-cancel");
    if(is("restore-axis"))f.source.profile.y_dpi=600;
    event(final?0x108c:0x108b,session,generation);
    if(is("start-fail")) {assert(f.starts==1 && !f.source.async_pending && !f.source.acquiring && !f.source.uncertain && f.source.state==5);goto cleanup;}
    if(is("start-uncertain")) {assert(f.starts==1 && f.source.uncertain && f.source.async_pending);goto done;}
    assert(f.starts==1 && f.source.state==5 && f.source.async_pending && f.source.acquiring && f.source.profile.x_dpi==300 && f.source.profile.y_dpi==300 && f.source.scan_roi.left==1000 && f.source.scan_roi.top==2000 && f.source.brightness==37 && f.source.contrast==19 && f.source.orientation==5);
    assert(f.source.profile.pixel_type==(is("raw-bw")?0:is("raw-indexed")?3:1));
    assert(te_get(&f.source.edits,0,0)==1 && te_get(&f.source.edits,7,0)==37 && te_get(&f.source.edits,8,0)==-37 && te_get(&f.source.edits,9,0)==1000 && te_get(&f.source.edits,10,0)==683 && te_get(&f.source.edits,3,0)==-683);
    if(is("busy-command")) {event(0x108b,session,generation);event(0x108c,session,generation);assert(f.starts==1 && f.source.async_pending);}
    if(is("cancel-pending")) {event(0x108d,session,generation);assert(f.source.async_pending && f.source.settings_cancelled && !f.close);f.available=1;}
    else if(is("busy-cancel") || is("final-cancel")) {event(0x108d,session,generation);assert(f.close==1 && !f.ready && !f.source.held && !f.source.async_pending);goto cleanup;}
    else f.available=1;
    if(is("final-error"))f.mode="error";
    event(0x108a,session,f.source.async_generation);
    if(is("collect-uncertain") || is("wrong-generation") || is("dirty") || is("release-fail") || is("finish-fail") || is("view-uncertain")) {assert(f.source.uncertain && !f.ready);goto done;}
    if(final) {assert(f.source.state==6 && f.ready==1 && !f.source.async_pending);struct tw_pending pending;assert(!call(1,TWC_PENDING,TWC_RESET,&pending));assert(!f.source.held && f.source.state==5);}
    else {assert(f.source.state==5 && !f.ready && !f.source.held && !f.source.async_pending && !f.source.settings_job);if(is("cancel-pending"))assert(f.close==1);if(!is("error") && !is("cancelled") && !is("bad-page") && !is("cancel-pending"))assert(!memcmp(f.retained,f.pixels,8));}
    event(0x108a,session,f.source.async_generation);assert(f.ready==(unsigned)final);
    if(is("preview-final")) {
        assert(f.source.pending_unknown==1 && f.source.state==5);
        event(0x108c,session,generation);assert(f.active && f.job==TWC_SETTINGS_ACCEPT && f.source.pending_unknown==1);
        event(0x108a,session,f.source.async_generation);assert(f.ready==1 && f.source.state==6 && f.source.held);
        struct tw_pending p={123,0xdecafbad};assert(!call(1,TWC_PENDING,TWC_GET,&p) && p.count==65535 && p.eoj==0xdecafbad);
        assert(!call(1,TWC_PENDING,TWC_RESET,&p) && !p.count && p.eoj==0xdecafbad && f.source.pending_unknown && f.source.reset_held && f.releases==1);
    }
cleanup:
    if(is("close-uncertain")) {assert(call(1,TWC_UI,TWC_DISABLEDS,&ui)==1 && f.source.uncertain && f.source.state==5);goto done;}
    assert(!call(1,TWC_UI,TWC_DISABLEDS,&ui) && f.source.state==4 && !f.source.settings_active && !f.source.held);assert(!call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL) && f.source.state==3);
done:
    printf("%s settings lifecycle passed; synthetic only\n",argv[1]);return 0;
}
