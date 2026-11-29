/* SPDX-License-Identifier: GPL-2.0-or-later
 * Partial TWAIN memory-transfer front end; no USB/SDK provider is included.
 * The default provider reports NODS on enable and never invents an image.
 */
#if !defined(_WIN32) || (!defined(_M_IX86) && !defined(_M_X64))
#error "Windows x86/x64 ABI required"
#endif
#include "twain_core.h"
#include "twain_scan_settings.h"
#include "twain_palette_win32.h"
#include "twain_events_win32.h"
__declspec(dllimport) void * __stdcall GlobalAlloc(uint32_t,size_t);
__declspec(dllimport) void * __stdcall GlobalLock(void *);
__declspec(dllimport) size_t __stdcall GlobalSize(void *);
__declspec(dllimport) int __stdcall GlobalUnlock(void *);
__declspec(dllimport) void * __stdcall GlobalFree(void *);
__declspec(dllimport) int __stdcall PostMessageW(void *,uint32_t,uintptr_t,intptr_t);
__declspec(dllimport) void * __stdcall GetModuleHandleW(const uint16_t *);
__declspec(dllimport) uint32_t __stdcall GetModuleFileNameW(void *,uint16_t *,uint32_t);
enum { READY_MESSAGE=0x108a };
static struct tw_source source;
static int initialized;
static void *allocate(void *c,uint32_t size) {(void)c;return GlobalAlloc(0x42,size);}
static void *lock(void *c,void *handle) {(void)c;return GlobalLock(handle);}
static size_t handle_size(void *handle) {return GlobalSize(handle);}
static void unlock(void *c,void *handle) {(void)c;(void)GlobalUnlock(handle);}
static void release_memory(void *c,void *handle) {(void)c;(void)GlobalFree(handle);}
uint16_t __stdcall DS_Entry(const struct tw_identity *origin,uint32_t dg,uint16_t dat,uint16_t msg,void *data) {
    if(!initialized) {
        const struct tw_backend backend={NULL,NULL,NULL,NULL,allocate,lock,unlock,release_memory};
        const struct tw_profile profile={2,150,150};
        tw_source_initialize(&source,&backend,profile);
        source.memory_handle_size=handle_size;
        if(!tw_source_enable_palette8_system(&source,tw_palette_win32_backend())) {source.condition=TWC_CC_OPERATIONERROR;return TWC_FAILURE;}
        if(!tw_source_enable_events(&source,tw_events_win32_backend())) {source.condition=TWC_CC_OPERATIONERROR;return TWC_FAILURE;}
        if(!tw_source_enable_scan_settings(&source)) {source.condition=TWC_CC_OPERATIONERROR;return TWC_FAILURE;}
        initialized=1;
    }
    if(dg==TWC_CONTROL && dat==TWC_CAPABILITY && data && !source.uncertain &&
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
        if(!ui->parent || !PostMessageW(ui->parent,READY_MESSAGE,0,0)) {
            uint16_t cleaned=tw_source_entry(&source,origin,TWC_CONTROL,TWC_UI,TWC_DISABLEDS,data);
            source.condition=TWC_CC_OPERATIONERROR;(void)cleaned;return TWC_FAILURE;
        }
    }
    return result;
}
