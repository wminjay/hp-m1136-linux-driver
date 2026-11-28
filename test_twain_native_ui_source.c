/* SPDX-License-Identifier: GPL-2.0-or-later.
 * Test-only DS: real core/settings/GDI/renderer; finite synthetic acquisition.
 * Does not test the physical frontend, production async worker, DSM loading,
 * scanner protocol or hardware. No registration or installation entry point.
 */
#include "test_twain_native_ui_lab.h"
#include "twain_settings_win32.h"
#include "twain_progress_win32.h"
#include "twain_stream_win32.h"
#include "twain_palette_win32.h"
#include "twain_file_win32.h"
#include "scanner_capture_win32.h"
SW_IMPORT void *SW_CALL GlobalAlloc(uint32_t,size_t);
SW_IMPORT void *SW_CALL GlobalLock(void *);
SW_IMPORT int SW_CALL GlobalUnlock(void *);
SW_IMPORT void *SW_CALL GlobalFree(void *);
SW_IMPORT int SW_CALL PostMessageW(void *,uint32_t,uintptr_t,intptr_t);
static struct tw_source source,snapshot;
static struct tw_page_slot slots[7];
static struct {unsigned char *pixels;struct tw_page page;} images[3];
static unsigned initialized,job,starts,releases,live,collects,finishes,forbidden;
static uint16_t result;
static lab_notify_fn callback;
void * __cdecl memset(void *p,int v,size_t n) {volatile unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=(unsigned char)v;return p;}
void * __cdecl memcpy(void *d,const void *s,size_t n) {volatile unsigned char *a=d;const volatile unsigned char *b=s;for(size_t i=0;i<n;i++)a[i]=b[i];return d;}
void * __cdecl memmove(void *d,const void *s,size_t n) {volatile unsigned char *a=d;const volatile unsigned char *b=s;if((uintptr_t)a<(uintptr_t)b){for(size_t i=0;i<n;i++)a[i]=b[i];}else{while(n){n--;a[n]=b[n];}}return d;}
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static void copy(void *d,const void *s,size_t n) {unsigned char *a=d;const unsigned char *b=s;for(size_t i=0;i<n;i++)a[i]=b[i];}
static void *allocate(void *c,uint32_t n) {(void)c;return GlobalAlloc(0x42,n);}
static void *lock(void *c,void *h) {(void)c;return GlobalLock(h);}
static void unlock(void *c,void *h) {(void)c;(void)GlobalUnlock(h);}
static void free_memory(void *c,void *h) {(void)c;(void)GlobalFree(h);}
static int release_page(void *c,const struct tw_page *p) {
    (void)c;
    for(unsigned i=0;i<3;i++)if(p->lease==&images[i] && p->data==images[i].pixels && images[i].pixels) {
        if(!HeapFree(GetProcessHeap(),0,images[i].pixels))return -1;
        images[i].pixels=NULL;zero(&images[i].page,sizeof(images[i].page));live--;releases++;return 0;
    }
    return -1;
}
static uint16_t acquire(void *context,struct tw_page *out) {
    struct tw_source *s=context;
    if(live || s->profile.x_dpi!=300 || s->profile.y_dpi!=300 || s->profile.pixel_type<1 || s->profile.pixel_type>2)return TWC_CC_BADVALUE;
    unsigned color=s->profile.pixel_type==2,components=color?3:1,stride=300*components;
    for(unsigned i=0;i<3;i++) {
        images[i].pixels=HeapAlloc(GetProcessHeap(),0,stride*300);
        if(!images[i].pixels) {
            for(unsigned j=0;j<i;j++)if(release_page(NULL,&images[j].page)) {out->lease=&images[j];return TWC_CC_OPERATIONERROR;}
            return TWC_CC_LOWMEMORY;
        }
        live++;images[i].page=(struct tw_page){images[i].pixels,&images[i],stride*300,300,300,stride,300,300,s->profile.pixel_type};
        for(unsigned y=0;y<300;y++)for(unsigned x=0;x<300;x++)for(unsigned k=0;k<components;k++)
            images[i].pixels[y*stride+x*components+k]=lab_component(i,x,y,k,color);
    }
    copy(out,&images[0].page,sizeof(*out));
    for(unsigned i=1;i<3;i++) {
        uint16_t cc=tw_source_enqueue_page(s,&images[i].page,NULL);
        if(cc)return cc; /* dirty failure remains quarantined by Source */
    }
    s->preview_region=(struct tw_rect_mils){0,0,1000,1000};s->preview_region_valid=1;return 0;
}
uint16_t tw_bound_preview_region(const struct tw_page *p,struct tw_rect_mils *out) {
    if(!p || !out)return TWC_CC_BADVALUE;
    for(unsigned i=0;i<3;i++)if(p->lease==&images[i] && images[i].pixels==p->data) {
        *out=(struct tw_rect_mils){0,0,1000,1000};return 0;
    }
    return TWC_CC_BADVALUE;
}
uint16_t tw_bound_request_cancel(void *c) {(void)c;result=TWC_ACQUIRE_CANCEL;return 0;}
static uint16_t start(void *c,const struct tw_source *s,void *parent) {
    (void)c;if(job || live)return TWC_ASYNC_UNCERTAIN;
    copy(&snapshot,s,sizeof(snapshot));snapshot.state=4;snapshot.acquiring=1;snapshot.async_pending=0;
    snapshot.held=snapshot.pending_count=snapshot.pending_bytes=0;zero(&snapshot.page,sizeof(snapshot.page));
    job=1;starts++;result=acquire(&snapshot,&snapshot.page);
    if(!PostMessageW(parent,0x108a,s->session_generation,(intptr_t)s->async_generation))return TWC_ASYNC_UNCERTAIN;
    return 0;
}
static uint16_t collect(void *c,int mode,const struct tw_source **out) {
    (void)c;if(!job || mode<0 || mode>2)return TWC_ASYNC_UNCERTAIN;
    if(mode==1)result=TWC_ACQUIRE_CANCEL;
    *out=&snapshot;job=0;collects++;return result;
}
static uint16_t finish(void *c) {(void)c;if(job || live || !capture_win32_idle() || tw_palette_win32_uncertain())return TWC_ASYNC_UNCERTAIN;finishes++;return 0;}
static uint16_t notify(void *c,const struct tw_identity *s,const struct tw_identity *a,uint16_t message) {
    (void)c;return callback?callback(s,a,message):TWC_FAILURE;
}
static uint16_t file_prepare(void *c,const char *name,uint16_t *path) {(void)c;const struct tw_file_backend *b=tw_file_win32_backend();return b->prepare(b->context,name,path);}
static uint16_t file_temporary(void *c,uint16_t *path) {(void)c;const struct tw_file_backend *b=tw_file_win32_backend();return b->temporary(b->context,path);}
static uint16_t file_write(void *c,const uint16_t *path,const struct tw_page *p) {return tw_file_win32_palette_write(tw_source_page_palette(c,p),path,p);}
static int initialize(void) {
    if(initialized)return 1;
    const struct tw_backend b={&source,acquire,release_page,NULL,allocate,lock,unlock,free_memory};
    tw_source_initialize(&source,&b,(struct tw_profile){2,150,150});
    const struct tw_event_backend events={NULL,notify,tw_settings_win32_event,tw_progress_win32_event};
    const struct tw_async_backend async={NULL,start,collect,finish};
    const struct tw_window_backend windows={NULL,tw_settings_win32_close};
    const struct tw_file_backend files={&source,file_prepare,file_temporary,file_write};
    if(!tw_source_enable_scan_settings(&source) || !tw_source_enable_events(&source,&events) ||
       !tw_source_enable_page_queue(&source,slots,7) || !tw_source_enable_async(&source,&async) ||
       !tw_source_enable_palette8_system(&source,tw_palette_win32_backend()) ||
       !tw_source_enable_windows(&source,&windows) || !tw_source_enable_settings(&source,tw_settings_win32_backend()) ||
       !tw_source_enable_preview(&source,tw_settings_win32_preview_backend()) || !tw_source_enable_file_transfer(&source,&files))return 0;
    source.palette_selector=1002;
    const char name[]="M1136 LAB synthetic source";for(unsigned i=0;i<sizeof(name);i++)source.identity.product[i]=name[i];
    initialized=1;return 1;
}
uint32_t SW_CALL LabConfigure(lab_notify_fn cb) {if(!initialize() || source.state!=3 || source.owner || !cb)return 1;callback=cb;return 0;}
uint16_t SW_CALL DS_Entry(const struct tw_identity *origin,uint32_t dg,uint16_t dat,uint16_t msg,void *data) {
    if(!initialize())return TWC_FAILURE;
    uint16_t rc=tw_source_entry(&source,origin,dg,dat,msg,data);
    if(!rc && dg==TWC_CONTROL && dat==TWC_IDENTITY && msg==TWC_OPENDS) {
        uint16_t cc=tw_source_set_settings_mode(&source,1,1);if(cc) {source.condition=cc;return TWC_FAILURE;}
    }
    return rc;
}
uint32_t SW_CALL LabObserve(struct lab_observation *o) {
    if(!o || o->bytes!=sizeof(*o) || o->version!=1)return 1;
    struct lab_observation next={sizeof(*o),1,source.state,source.condition,source.uncertain,starts,releases,live,
        collects,finishes,forbidden,source.settings_active,source.held,source.pending_count,source.reset_held,
        initialized && source.state==3 && !source.owner && !source.uncertain && !job && !live && !source.settings_active && capture_win32_idle() && !tw_palette_win32_uncertain()};
    copy(o,&next,sizeof(next));return 0;
}
void lab_forbidden_transport(void) {forbidden++;}
