/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_async_win32.h"
#include "scanner_capture_win32.h"
#include "scanner_win32_api.h"
#include "twain_palette_win32.h"
SW_IMPORT int SW_CALL PostMessageW(void *,uint32_t,uintptr_t,intptr_t);
static struct {
    struct tw_source snapshot;
    void *thread,*cancel_event,*parent,*module;
    uint16_t condition;
    unsigned active,uncertain,cancel_sent,cancel_wait_failed;
} worker;
static void zero(void *out,size_t n) {unsigned char *p=out;for(size_t i=0;i<n;i++)p[i]=0;}
static void copy(void *out,const void *in,size_t n) {unsigned char *d=out;const unsigned char *s=in;for(size_t i=0;i<n;i++)d[i]=s[i];}
static uint16_t release_module(void) {
    if(worker.module) {
        if(!FreeLibrary(worker.module)) {worker.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
        worker.module=NULL;
    }
    return 0;
}
static uint16_t rollback_module(void) {
    if(!capture_win32_idle() || tw_palette_win32_uncertain()) {worker.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    zero(&worker.snapshot,sizeof(worker.snapshot));return release_module()?TWC_ASYNC_UNCERTAIN:23;
}
static int cancelled(void *context) {
    (void)context;uint32_t rc=WaitForSingleObject(worker.cancel_event,0);
    if(!rc)return 1;
    if(rc==258)return 0;
    worker.cancel_wait_failed=1;return 1;
}
static uint32_t SW_CALL execute(void *context) {
    (void)context;worker.condition=capture_win32_acquire(&worker.snapshot,&worker.snapshot.page);
    if(worker.cancel_wait_failed)worker.condition=TWC_CC_OPERATIONERROR;
    if(!PostMessageW(worker.parent,0x108a,worker.snapshot.session_generation,(intptr_t)worker.snapshot.async_generation)) {
        if(!worker.condition && worker.snapshot.page.data && worker.snapshot.page.lease) {
            if(!capture_win32_release(&worker.snapshot,&worker.snapshot.page)) {
                zero(&worker.snapshot.page,sizeof(worker.snapshot.page));zero(&worker.snapshot.palette,sizeof(worker.snapshot.palette));
            }
        }
        worker.condition=TWC_CC_OPERATIONERROR;
    }
    return 0;
}
static uint16_t start(void *context,const struct tw_source *source,void *parent) {
    (void)context;if(worker.active || worker.uncertain || worker.module)return TWC_ASYNC_UNCERTAIN;
    /* FROM_ADDRESS, with neither PIN nor UNCHANGED_REFCOUNT: acquire one
     * counted reference to the module containing the actual worker entry. */
    if(!GetModuleHandleExW(4,(const uint16_t *)(uintptr_t)execute,&worker.module)) {
        if(worker.module) {worker.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
        return 23;
    }
    if(!worker.module) {worker.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    copy(&worker.snapshot,source,sizeof(worker.snapshot));worker.snapshot.state=4;worker.snapshot.acquiring=1;
    worker.snapshot.async_pending=0;worker.snapshot.acquire_control.context=NULL;worker.snapshot.acquire_control.cancelled=cancelled;
    worker.condition=0;worker.cancel_wait_failed=0;worker.cancel_sent=0;worker.parent=parent;
    worker.cancel_event=CreateEventW(NULL,1,0,NULL);if(!worker.cancel_event)return rollback_module();
    worker.active=1;uint32_t id=0;worker.thread=CreateThread(NULL,0x100000,execute,NULL,0,&id);
    if(!worker.thread) {
        if(!CloseHandle(worker.cancel_event)) {worker.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
        worker.cancel_event=NULL;worker.active=0;return rollback_module();
    }
    return 0;
}
uint16_t tw_async_win32_request_cancel(void *context) {
    (void)context;if(worker.uncertain)return TWC_ASYNC_UNCERTAIN;
    if(worker.active && !worker.cancel_sent) {
        if(!SetEvent(worker.cancel_event)) {worker.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
        worker.cancel_sent=1;
    }
    return 0;
}
static uint16_t collect(void *context,int mode,const struct tw_source **snapshot) {
    (void)context;if(!snapshot || !worker.active || worker.uncertain)return TWC_ASYNC_UNCERTAIN;
    *snapshot=NULL;
    if(mode==1 && tw_async_win32_request_cancel(NULL))return TWC_ASYNC_UNCERTAIN;
    uint32_t result=WaitForSingleObject(worker.thread,mode?5000:0);
    if(result==258)return TWC_ASYNC_PENDING;
    if(result || !CloseHandle(worker.thread)) {worker.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    worker.thread=NULL;
    if(!CloseHandle(worker.cancel_event)) {worker.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    worker.cancel_event=NULL;worker.active=0;*snapshot=&worker.snapshot;
    return worker.condition;
}
static uint16_t finish(void *context) {
    (void)context;if(worker.active || worker.uncertain)return TWC_ASYNC_UNCERTAIN;
    if(!worker.module)return 0;
    if(!capture_win32_idle() || tw_palette_win32_uncertain()) {worker.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    zero(&worker.snapshot,sizeof(worker.snapshot));return release_module();
}
const struct tw_async_backend *tw_async_win32_backend(void) {
    static const struct tw_async_backend backend={NULL,start,collect,finish};return &backend;
}
