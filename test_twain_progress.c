/* SPDX-License-Identifier: GPL-2.0-or-later. Native UI API fixtures, no scanner. */
#include "twain_progress_win32.h"
#include "twain_progress_win32_api.h"
#include "twain_scan_settings.h"
#include <assert.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct {
    const char *mode;unsigned pin,alive,gets,frees,creates,destroys,shows,last_show,cancels;
    unsigned sends,posts,peeks,translated,dispatched,dialog_checks,lock_fail,alloc_fail;
    unsigned queue,dialog_consumes,in_worker,position,phase,sequence;
    char caption[64];void *target;tw_dialog_procedure procedure;
    struct tw_source *source;unsigned reentries;
} f;
static int mode(const char *s) {return !strcmp(f.mode,s);}
static void *opaque(unsigned n) {
#if UINTPTR_MAX > UINT32_MAX
    return (void *)(UINT64_C(0x123400000000)+n);
#else
    return (void *)(uintptr_t)(0x50000000u+n);
#endif
}
static void gui(void) {assert(!f.in_worker);}
uint32_t GetCurrentThreadId(void) {return mode("wrong-thread") && f.creates?77:f.in_worker?77:41;}
int GetModuleHandleExW(uint32_t flags,const uint16_t *address,void **out) {
    gui();assert(flags==4 && (uintptr_t)address==(uintptr_t)tw_progress_win32_procedure && out && !f.pin);f.gets++;
    *out=NULL;if(mode("module-fail"))return 0;if(mode("module-empty"))return 1;
    *out=opaque(1);f.pin=1;return !mode("module-dirty");
}
int FreeLibrary(void *module) {
    gui();assert(module==opaque(1) && f.pin && !f.alive);f.frees++;f.sequence=f.sequence*10+3;
    if(mode("module-free-fail") || mode("start-free-fail"))return 0;
    f.pin=0;return 1;
}
int InitCommonControlsEx(const struct tw_common_controls *c) {gui();assert(f.pin && c->size==8 && c->classes==0x20);return !mode("common-fail") && !mode("start-free-fail");}
static uint16_t u16(const unsigned char *p) {return (uint16_t)(p[0]|(unsigned)p[1]<<8);}
static uint32_t u32(const unsigned char *p) {return u16(p)|(uint32_t)u16(p+2)<<16;}
static size_t string(const unsigned char *p,size_t o,const char *s) {for(size_t i=0;;i++) {assert(u16(p+o)==(unsigned char)s[i]);o+=2;if(!s[i])return o;}}
static void template_check(const unsigned char *p) {
    assert(!((uintptr_t)p&3) && u32(p)==0x80c000c8 && !u32(p+4) && u16(p+8)==3 && !u32(p+10) && u16(p+14)==226 && u16(p+16)==67 && !u32(p+18));
    size_t o=string(p,22,"Scanning Progress");assert(u16(p+o)==8);o=string(p,o+2,"MS Shell Dlg");
    const uint32_t styles[]={0x50010000,0x50800000,0x50020000};const unsigned geometry[][5]={{169,46,50,14,2},{7,27,212,11,1026},{7,7,212,15,1027}};
    for(unsigned i=0;i<3;i++) {
        o=(o+3)&~(size_t)3;assert(u32(p+o)==styles[i] && !u32(p+o+4));
        for(unsigned j=0;j<5;j++) {assert(u16(p+o+8+2*j)==geometry[i][j]);}o+=18;
        if(i==1)o=string(p,o,"msctls_progress32");else {assert(u16(p+o)==65535 && u16(p+o+2)==(i==0?128:130));o+=4;}
        o=string(p,o,i==0?"Cancel":"");assert(!u16(p+o));o+=2;
    }
    assert(o<1024);
}
void *CreateDialogIndirectParamW(void *module,const void *t,void *parent,tw_dialog_procedure proc,intptr_t init) {
    gui();assert(f.pin && module==opaque(1) && parent==opaque(2) && proc==tw_progress_win32_procedure && init && !f.alive);template_check(t);f.creates++;f.procedure=proc;
    if(mode("create-fail"))return NULL;
    f.alive=1;
    if(!mode("create-no-init"))assert(proc(opaque(3),0x110,0,init)==1);
    return mode("create-dirty")?NULL:mode("create-mismatch")?opaque(99):opaque(3);
}
int DestroyWindow(void *window) {
    gui();assert(f.pin && f.alive && window==opaque(3));f.destroys++;f.sequence=f.sequence*10+2;
    if(mode("cleanup-reentry")) {
        const struct tw_identity origin={.id=42};uint16_t condition=f.source->condition;
        assert(f.source->callback_busy && tw_source_entry(f.source,&origin,1,3,TWC_CLOSEDS,NULL)==1 && f.source->condition==condition && f.source->owner==42 && f.source->state==6 && !f.source->held);f.reentries++;
    }
    if(mode("destroy-fail") || mode("cleanup-fail"))return 0;
    if(!mode("destroy-no-nc")) {assert(!f.procedure(window,0x82,0,0));f.alive=0;}
    return 1;
}
int ShowWindow(void *window,int show) {gui();assert(f.pin && f.alive && window==opaque(3) && (show==0 || show==1));f.shows++;f.last_show=(unsigned)show;return 0;}
int IsWindowVisible(void *window) {gui();assert(window==opaque(4));return !mode("cancel-hidden");}
void *SetActiveWindow(void *window) {gui();assert(f.pin && f.alive && window==opaque(3));return opaque(2);}
int IsDialogMessageW(void *window,struct tw_win32_message *m) {gui();assert(f.pin && f.alive && window==opaque(3) && m);f.dialog_checks++;return (int)f.dialog_consumes;}
intptr_t SendDlgItemMessageW(void *window,int id,uint32_t msg,uintptr_t w,intptr_t l) {
    gui();assert(f.pin && f.alive && window==opaque(3) && id==1026);f.sends++;
    if(msg==0x406)assert(!w && l==100);else if(msg==0x2001)assert(!w && l==0xffffff);else if(msg==0x409)assert(!w && l==0x3cc828);else {assert(msg==0x402 && !l);f.position=(unsigned)w;}
    return 0;
}
int SetDlgItemTextW(void *window,int id,const uint16_t *text) {
    gui();assert(f.pin && f.alive && window==opaque(3) && id==1027 && text);unsigned i=0;
    for(;text[i];i++) {assert(i<sizeof(f.caption)-1 && text[i]<128);f.caption[i]=(char)text[i];}f.caption[i]=0;return 1;
}
int PostMessageW(void *window,uint32_t msg,uintptr_t w,intptr_t l) {
    assert(f.pin && f.alive && window==opaque(3) && msg==0x40a);f.posts++;f.target=window;f.phase=(unsigned)w;f.position=(uint32_t)l;return 1;
}
int PeekMessageW(struct tw_win32_message *m,void *window,uint32_t first,uint32_t last,uint32_t remove) {
    gui();assert(f.pin && f.alive && m && window==opaque(3) && !first && !last && remove==1);f.peeks++;
    if(!f.queue)return 0;
    f.queue--;memset(m,0,sizeof(*m));m->window=window;m->message=0x100;m->w=9;return 1;
}
int TranslateMessage(const struct tw_win32_message *m) {gui();assert(m && m->window==opaque(3));f.translated++;return 1;}
intptr_t DispatchMessageW(const struct tw_win32_message *m) {
    gui();assert(m && m->window==opaque(3));f.dispatched++;
    if(mode("memory-reentry")) {
        const struct tw_identity origin={.id=42};uint16_t condition=f.source->condition;
        assert(f.source->callback_busy && tw_source_entry(f.source,&origin,1,3,TWC_CLOSEDS,NULL)==1 && f.source->condition==condition && f.source->owner==42 && f.source->held);f.reentries++;
    }
    return 0;
}
static uint16_t cancel(void *context) {gui();assert(context==&f);f.cancels++;return mode("cancel-fail")?TWC_ASYNC_UNCERTAIN:0;}
static uint16_t open_view(int show) {return tw_progress_win32_open(opaque(2),show,&f,cancel);}
static void clean(void) {assert(!tw_progress_win32_close(NULL) && !f.pin && !f.alive);unsigned frees=f.frees;assert(!tw_progress_win32_close(NULL) && f.frees==frees);}
static void *allocate(void *c,uint32_t n) {(void)c;return f.alloc_fail?NULL:calloc(1,n);}
static void *lock(void *c,void *p) {(void)c;return f.lock_fail?NULL:p;}
static void unlock(void *c,void *p) {(void)c;assert(p);}
static void release_container(void *c,void *p) {(void)c;free(p);}
static unsigned char pixels[4];
static uint16_t acquire(void *c,struct tw_page *p) {(void)c;*p=(struct tw_page){pixels,pixels,4,2,2,2,150,150,1};return 0;}
static int release_page(void *c,const struct tw_page *p) {(void)c;assert(p->lease==pixels && f.pin && f.alive);f.sequence=f.sequence*10+1;return 0;}
static uint16_t notify(void *c,const struct tw_identity *s,const struct tw_identity *a,uint16_t message) {(void)c;(void)s;(void)a;(void)message;return 0;}
static struct tw_identity app={.id=42},identity={.id=77};
static uint16_t call(struct tw_source *s,uint16_t dat,uint16_t msg,void *p) {return tw_source_entry(s,&app,1,dat,msg,p);}
static void source_open(struct tw_source *s,int windows) {
    const struct tw_backend b={NULL,acquire,release_page,NULL,allocate,lock,unlock,release_container};tw_source_initialize(s,&b,(struct tw_profile){1,150,150});assert(tw_source_enable_scan_settings(s));
    const struct tw_event_backend events={NULL,notify,NULL,tw_progress_win32_event};assert(tw_source_enable_events(s,&events));
    const struct tw_window_backend close={NULL,tw_progress_win32_close};if(windows)assert(tw_source_enable_windows(s,&close) && !tw_source_enable_windows(s,&close));
    if(mode("memory-reentry")) {const struct tw_memory_control memory={NULL,tw_progress_win32_cancelled,tw_progress_win32_memory};assert(tw_source_enable_memory_control(s,&memory));}
    assert(!call(s,3,TWC_OPENDS,&identity));
    f.source=s;
}
static uint32_t cap_read(struct tw_source *s,uint16_t msg) {
    struct tw_capability c={0x100b,0,NULL};assert(!call(s,1,msg,&c) && c.container==5);struct tw_onevalue *v=c.handle;assert(v->type==6);uint32_t n=v->item;free(v);return n;
}
static void indicators(void) {
    struct tw_source s;source_open(&s,0);assert(cap_read(&s,TWC_GET)==1 && cap_read(&s,TWC_GETCURRENT)==1);
    struct tw_onevalue value={65535,0};struct tw_capability c={0x100b,5,&value};assert(!call(&s,1,TWC_SET,&c) && !s.indicators && !s.condition);
    assert(cap_read(&s,TWC_GETDEFAULT)==1 && !s.indicators && !cap_read(&s,TWC_GETCURRENT));
    c.container=4;value.item=9;assert(!call(&s,1,TWC_SET,&c) && !s.indicators && !s.condition);
    c.container=5;f.lock_fail=1;assert(!call(&s,1,TWC_SET,&c) && !s.indicators && !s.condition);f.lock_fail=0;
    const uint32_t values[]={1,65536,0xffffffff,0};
    for(unsigned i=0;i<4;i++) {value.type=(uint16_t)i;value.item=values[i];assert(!call(&s,1,TWC_SET,&c) && s.indicators==!!values[i] && !s.condition);}
    s.state=5;assert(call(&s,1,TWC_RESET,&c)==1 && s.condition==11 && !s.indicators);s.state=4;
    f.alloc_fail=1;assert(call(&s,1,TWC_RESET,&c)==1 && s.condition==2 && s.indicators==1);f.alloc_fail=0;
    assert(cap_read(&s,TWC_GETCURRENT)==1);c=(struct tw_capability){0x1005,0,NULL};assert(!call(&s,1,TWC_GET,&c));unsigned char *p=c.handle;assert(u32(p+2)==17);unsigned found=0;for(unsigned i=0;i<17;i++)found+=u16(p+6+2*i)==0x100b;assert(found==1);free(p);
    c=(struct tw_capability){0x100b,0,NULL};assert(call(&s,1,TWC_QUERYSUPPORT,&c)==1 && !s.condition && !c.handle);assert(!call(&s,3,TWC_CLOSEDS,NULL));
}
static void *worker(void *target) {f.in_worker=1;tw_progress_win32_update(target,0x6aa,3,7);f.in_worker=0;return NULL;}
int tp_progress_reference(uint32_t phase,uint32_t packed,unsigned char *out) {
    if(!f.mode) {f.mode="reference";assert(!open_view(1));}
    memset(out,0,72);uint32_t result=(uint32_t)f.procedure(opaque(3),0x40a,phase,(intptr_t)packed);
    memcpy(out,&f.position,4);memcpy(out+4,&result,4);memcpy(out+8,f.caption,strlen(f.caption));return 0;
}
int tp_progress_reference_close(void) {clean();return 0;}
int main(int argc,char **argv) {
    assert(argc==2);f.mode=argv[1];
    if(mode("indicators")) {indicators();goto done;}
    uint16_t rc=open_view(!mode("hidden"));
    if(mode("module-fail") || mode("common-fail") || mode("create-fail")) {assert(!rc && !f.pin && !tw_progress_win32_target());goto done;}
    if(mode("module-dirty") || mode("module-empty") || mode("create-dirty") || mode("create-mismatch") || mode("create-no-init") || mode("start-free-fail")) {
        assert(rc==TWC_ASYNC_UNCERTAIN && !tw_progress_win32_target());unsigned gets=f.gets,frees=f.frees;assert(open_view(1)==TWC_ASYNC_UNCERTAIN && tw_progress_win32_close(NULL)==TWC_ASYNC_UNCERTAIN && f.gets==gets && f.frees==frees);goto done;
    }
    assert(!rc && f.pin && f.alive && f.creates==1 && f.shows==1 && f.last_show==!mode("hidden") && !strcmp(f.caption,"Busy...") && tw_progress_win32_target()==opaque(3));
    if(mode("reuse")) {assert(!open_view(0) && f.creates==1 && f.gets==1 && !f.last_show);}
    if(mode("cancel-click") || mode("cancel-repeat") || mode("cancel-hidden") || mode("cancel-fail")) {
        assert(f.procedure(opaque(3),0x111,2,(intptr_t)opaque(4))==1);
        if(mode("cancel-hidden"))assert(!f.cancels && !tw_progress_win32_cancelled(NULL));else {assert(f.cancels==1 && tw_progress_win32_cancelled(NULL) && !strcmp(f.caption,"Canceling..."));}
        if(mode("cancel-repeat")) {assert(f.procedure(opaque(3),0x111,2,(intptr_t)opaque(4))==1 && f.cancels==1);}
        if(mode("cancel-fail")) {assert(tw_progress_win32_close(NULL)==TWC_ASYNC_UNCERTAIN && f.pin && !f.destroys);goto done;}
    }
    if(mode("cancel-key")) {assert(f.procedure(opaque(3),0x111,2,0)==1 && f.cancels==1 && !f.last_show && tw_progress_win32_cancelled(NULL));}
    if(mode("event-consume") || mode("event-parent-timer")) {
        struct tw_source s;source_open(&s,0);s.condition=29;struct tw_win32_message m={0};m.window=mode("event-parent-timer")?opaque(2):opaque(3);m.message=mode("event-parent-timer")?0x113:0x100;struct tw_event e={&m,0xa55a};f.dialog_consumes=1;
        assert(call(&s,2,TWC_PROCESSEVENT,&e)==4 && !e.message && s.condition==29 && f.dialog_checks==!mode("event-parent-timer"));assert(!call(&s,3,TWC_CLOSEDS,NULL));
    }
    if(mode("pump-translate") || mode("pump-dialog") || mode("pump-budget")) {
        f.queue=mode("pump-budget")?65:3;f.dialog_consumes=mode("pump-dialog");assert(!tw_progress_win32_cancelled(NULL));unsigned processed=mode("pump-budget")?64:3;
        assert(f.dialog_checks==processed && f.translated==(f.dialog_consumes?0:processed) && f.dispatched==f.translated && f.queue==(unsigned)mode("pump-budget"));
    }
    if(mode("packed-progress")) {
        const uint32_t pairs[][2]={{0,0},{1,0},{100,0},{65535,0},{1,3},{2,3},{7,7},{65535,1},{65535,65535},{0,65535}};
        for(unsigned i=0;i<sizeof(pairs)/sizeof(pairs[0]);i++) {uint32_t current=pairs[i][0],total=pairs[i][1];assert(!f.procedure(opaque(3),0x40a,0x6ad,(intptr_t)((total<<16)|current)));assert(f.position==(total?current*100/total:current) && !strcmp(f.caption,"Processing..."));}
    }
    if(mode("large-progress")) {
        tw_progress_win32_update(opaque(3),0x6aa,UINT32_MAX/2,UINT32_MAX);assert(f.posts==1 && f.position==49);
        uint32_t random=0x1136b200;
        for(unsigned i=0;i<1024;i++) {
            random=random*1664525u+1013904223u;uint32_t total=random|0x80000000u;
            random=random*1664525u+1013904223u;uint32_t done=random%total;
            if(i==0) {done=0;}
            if(i==1) {done=total;}
            tw_progress_win32_update(opaque(3),0x6aa,done,total);assert(f.position==(uint32_t)((uint64_t)done*100/total));
        }
        unsigned posts=f.posts;tw_progress_win32_update(opaque(3),0x6aa,8,7);assert(f.posts==posts);
    }
    if(mode("worker-post")) {pthread_t t;assert(!pthread_create(&t,NULL,worker,tw_progress_win32_target()) && !pthread_join(t,NULL));assert(f.posts==1 && f.phase==0x6aa && f.position==((7u<<16)|3));}
    if(mode("memory-reentry")) {
        struct tw_source s;source_open(&s,1);s.xfer_mech=2;struct tw_ui ui={0,1,opaque(2)};assert(!call(&s,9,TWC_ENABLEDS,&ui));f.queue=1;
        unsigned char pixels_out[16384];struct tw_image_memory memory={0};memory.memory=(struct tw_memory){9,sizeof(pixels_out),pixels_out};
        assert(tw_source_entry(&s,&app,2,TWC_IMAGE_MEMORY,TWC_GET,&memory)==TWC_XFERDONE && f.reentries==1 && s.held && s.done && !s.callback_busy && !s.condition && memory.rows==2);
        assert(!call(&s,3,TWC_CLOSEDS,NULL) && !f.pin);goto done;
    }
    if(mode("cleanup-order") || mode("cleanup-fail") || mode("cleanup-reentry")) {
        struct tw_source s;source_open(&s,1);struct tw_ui ui={0,1,opaque(2)};assert(!call(&s,9,TWC_ENABLEDS,&ui) && s.held && s.state==6);f.sequence=0;
        if(mode("cleanup-fail")) {assert(call(&s,9,TWC_DISABLEDS,&ui)==1 && s.uncertain && s.owner==42 && s.state==6 && !s.held && f.sequence==12 && f.pin);assert(call(&s,3,TWC_CLOSEDS,NULL)==1 && f.destroys==1);goto done;}
        assert(!call(&s,3,TWC_CLOSEDS,NULL) && !s.owner && s.state==3 && f.sequence==123 && !f.pin && !s.callback_busy && !s.condition);if(mode("cleanup-reentry"))assert(f.reentries==1);goto done;
    }
    if(mode("external-destroy")) {assert(!f.procedure(opaque(3),0x82,0,0));f.alive=0;assert(!tw_progress_win32_target() && f.pin);clean();goto done;}
    if(mode("destroy-fail") || mode("destroy-no-nc") || mode("module-free-fail") || mode("wrong-thread")) {
        assert(tw_progress_win32_close(NULL)==TWC_ASYNC_UNCERTAIN && f.pin);unsigned frees=f.frees,destroys=f.destroys;assert(tw_progress_win32_close(NULL)==TWC_ASYNC_UNCERTAIN && f.frees==frees && f.destroys==destroys);goto done;
    }
    clean();
done:
    printf("%s native progress passed; synthetic Windows UI only\n",argv[1]);return 0;
}
