/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic DSM/UI callbacks only. */
#include "twain_events_win32.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct {
    struct tw_source s;struct tw_identity app,app_snapshot,src_snapshot;unsigned char pixels[8];
    uint32_t load_fail,proc_fail,dsm_result,settings_result,progress_result;
    uint32_t loads,gets,dsm,frees,settings,progress,sequence,src_id,dst_id,notify_message,identity_ok;
    unsigned reenter,released,release_fail,want_modern;
} f;
static struct tw_identity identity={.id=77};
static void *opaque(void) {
#if UINTPTR_MAX > UINT32_MAX
    return (void *)UINT64_C(0x123400000055);
#else
    return (void *)(uintptr_t)0x50000055;
#endif
}
static void step(unsigned value) {f.sequence=f.sequence*10+value;}
static uint16_t call(uint32_t dg,uint16_t dat,uint16_t msg,void *p) {return tw_source_entry(&f.s,&f.app,dg,dat,msg,p);}
static uint16_t dsm(const struct tw_identity *source,const struct tw_identity *app,uint32_t dg,uint16_t dat,uint16_t msg,void *data) {
    assert(dg==1 && !dat && (msg==0x101 || msg==0x102) && !data);f.dsm++;step(5);f.src_id=source->id;f.dst_id=app->id;f.notify_message=msg;
    assert(source!=&f.s.identity && app!=&f.s.application);f.identity_ok=!memcmp(source,&f.src_snapshot,sizeof(*source)) && !memcmp(app,&f.app_snapshot,sizeof(*app));assert(f.identity_ok);
    if(f.reenter==1) {struct tw_image_info info;assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info) && info.width==3 && info.height==2 && f.s.state==6);}
    if(f.reenter==2) {assert(!call(1,3,TWC_CLOSEDS,NULL));assert(!call(1,3,TWC_OPENDS,&identity));assert(!memcmp(source,&f.src_snapshot,sizeof(*source)) && !memcmp(app,&f.app_snapshot,sizeof(*app)));}
    return (uint16_t)f.dsm_result;
}
void *LoadLibraryW(const uint16_t *name) {const char *expected=f.want_modern?"TWAINDSM.DLL":"TWAIN_32.DLL";for(unsigned i=0;i<=strlen(expected);i++)assert(name[i]==(unsigned char)expected[i]);f.loads++;step(3);return f.load_fail?NULL:opaque();}
tw_dsm_entry GetProcAddress(void *module,const char *name) {assert(module==opaque() && !strcmp(name,"DSM_Entry"));f.gets++;step(4);return f.proc_fail?NULL:dsm;}
int FreeLibrary(void *module) {assert(module==opaque());f.frees++;step(6);return 1;}
static int settings(void *context,const void *event) {assert(context==&f && event);f.settings++;step(1);return (int)f.settings_result;}
static int progress(void *context,const void *event) {assert(context==&f && event);f.progress++;step(2);return (int)f.progress_result;}
static uint16_t acquire(void *context,struct tw_page *p) {assert(context==&f);*p=(struct tw_page){f.pixels,&f,8,3,2,4,150,150,1};return 0;}
static int release_page(void *context,const struct tw_page *p) {assert(context==&f && p->lease==&f);f.released++;return f.release_fail?-1:0;}
static void pattern(struct tw_identity *id,unsigned seed,unsigned value) {unsigned char *p=(void *)id;for(unsigned i=0;i<sizeof(*id);i++)p[i]=(unsigned char)(seed+i*37);id->id=value;}
static void open_source(unsigned has_settings) {
    memset(&f,0,sizeof(f));pattern(&f.app,29,42);f.app_snapshot=f.app;const struct tw_backend b={&f,acquire,release_page,NULL,NULL,NULL,NULL,NULL};tw_source_initialize(&f.s,&b,(struct tw_profile){1,150,150});
    struct tw_event_backend events=*tw_events_win32_backend();events.context=&f;events.settings_event=has_settings?settings:NULL;events.progress_event=progress;
    assert(tw_source_enable_events(&f.s,&events) && !tw_source_enable_events(&f.s,&events));assert(!call(1,3,TWC_OPENDS,&identity));pattern(&f.s.identity,53,77);f.src_snapshot=f.s.identity;
}
/*16 input words: action,state,condition,event-message,TWMessage,DG,DAT,
 * foreign,settings-present,settings-consumes,progress-consumes,load-fails,
 * proc-fails,DSM-return,notify-message,initial-close-requested.
 *17 output words plus32 protected event bytes; pointers are excluded. */
int te_reference(const uint32_t *input,unsigned char *output) {
    assert(input && output);open_source(input[8]);f.s.state=(uint16_t)input[1];f.s.condition=(uint16_t)input[2];f.s.close_requested=(uint16_t)input[15];f.settings_result=input[9];f.progress_result=input[10];f.load_fail=input[11];f.proc_fail=input[12];f.dsm_result=input[13];
    struct prefix {void *window;uint32_t message;} message={opaque(),input[3]};struct {unsigned char before[16];struct tw_event event;unsigned char after[16];} guarded;memset(&guarded,0xa5,sizeof(guarded));guarded.event=(struct tw_event){&message,(uint16_t)input[4]};uint16_t rc=0;
    if(!input[0]) {struct tw_identity origin=f.app;if(input[7])origin.id=43;rc=tw_source_entry(&f.s,&origin,input[5],(uint16_t)input[6],TWC_PROCESSEVENT,&guarded.event);}
    else (void)tw_source_notify(&f.s,(uint16_t)input[14]);
    uint32_t words[17]={rc,f.s.condition,f.s.state,guarded.event.message,f.s.close_requested,f.loads,f.gets,f.dsm,f.frees,f.settings,f.progress,f.sequence,f.src_id,f.dst_id,f.notify_message,f.identity_ok,f.s.owner};
    for(unsigned i=0;i<17;i++) {
        for(unsigned j=0;j<4;j++)output[4*i+j]=(unsigned char)(words[i]>>(8*j));
    }
    memcpy(output+68,guarded.before,16);memcpy(output+84,guarded.after,16);assert(!call(1,3,TWC_CLOSEDS,NULL));return 0;
}
#ifndef TE_BRIDGE_ONLY
int main(void) {
    unsigned groups=0;struct tw_source s;tw_source_initialize(&s,NULL,(struct tw_profile){1,150,150});struct tw_event_backend empty={0};assert(!tw_source_enable_events(NULL,tw_events_win32_backend()) && !tw_source_enable_events(&s,NULL) && !tw_source_enable_events(&s,&empty));assert(tw_source_enable_events(&s,tw_events_win32_backend()) && !tw_source_enable_events(&s,tw_events_win32_backend()));groups++;
    open_source(1);assert(!memcmp(&f.s.application,&f.app_snapshot,156));memset(f.app.product,0x5b,34);f.s.condition=29;assert(tw_source_notify(&f.s,0x101) && f.s.state==6 && f.s.condition==29 && f.identity_ok && f.sequence==3456);assert(!call(1,3,TWC_CLOSEDS,NULL) && !f.s.application.id);groups++;
    for(unsigned initial=4;initial<=7;initial++) {
        open_source(1);f.s.state=(uint16_t)initial;f.s.condition=29;struct {void *window;uint32_t message;} msg={opaque(),0x108a};struct tw_event e={&msg,0xa55a};assert(call(99,65535,TWC_PROCESSEVENT,&e)==5 && e.message==0xa55a && f.s.condition==29 && f.s.state==6 && !f.settings && !f.progress && f.dsm==1);assert(!call(1,3,TWC_CLOSEDS,NULL));groups++;
    }
    for(unsigned setting=0;setting<2;setting++)for(unsigned consumed=0;consumed<2;consumed++) {
        open_source(1);f.s.condition=29;f.settings_result=setting;f.progress_result=consumed;struct {void *window;uint32_t message;} msg={opaque(),0x100};struct tw_event e={&msg,0xa55a};uint16_t rc=call(1,2,TWC_PROCESSEVENT,&e);assert(rc==(setting||consumed?4:5) && e.message==(setting||consumed?0:0xa55a) && f.s.condition==29 && f.s.state==4 && f.sequence==(setting?1u:12u) && !f.dsm);assert(!call(1,3,TWC_CLOSEDS,NULL));groups++;
    }
    for(unsigned failure=0;failure<3;failure++) {
        open_source(0);f.s.condition=29;f.load_fail=failure==0;f.proc_fail=failure==1;f.dsm_result=failure==2?1:0;assert(!tw_source_notify(&f.s,0x101) && f.s.state==6 && f.s.condition==29 && f.loads==1 && f.gets==(failure!=0) && f.frees==(failure!=0) && f.dsm==(failure==2));assert(!call(1,3,TWC_CLOSEDS,NULL));groups++;
    }
    for(unsigned failure=0;failure<2;failure++) {
        open_source(0);f.s.condition=29;f.dsm_result=failure;assert(tw_source_notify(&f.s,0x102)==!failure && f.s.state==4 && f.s.condition==29 && f.s.close_requested==!failure && f.sequence==3456);assert(!call(1,3,TWC_CLOSEDS,NULL));groups++;
    }
    open_source(0);struct tw_ui ui={0,1,NULL};assert(!call(1,9,TWC_ENABLEDS,&ui) && !ui.modal_ui && f.s.state==6 && f.s.ready_event);f.reenter=1;assert(tw_source_notify(&f.s,0x101) && f.s.state==6 && f.s.held && !f.s.ready_event);assert(!call(1,3,TWC_CLOSEDS,NULL) && f.released==1);groups++;
    open_source(0);f.reenter=2;assert(tw_source_notify(&f.s,0x102) && !f.s.close_requested && f.s.state==4 && f.identity_ok);assert(!call(1,3,TWC_CLOSEDS,NULL));groups++;
    for(unsigned initial=5;initial<=7;initial++) {
        open_source(0);assert(!call(1,9,TWC_ENABLEDS,&ui));f.s.state=(uint16_t)initial;assert(!call(1,9,TWC_DISABLEDS,&ui) && f.s.state==4 && f.released==1 && !f.s.held && !f.s.ready_event);assert(!call(1,3,TWC_CLOSEDS,NULL));groups++;
    }
    open_source(1);f.s.condition=29;struct tw_identity foreign=f.app;foreign.id=43;struct {void *window;uint32_t message;} msg={opaque(),0x108a};struct tw_event e={&msg,0xa55a};assert(tw_source_entry(&f.s,&foreign,1,2,TWC_PROCESSEVENT,&e)==1 && f.s.condition==29 && f.s.state==4 && e.message==0xa55a && !f.loads && !f.settings);assert(!call(1,3,TWC_CLOSEDS,NULL));groups++;
    open_source(0);f.s.condition=29;assert(!tw_source_notify(NULL,0x101) && !tw_source_notify(&f.s,0x103) && f.s.condition==29);f.s.acquiring=1;assert(!tw_source_notify(&f.s,0x101));f.s.acquiring=0;f.s.uncertain=1;assert(!tw_source_notify(&f.s,0x101) && !f.loads && f.s.state==4);f.s.uncertain=0;assert(!call(1,3,TWC_CLOSEDS,NULL) && !tw_source_notify(&f.s,0x101));groups++;
    open_source(0);assert(!call(1,9,TWC_ENABLEDS,&ui));f.release_fail=1;assert(call(1,9,TWC_DISABLEDS,&ui)==1 && f.s.condition==5 && f.s.uncertain && f.released==1 && f.s.state==6);assert(call(1,9,TWC_DISABLEDS,&ui)==1 && call(1,3,TWC_CLOSEDS,NULL)==1 && f.released==1);groups++;
    const uint32_t flags[]={3,0x20000003,0x10000003,0x30000003};
    for(unsigned i=0;i<4;i++) {
        open_source(0);f.s.application.groups=flags[i];f.app_snapshot=f.s.application;f.want_modern=i>=2;
        assert(tw_source_notify(&f.s,0x101) && f.sequence==3456 && f.loads==1 && f.dsm==1 && f.frees==1);
        assert(!call(1,3,TWC_CLOSEDS,NULL));groups++;
    }
    for(unsigned failure=0;failure<3;failure++) {
        open_source(0);f.s.application.groups=0x30000003;f.app_snapshot=f.s.application;f.want_modern=1;
        f.load_fail=failure==0;f.proc_fail=failure==1;f.dsm_result=failure==2?1:0;
        assert(!tw_source_notify(&f.s,0x101) && f.loads==1 && f.gets==(failure!=0) && f.frees==(failure!=0) && f.dsm==(failure==2));
        assert(!call(1,3,TWC_CLOSEDS,NULL));groups++;
    }
    open_source(0);assert(!call(1,3,TWC_CLOSEDS,NULL));f.app.groups=0x30000003;f.app_snapshot=f.app;
    assert(!call(1,3,TWC_OPENDS,&identity));f.src_snapshot=f.s.identity;f.want_modern=1;f.app.groups=3;
    assert(tw_source_notify(&f.s,0x101) && f.identity_ok && f.sequence==3456 && f.loads==1);
    assert(!call(1,3,TWC_CLOSEDS,NULL));groups++;
    assert(groups==31);puts("31 DSM notification, event routing, reentry and disable groups passed; synthetic only");return 0;
}
#endif
