/* SPDX-License-Identifier: GPL-2.0-or-later
 * Physical acquisition variant. Its EnableDS may start the scanner.
 */
#include "scanner_capture_win32.h"
#include "scanner_win32_api.h"
#include "twain_file_win32.h"
#include "twain_scan_settings.h"
#include "twain_palette_win32.h"
#include "twain_events_win32.h"
#include "twain_async_win32.h"
#include "twain_stream_win32.h"
#include "twain_progress_win32.h"
#include "twain_settings_win32.h"
SW_IMPORT void *SW_CALL GlobalAlloc(uint32_t,size_t);
SW_IMPORT void *SW_CALL GlobalLock(void *);
SW_IMPORT size_t SW_CALL GlobalSize(void *);
SW_IMPORT int SW_CALL GlobalUnlock(void *);
SW_IMPORT void *SW_CALL GlobalFree(void *);
SW_IMPORT int SW_CALL PostMessageW(void *,uint32_t,uintptr_t,intptr_t);
SW_IMPORT int SW_CALL IsWindow(void *);
SW_IMPORT void *SW_CALL GetModuleHandleW(const uint16_t *);
SW_IMPORT uint32_t SW_CALL GetModuleFileNameW(void *,uint16_t *,uint32_t);
enum { READY_MESSAGE=0x108a };
static struct tw_source source;
static struct tw_page_slot pending_pages[7];
static int initialized;
static void *allocate(void *c,uint32_t n) {(void)c;return GlobalAlloc(0x42,n);}
static void *lock(void *c,void *h) {(void)c;return GlobalLock(h);}
static size_t handle_size(void *h) {return GlobalSize(h);}
static void unlock(void *c,void *h) {(void)c;(void)GlobalUnlock(h);}
static void free_memory(void *c,void *h) {(void)c;(void)GlobalFree(h);}
static uint16_t file_prepare(void *c,const char *name,uint16_t *path) {
    (void)c;const struct tw_file_backend *b=tw_file_win32_backend();return b->prepare(b->context,name,path);
}
static uint16_t file_temporary(void *c,uint16_t *path) {
    (void)c;const struct tw_file_backend *b=tw_file_win32_backend();return b->temporary(b->context,path);
}
static uint16_t file_write(void *c,const uint16_t *path,const struct tw_page *page) {
    return tw_file_win32_palette_write(tw_source_page_palette(c,page),path,page);
}
uint16_t twain_capture_set_contrast(int32_t value) {
    return initialized?tw_source_set_scan_contrast(&source,value):TWC_CC_SEQERROR;
}
uint16_t twain_capture_set_palette_selector(uint32_t value) {
    return initialized?tw_source_palette8_selector(&source,value):TWC_CC_SEQERROR;
}
uint16_t twain_capture_set_orientation(uint16_t value) {
    return initialized?tw_source_set_scan_orientation(&source,value):TWC_CC_SEQERROR;
}
uint16_t twain_capture_set_edit(uint32_t kind,int32_t value) {
    return initialized?tw_source_set_scan_edit(&source,kind,value):TWC_CC_SEQERROR;
}
uint16_t twain_capture_set_settings_mode(uint16_t shared,uint16_t paper) {
    return initialized?tw_source_set_settings_mode(&source,shared,paper):TWC_CC_SEQERROR;
}
uint16_t SW_CALL DS_Entry(const struct tw_identity *origin,uint32_t dg,uint16_t dat,uint16_t msg,void *data) {
    if(!initialized) {
        const struct tw_backend backend={&source,capture_win32_acquire,tw_bound_release,NULL,allocate,lock,unlock,free_memory};
        const struct tw_profile profile={2,150,150};tw_source_initialize(&source,&backend,profile);
        source.memory_handle_size=handle_size;
        if(!tw_source_enable_palette8_system(&source,tw_palette_win32_backend())) {source.condition=TWC_CC_OPERATIONERROR;return TWC_FAILURE;}
        struct tw_event_backend events=*tw_events_win32_backend();events.progress_event=tw_progress_win32_event;events.settings_event=tw_settings_win32_event;
        if(!tw_source_enable_events(&source,&events)) {source.condition=TWC_CC_OPERATIONERROR;return TWC_FAILURE;}
        if(!tw_source_enable_scan_settings(&source)) {source.condition=TWC_CC_OPERATIONERROR;return TWC_FAILURE;}
        if(!tw_source_enable_async(&source,tw_bound_async_backend()) || !tw_source_enable_page_queue(&source,pending_pages,7) ||
           !tw_source_enable_stream(&source,tw_bound_stream_backend())) {source.condition=TWC_CC_OPERATIONERROR;return TWC_FAILURE;}
        const struct tw_window_backend windows={NULL,tw_settings_win32_close};
        const struct tw_memory_control memory={NULL,tw_progress_win32_cancelled,tw_progress_win32_memory};
        if(!tw_source_enable_windows(&source,&windows) || !tw_source_enable_memory_control(&source,&memory)) {source.condition=TWC_CC_OPERATIONERROR;return TWC_FAILURE;}
        if(!tw_source_enable_settings(&source,tw_settings_win32_backend()) ||
           !tw_source_enable_preview(&source,tw_settings_win32_preview_backend())) {source.condition=TWC_CC_OPERATIONERROR;return TWC_FAILURE;}
        const struct tw_file_backend file_backend={&source,file_prepare,file_temporary,file_write};
        if(!tw_source_enable_file_transfer(&source,&file_backend)) {source.condition=TWC_CC_OPERATIONERROR;return TWC_FAILURE;}
        const char name[]="Independent M1136 capture";
        for(unsigned i=0;i<sizeof(name);i++)source.identity.product[i]=name[i];
        initialized=1;
    }
    if(dg==TWC_CONTROL && dat==TWC_UI && msg==TWC_ENABLEDS && data && source.state==4 && !source.callback_busy &&
       origin && origin->id==source.owner) {
        const struct tw_ui *ui=data;
        if(!ui->parent || !IsWindow(ui->parent)) {
            (void)tw_source_palette8_initialize(&source);source.condition=TWC_CC_BADVALUE;return TWC_FAILURE;
        }
        if(!ui->show_ui && !source.uncertain) {
            source.callback_busy=1;
            uint16_t cc=tw_progress_win32_open(ui->parent,source.indicators,NULL,tw_bound_request_cancel);
            source.callback_busy=0;
            if(cc) {
                source.uncertain=1;source.condition=TWC_CC_OPERATIONERROR;return TWC_FAILURE;
            }
            source.acquire_control.progress_context=tw_progress_win32_target();
            source.acquire_control.progress=tw_progress_win32_update;
        }
    }
    if(dg==TWC_CONTROL && dat==TWC_CAPABILITY && data && !source.uncertain && !source.callback_busy &&
       source.state>=4 && source.state<=7 && origin && origin->id==source.owner &&
       (msg==TWC_GET || msg==TWC_GETCURRENT || msg==TWC_GETDEFAULT || (msg==TWC_RESET && source.state==4))) {
        const struct tw_capability *cap=data;
        if(cap->cap==0x102 && cap->container!=4 && cap->container!=5) {
            uint16_t path[260];void *module=GetModuleHandleW(NULL);
            uint32_t length=GetModuleFileNameW(module,path,260);
            source.units_default_container=tw_scan_units_application_container(path,length);
        }
    }
    uint16_t result=tw_source_entry(&source,origin,dg,dat,msg,data);
    if(result==TWC_SUCCESS && dg==TWC_CONTROL && dat==TWC_UI && msg==TWC_ENABLEDS && source.ready_event) {
        struct tw_ui *ui=data;
        if(!PostMessageW(ui->parent,READY_MESSAGE,0,0)) {
            (void)tw_source_entry(&source,origin,TWC_CONTROL,TWC_UI,TWC_DISABLEDS,data);
            source.condition=TWC_CC_OPERATIONERROR;return TWC_FAILURE;
        }
    }
    return result;
}
