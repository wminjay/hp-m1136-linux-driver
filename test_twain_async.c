/* SPDX-License-Identifier: GPL-2.0-or-later. Real pthread scheduling with
 * synthetic Win32 handles and an isolated snapshot-only capture provider. */
#define _POSIX_C_SOURCE 200809L
#include "twain_async_win32.h"
#include "scanner_capture_win32.h"
#include "scanner_win32_api.h"
#include "scan_edit_order.h"
#include <assert.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
struct handle {unsigned kind,signal,done,joined;pthread_mutex_t mutex;pthread_cond_t changed;pthread_t thread;uint32_t (*entry)(void *);void *context;};
static struct {
    struct tw_source source;struct handle event,thread;pthread_t main;
    pthread_mutex_t mutex;pthread_cond_t changed;const char *mode;
    unsigned entered,finish,posted,post_return,post_calls,release_calls,ready,close,sets,waits,closes,created;
    unsigned module_gets,module_frees,module_owned;uintptr_t module_address;
    uintptr_t session;intptr_t generation;unsigned char pixels[8];
    unsigned ui_completed,ui_closed;unsigned char preview[8];
} f;
static struct tw_identity app={.id=42},identity={.id=77};
static int is(const char *s) {return !strcmp(f.mode,s);}
static void *module_handle(void) {
#if UINTPTR_MAX > UINT32_MAX
    return (void *)UINT64_C(0x12340000cafe);
#else
    return (void *)(uintptr_t)0x5000cafe;
#endif
}
int GetModuleHandleExW(uint32_t flags,const uint16_t *address,void **out) {
    assert(flags==4 && address && out && !f.module_owned && pthread_equal(pthread_self(),f.main));f.module_gets++;f.module_address=(uintptr_t)address;
    if(is("module-get-fail"))return 0;
    if(is("module-get-empty"))return 1;
    f.module_owned=1;*out=module_handle();return !is("module-get-dirty");
}
int FreeLibrary(void *module) {
    assert(module==module_handle() && f.module_owned && !f.source.held && (!f.created || f.thread.joined) && pthread_equal(pthread_self(),f.main));f.module_frees++;
    if(is("module-free-fail") || is("module-start-free-fail"))return 0;
    f.module_owned=0;return 1;
}
int capture_win32_idle(void) {return !(is("capture-quarantine") || is("capture-start-quarantine"));}
int tw_palette_win32_uncertain(void) {return is("palette-quarantine") || is("palette-start-quarantine");}
static uint16_t call(uint32_t dg,uint16_t dat,uint16_t msg,void *data) {return tw_source_entry(&f.source,&app,dg,dat,msg,data);}
static void *trampoline(void *context) {
    struct handle *h=context;assert(!h->entry(h->context));assert(!pthread_mutex_lock(&h->mutex));h->done=1;assert(!pthread_cond_broadcast(&h->changed));assert(!pthread_mutex_unlock(&h->mutex));return NULL;
}
void *CreateEventW(void *security,int manual,int initial,const uint16_t *name) {
    assert(!security && manual && !initial && !name && f.module_owned && pthread_equal(pthread_self(),f.main));if(is("event-fail") || is("module-start-free-fail") || is("capture-start-quarantine") || is("palette-start-quarantine"))return NULL;
    struct handle *h=&f.event;h->kind=1;h->signal=0;assert(!pthread_mutex_init(&h->mutex,NULL) && !pthread_cond_init(&h->changed,NULL));return h;
}
void *CreateThread(void *security,size_t stack,uint32_t (*entry)(void *),void *context,uint32_t flags,uint32_t *id) {
    assert(!security && stack==0x100000 && entry && (uintptr_t)entry==f.module_address && f.module_owned && !flags && id && pthread_equal(pthread_self(),f.main));if(is("thread-fail") || is("start-close-fail"))return NULL;
    struct handle *h=&f.thread;h->kind=2;h->done=h->joined=0;h->entry=entry;h->context=context;assert(!pthread_mutex_init(&h->mutex,NULL) && !pthread_cond_init(&h->changed,NULL));pthread_attr_t attr;assert(!pthread_attr_init(&attr) && !pthread_attr_setstacksize(&attr,stack));assert(!pthread_create(&h->thread,&attr,trampoline,h) && !pthread_attr_destroy(&attr));f.created=1;*id=77;return h;
}
int SetEvent(void *handle) {
    struct handle *h=handle;assert(h==&f.event && h->kind==1 && pthread_equal(pthread_self(),f.main));f.sets++;if(is("signal-fail"))return 0;
    assert(!pthread_mutex_lock(&h->mutex));h->signal=1;assert(!pthread_cond_broadcast(&h->changed) && !pthread_mutex_unlock(&h->mutex));assert(!pthread_mutex_lock(&f.mutex));assert(!pthread_cond_broadcast(&f.changed) && !pthread_mutex_unlock(&f.mutex));return 1;
}
uint32_t WaitForSingleObject(void *handle,uint32_t timeout) {
    struct handle *h=handle;assert(h==&f.event || h==&f.thread);assert(!pthread_mutex_lock(&h->mutex));
    if(h->kind==1) {assert(!timeout);unsigned signal=h->signal;assert(!pthread_mutex_unlock(&h->mutex));return signal?0:258;}
    assert(h->kind==2 && pthread_equal(pthread_self(),f.main) && (!timeout || timeout==5000));f.waits++;
    if(is("wait-fail")) {assert(!pthread_mutex_unlock(&h->mutex));return UINT32_MAX;}
    if(!h->done && (!timeout || is("timeout"))) {assert(!pthread_mutex_unlock(&h->mutex));return 258;}
    struct timespec until;assert(!clock_gettime(CLOCK_REALTIME,&until));until.tv_sec+=5;
    while(!h->done) {assert(!pthread_cond_timedwait(&h->changed,&h->mutex,&until));}
    assert(!pthread_mutex_unlock(&h->mutex));return 0;
}
int CloseHandle(void *handle) {
    struct handle *h=handle;assert(pthread_equal(pthread_self(),f.main));f.closes++;
    assert(f.module_owned);
    if(h==&f.thread) {assert(h->done && !h->joined);if(is("thread-close-fail"))return 0;assert(!pthread_join(h->thread,NULL));h->joined=1;assert(!pthread_mutex_destroy(&h->mutex) && !pthread_cond_destroy(&h->changed));return 1;}
    assert(h==&f.event && h->kind==1);if(is("event-close-fail") || is("start-close-fail"))return 0;assert(!pthread_mutex_destroy(&h->mutex) && !pthread_cond_destroy(&h->changed));return 1;
}
int PostMessageW(void *window,uint32_t message,uintptr_t w,intptr_t l) {
    assert(window==(void *)(uintptr_t)50 && message==0x108a && !pthread_equal(pthread_self(),f.main));assert(!pthread_mutex_lock(&f.mutex));f.post_calls++;f.session=w;f.generation=l;f.posted=1;assert(!pthread_cond_broadcast(&f.changed));
    while((is("wake-before-exit") || is("ui-wake-before-exit")) && !f.post_return) {assert(!pthread_cond_wait(&f.changed,&f.mutex));}
    assert(!pthread_mutex_unlock(&f.mutex));return !is("post-fail");
}
uint16_t capture_win32_acquire(void *context,struct tw_page *page) {
    struct tw_source *s=context;assert(f.module_owned && s!=&f.source && page==&s->page && s->acquiring && s->state==4 && s->profile.x_dpi==(s->settings_job==TWC_SETTINGS_ACCEPT?300:150) && !s->held && !pthread_equal(pthread_self(),f.main));
    if(s->settings_job)assert(s->orientation==(s->settings_job==TWC_SETTINGS_ACCEPT?6:0));
    if(s->settings_job==TWC_SETTINGS_PREVIEW)assert(s->profile.pixel_type==1 && !s->brightness && !s->contrast && !s->edits.count);
    if(s->settings_job==TWC_SETTINGS_ACCEPT)assert(te_get(&s->edits,0,0)==1 && te_get(&s->edits,7,0)==37 && te_get(&s->edits,10,0)==683 && te_get(&s->edits,3,0)==-683);
    assert(!pthread_mutex_lock(&f.mutex));f.entered=1;assert(!pthread_cond_broadcast(&f.changed));
    for(;;) {
        int cancel=s->acquire_control.cancelled(s->acquire_control.context);
        if(f.finish || (cancel && !is("timeout")))break;
        assert(!pthread_cond_wait(&f.changed,&f.mutex));
    }
    assert(!pthread_mutex_unlock(&f.mutex));
    if(s->acquire_control.cancelled(s->acquire_control.context))return TWC_ACQUIRE_CANCEL;
    if(is("error") || is("capture-quarantine"))return TWC_CC_NODS;
    if(is("dirty")) {page->lease=&f;return TWC_CC_OPERATIONERROR;}
    *page=(struct tw_page){f.pixels,&f,8,3,2,4,s->profile.x_dpi,s->profile.y_dpi,s->profile.pixel_type};
    if(s->profile.pixel_type==3) {struct tw_palette palette={3,{{1,2,3,0},{4,5,6,0},{7,8,9,0}}};assert(!tw_source_palette8_conversion(s,&palette) && !tw_source_attach_palette(s,page,&palette));}
    return 0;
}
int capture_win32_release(void *context,const struct tw_page *page) {
    (void)context;assert(f.module_owned && page->data==f.pixels && page->lease==&f);assert(!pthread_mutex_lock(&f.mutex));f.release_calls++;assert(!pthread_mutex_unlock(&f.mutex));return is("release-fail")?-1:0;
}
static uint16_t notify(void *context,const struct tw_identity *source,const struct tw_identity *application,uint16_t message) {
    assert(context==&f && source->id==77 && application->id==42 && pthread_equal(pthread_self(),f.main) && !f.source.acquiring);
    if(message==0x101) {f.ready++;assert(f.source.state==6);if(is("reentry")) {struct tw_image_info info;assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info) && info.width==3 && info.height==2);}}
    else {assert(message==0x102);f.close++;}
    return 0;
}
static void finish_capture(void) {assert(!pthread_mutex_lock(&f.mutex));f.finish=1;assert(!pthread_cond_broadcast(&f.changed) && !pthread_mutex_unlock(&f.mutex));}
static void wait_flag(unsigned *flag) {assert(!pthread_mutex_lock(&f.mutex));while(!*flag) {assert(!pthread_cond_wait(&f.changed,&f.mutex));}assert(!pthread_mutex_unlock(&f.mutex));}
static void *release_post(void *unused) {(void)unused;struct timespec delay={0,30000000};nanosleep(&delay,NULL);assert(!pthread_mutex_lock(&f.mutex));f.post_return=1;assert(!pthread_cond_broadcast(&f.changed) && !pthread_mutex_unlock(&f.mutex));return NULL;}
static void cleanup_test(void) {
    if(f.created && !f.thread.joined) {finish_capture();assert(!pthread_join(f.thread.thread,NULL));f.thread.joined=1;}
}
static uint16_t ui_open(void *context,struct tw_source *s,void *parent) {assert(context==&f && s==&f.source && parent==(void *)(uintptr_t)50 && s->callback_busy && pthread_equal(pthread_self(),f.main));return 0;}
static uint16_t ui_command(void *context,struct tw_source *s,uint16_t command) {assert(context==&f && s==&f.source);return command==TWC_SETTINGS_CANCEL?tw_source_settings_cancel(s):tw_source_settings_scan(s,command,(void *)(uintptr_t)50);}
static uint16_t ui_complete(void *context,struct tw_source *s,uint16_t job,uint16_t cc) {
    assert(context==&f && s==&f.source && s->callback_busy && !s->acquiring && f.thread.joined && f.module_owned && pthread_equal(pthread_self(),f.main));f.ui_completed++;
    if(!cc && job==TWC_SETTINGS_PREVIEW) {assert(s->page.x_dpi==150 && s->profile.x_dpi==300);memcpy(f.preview,s->page.data,8);}
    return is("ui-view-uncertain")?TWC_ASYNC_UNCERTAIN:0;
}
static uint16_t ui_close(void *context) {assert(context==&f && f.source.callback_busy && !f.source.held && !f.module_owned && pthread_equal(pthread_self(),f.main));f.ui_closed++;return 0;}
static void ui_event(uint32_t message,uintptr_t session,intptr_t generation) {struct {void *window;uint32_t message;uintptr_t w;intptr_t l;} m={(void *)(uintptr_t)50,message,session,generation};struct tw_event event={&m,0xa55a};assert(call(1,TWC_EVENT,TWC_PROCESSEVENT,&event)==TWC_NOTDSEVENT && event.message==0xa55a);}
static void ui_test(void) {
    f.source.profile.x_dpi=f.source.profile.y_dpi=300;f.source.scan_roi=(struct tw_rect_mils){10,20,80,90};assert(!tw_source_set_scan_orientation(&f.source,6));assert(!tw_source_set_scan_edit(&f.source,0,1) && !tw_source_set_scan_edit(&f.source,7,37) && !tw_source_set_scan_edit(&f.source,10,683) && !tw_source_set_scan_edit(&f.source,3,-683));struct tw_ui ui={1,1,(void *)(uintptr_t)50};assert(!call(1,TWC_UI,TWC_ENABLEDS,&ui) && !ui.modal_ui && f.source.state==5 && !f.source.acquiring && f.source.orientation==6);
    unsigned jobs=is("ui-preview-final")?2:1;
    for(unsigned j=0;j<jobs;j++) {
        unsigned final=is("ui-final") || (is("ui-preview-final") && j==1);
        if(j) {assert(!pthread_mutex_lock(&f.mutex));f.entered=f.finish=f.posted=f.post_return=0;assert(!pthread_mutex_unlock(&f.mutex));}
        ui_event(final?0x108c:0x108b,f.source.session_generation,(intptr_t)f.source.settings_generation);wait_flag(&f.entered);assert(f.source.state==5 && f.source.async_pending && f.module_owned && !f.ready);
        if(is("ui-close-active")) {assert(!call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL) && f.source.state==3 && !f.module_owned && f.closes==2 && f.ui_closed==1);return;}
        if(is("ui-cancel")) {ui_event(0x108d,f.source.session_generation,(intptr_t)f.source.settings_generation);assert(f.close==1 && !f.ready && !f.source.held && !f.module_owned && !f.source.async_pending);break;}
        finish_capture();wait_flag(&f.posted);pthread_t releaser;if(is("ui-wake-before-exit"))assert(!pthread_create(&releaser,NULL,release_post,NULL));
        ui_event(0x108a,f.session,f.generation);if(is("ui-wake-before-exit"))assert(!pthread_join(releaser,NULL));
        if(is("ui-view-uncertain")) {assert(f.source.uncertain && f.source.held && f.module_owned && !f.module_frees && !f.ready && call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==TWC_FAILURE);return;}
        if(final) {
            assert(f.source.state==6 && f.ready==1 && f.source.held && f.module_owned);unsigned char out[16384];struct tw_image_memory transfer={0};transfer.memory=(struct tw_memory){9,sizeof(out),out};assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&transfer)==TWC_XFERDONE && transfer.rows==2);
            struct tw_pending p;assert(!call(1,TWC_PENDING,TWC_ENDXFER,&p) && !p.count && !f.source.held && !f.module_owned);
        } else assert(f.source.state==5 && !f.ready && !f.source.held && !f.module_owned && !memcmp(f.preview,f.pixels,8) && f.release_calls==j+1);
    }
    assert(!call(1,TWC_UI,TWC_DISABLEDS,&ui) && !call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL) && !f.module_owned && f.module_gets==f.module_frees && f.ui_completed==jobs);cleanup_test();
}
int main(int argc,char **argv) {
    assert(argc==2);f.mode=argv[1];f.main=pthread_self();assert(!pthread_mutex_init(&f.mutex,NULL) && !pthread_cond_init(&f.changed,NULL));
    const struct tw_backend backend={&f.source,capture_win32_acquire,capture_win32_release,NULL,NULL,NULL,NULL,NULL};tw_source_initialize(&f.source,&backend,(struct tw_profile){is("palette")?3:1,150,150});
    const struct tw_event_backend events={&f,notify,NULL,NULL};assert(tw_source_enable_events(&f.source,&events) && tw_source_enable_scan_settings(&f.source));
    assert(tw_source_enable_async(&f.source,tw_async_win32_backend()) && !tw_source_enable_async(&f.source,tw_async_win32_backend()));
    if(!strncmp(f.mode,"ui-",3)) {const struct tw_window_backend window={&f,ui_close};const struct tw_settings_backend settings={&f,ui_open,ui_command,ui_complete};assert(tw_source_enable_windows(&f.source,&window) && tw_source_enable_settings(&f.source,&settings));}
    assert(!call(1,TWC_IDENTITY,TWC_OPENDS,&identity));
    const unsigned char gray[8]={'a','b','c',0xe7,'d','e','f',0xe7},indexed[8]={0,1,2,0xe7,2,1,0,0xe7};memcpy(f.pixels,is("palette")?indexed:gray,8);
    if(!strncmp(f.mode,"ui-",3)) {ui_test();printf("%s async capture passed; real pthread, synthetic provider\n",argv[1]);return 0;}
    struct tw_ui ui={0,1,(void *)(uintptr_t)50};uint16_t enabled=call(1,TWC_UI,TWC_ENABLEDS,&ui);
    if(is("event-fail") || is("thread-fail") || is("start-close-fail") || is("module-get-fail") || is("module-get-dirty") || is("module-get-empty") || is("module-start-free-fail") || is("capture-start-quarantine") || is("palette-start-quarantine")) {
        assert(enabled==1 && !ui.modal_ui && !f.entered && !f.ready && !f.created);
        if(is("start-close-fail") || is("module-get-dirty") || is("module-get-empty") || is("module-start-free-fail") || is("capture-start-quarantine") || is("palette-start-quarantine")) {unsigned frees=f.module_frees;assert(f.source.uncertain && call(1,3,TWC_CLOSEDS,NULL)==1 && f.module_frees==frees && f.module_owned==!is("module-get-empty"));}
        else {assert(f.source.condition==23 && !f.source.acquiring && !f.source.async_pending && f.source.state==4 && !call(1,3,TWC_CLOSEDS,NULL));}
        assert(f.module_gets==1);
        if(!f.source.uncertain)assert(!f.module_owned && f.module_frees==!is("module-get-fail"));
        printf("%s async capture passed; real pthread, synthetic provider\n",argv[1]);return 0;
    }
    assert(!enabled && !ui.modal_ui && f.source.state==6 && f.source.acquiring && !f.source.held && !f.ready && f.module_owned && f.module_gets==1 && !f.module_frees);wait_flag(&f.entered);
    if(is("foreign")) {struct tw_identity other={.id=99};f.source.condition=29;assert(tw_source_entry(&f.source,&other,1,3,TWC_CLOSEDS,NULL)==1 && f.source.condition==29 && !f.sets && f.source.async_pending);}
    assert(tw_source_set_scan_contrast(&f.source,3)==11);
    if(is("stale")) {struct {void *window;uint32_t message;uintptr_t w;intptr_t l;} m={(void *)(uintptr_t)50,0x108a,f.source.session_generation-1,(intptr_t)f.source.async_generation};struct tw_event e={&m,0xa55a};assert(call(1,2,TWC_PROCESSEVENT,&e)==5 && e.message==0xa55a && !f.ready && f.source.async_pending);}
    if(is("early-close") || is("disable") || is("reset") || is("end-active") || is("timeout") || is("signal-fail") || is("wait-fail")) {
        struct tw_pending pending={0};uint16_t result=is("disable")?call(1,9,TWC_DISABLEDS,&ui):is("reset")?call(1,5,TWC_RESET,&pending):is("end-active")?call(1,5,TWC_ENDXFER,&pending):call(1,3,TWC_CLOSEDS,NULL);
        if(is("signal-fail") || is("wait-fail")) {assert(result==1 && f.source.uncertain && f.source.async_pending);unsigned closes=f.closes,waits=f.waits;assert(call(1,3,TWC_CLOSEDS,NULL)==1 && f.closes==closes && f.waits==waits);cleanup_test();}
        else if(is("timeout")) {assert(result==1 && !f.source.uncertain && f.source.async_pending && f.sets==1);finish_capture();wait_flag(&f.posted);assert(!pthread_mutex_lock(&f.thread.mutex));while(!f.thread.done) {assert(!pthread_cond_wait(&f.thread.changed,&f.thread.mutex));}assert(!pthread_mutex_unlock(&f.thread.mutex));assert(!call(1,3,TWC_CLOSEDS,NULL) && f.sets==1 && f.closes==2 && !f.source.acquiring);}
        else {assert(!result && !f.source.async_pending && !f.source.acquiring && !f.release_calls && f.sets==1 && f.closes==2);if(!is("early-close"))assert(!call(1,3,TWC_CLOSEDS,NULL));}
        assert(f.module_owned==f.source.uncertain && f.module_frees==!f.source.uncertain);printf("%s async capture passed; real pthread, synthetic provider\n",argv[1]);return 0;
    }
    struct tw_image_info early;assert(call(2,TWC_IMAGE_INFO,TWC_GET,&early)==1 && f.source.condition==11 && !f.source.held);finish_capture();wait_flag(&f.posted);
    pthread_t releaser;if(is("wake-before-exit"))assert(!pthread_create(&releaser,NULL,release_post,NULL));
    struct {void *window;uint32_t message;uintptr_t w;intptr_t l;} message={(void *)(uintptr_t)50,0x108a,f.session,f.generation};struct tw_event event={&message,0xa55a};assert(call(99,65535,TWC_PROCESSEVENT,&event)==5 && event.message==0xa55a);
    if(is("wake-before-exit"))assert(!pthread_join(releaser,NULL));
    if(is("thread-close-fail") || is("event-close-fail") || is("dirty")) {assert(f.source.uncertain && !f.ready);unsigned closes=f.closes;assert(call(1,3,TWC_CLOSEDS,NULL)==1 && f.closes==closes);cleanup_test();}
    else {
        assert(!f.source.acquiring && !f.source.async_pending && f.ready==1 && f.closes==2 && f.module_owned && !f.module_frees);assert(call(1,2,TWC_PROCESSEVENT,&event)==5 && f.ready==1);
        if(is("error") || is("post-fail") || is("capture-quarantine")) {assert(!f.source.held && f.source.async_error==(is("post-fail")?5:3));assert(call(2,TWC_IMAGE_NATIVE,TWC_GET,NULL)==3 && !f.source.condition && f.close==1);uint16_t closed=call(1,3,TWC_CLOSEDS,NULL);assert(closed==(is("capture-quarantine")?1:0));}
        else {
            struct tw_image_info info;assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info) && info.width==3 && info.height==2);if(is("palette"))assert(f.source.palette.count==3 && f.source.palette8[0].colors[1].red==6);
            unsigned char out[16384];memset(out,0xa5,sizeof(out));struct tw_image_memory transfer={0};transfer.memory=(struct tw_memory){9,sizeof(out),out};assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&transfer)==6 && transfer.bytes_written==8);for(unsigned y=0;y<2;y++) {assert(!memcmp(out+4*y,f.pixels+4*y,3) && out[4*y+3]==0xa5);}
            struct tw_pending pending={0};uint16_t result=call(1,5,TWC_ENDXFER,&pending);
            if(is("release-fail") || is("module-free-fail") || is("palette-quarantine")) {unsigned frees=f.module_frees;assert(result==1 && f.source.uncertain && f.release_calls==1 && call(1,3,TWC_CLOSEDS,NULL)==1 && f.release_calls==1 && f.module_frees==frees);}
            else {assert(!result && f.source.state==6 && !pending.count && f.close==1 && f.release_calls==1 && !tw_source_set_scan_contrast(&f.source,3));assert(!call(1,9,TWC_DISABLEDS,&ui) && !call(1,3,TWC_CLOSEDS,NULL));}
        }
    }
    cleanup_test();assert(f.module_owned==f.source.uncertain && f.module_frees==(is("module-free-fail")?1u:!f.source.uncertain));
    if(is("repeat")) {
        assert(!pthread_mutex_lock(&f.mutex));f.entered=f.finish=f.posted=f.post_return=0;assert(!pthread_mutex_unlock(&f.mutex));
        assert(!call(1,3,TWC_OPENDS,&identity) && !call(1,9,TWC_ENABLEDS,&ui));wait_flag(&f.entered);assert(f.module_owned && f.module_gets==2 && f.module_frees==1);
        finish_capture();wait_flag(&f.posted);message.w=f.session;message.l=f.generation;assert(call(1,2,TWC_PROCESSEVENT,&event)==5 && f.ready==2 && f.module_owned);
        assert(!call(1,3,TWC_CLOSEDS,NULL) && f.release_calls==2 && !f.module_owned && f.module_gets==2 && f.module_frees==2 && f.closes==4);
    }
    printf("%s async capture passed; real pthread, synthetic provider\n",argv[1]);return 0;
}
