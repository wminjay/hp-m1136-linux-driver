/* Import-free CPU fixtures for current native stream/module/lease code.
 * OS wrappers are explicit memory effects; producer is borrowed-page stub. */
#include "twain_core.h"
#include "twain_stream_win32.h"
#include "scanner_capture_win32.h"
#define OS __stdcall
struct node {uint32_t used,bytes;uintptr_t aligned[32];};
struct handle {uint32_t kind,signal,closed;};
struct probe {
    struct tw_source source;struct tw_page_slot slots[7];struct node pool[8];struct handle handles[4];
    struct tw_identity app;struct tw_pending pending;
    uint32_t pixel,count,module,module_frees,allocations,attempts,live,closes,crit_gets,crit_frees,posts,fail,clock,events;
    uint16_t (*entry)(struct tw_source *,const struct tw_identity *,uint32_t,uint16_t,uint16_t,void *);
    int (*release)(void *,const struct tw_page *);
    const struct tw_async_backend *(*async)(void);
    const struct tw_stream_backend *(*stream)(void);
};
static struct probe *active;
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static void copy(void *a,const void *b,size_t n) {unsigned char *x=a;const unsigned char *y=b;for(size_t i=0;i<n;i++)x[i]=y[i];}
void *GetProcessHeap(void) {return active;}
void *HeapAlloc(void *heap,uint32_t flags,size_t bytes) {
    if(heap!=active || flags || bytes>sizeof(active->pool[0].aligned) || !active->module)return 0;
    for(unsigned i=0;i<8;i++)if(!active->pool[i].used) {active->pool[i].used=1;active->pool[i].bytes=(uint32_t)bytes;active->allocations++;active->live|=1u<<i;return active->pool[i].aligned;}return 0;
}
int HeapFree(void *heap,uint32_t flags,void *p) {
    if(heap!=active || flags || !active->module)return 0;active->attempts++;
    for(unsigned i=0;i<8;i++)if(p==active->pool[i].aligned && active->pool[i].used) {
        if(active->fail==i+1)return 0;
        active->pool[i].used=0;active->live&=~(1u<<i);return 1;
    }
    return 0;
}
uint32_t GetTickCount(void) {return ++active->clock;}
int InitializeCriticalSectionAndSpinCount(void *p,uint32_t spin) {if(spin)return 0;zero(p,6*sizeof(uintptr_t));active->crit_gets++;return 1;}
void EnterCriticalSection(void *p) {(*(uintptr_t *)p)++;}
void LeaveCriticalSection(void *p) {(*(uintptr_t *)p)--;}
void DeleteCriticalSection(void *p) {if(!*(uintptr_t *)p)active->crit_frees++;}
int GetModuleHandleExW(uint32_t flags,const uint16_t *p,void **out) {if(flags!=4 || !p || active->module)return 0;active->module=1;*out=&active->module;return 1;}
int FreeLibrary(void *p) {if(p!=&active->module || !active->module || active->live)return 0;active->module=0;active->module_frees++;return 1;}
void *CreateEventW(void *security,int manual,int initial,const uint16_t *name) {
    if(security || !manual || initial || name || active->events>=3)return 0;
    struct handle *h=&active->handles[active->events++];h->kind=1;return h;
}
int SetEvent(void *p) {struct handle *h=p;if(h->kind!=1 || h->closed)return 0;h->signal=1;return 1;}
int ResetEvent(void *p) {struct handle *h=p;if(h->kind!=1 || h->closed)return 0;h->signal=0;return 1;}
uint32_t WaitForSingleObject(void *p,uint32_t ms) {(void)ms;struct handle *h=p;if(h->closed)return 0xffffffff;return h->kind==2 || h->signal?0:258;}
int CloseHandle(void *p) {struct handle *h=p;if(h->closed)return 0;h->closed=1;active->closes++;return 1;}
int PostMessageW(void *parent,uint32_t message,uintptr_t session,intptr_t generation) {
    if(parent!=active || message!=0x108a || session!=active->source.session_generation || (uintptr_t)generation!=active->source.async_generation)return 0;
    active->posts++;return 1;
}
static void *thread_begin(void *security,size_t stack,void *entry,uint32_t flags,uint32_t *id) {
    if(security || stack!=0x100000 || !entry || flags || !id)return 0;
    *id=77;active->handles[3].kind=2;return &active->handles[3];
}
void *CreateThread(void *security,size_t stack,uint32_t (*entry)(void *),void *ctx,uint32_t flags,uint32_t *id) {
    void *h=thread_begin(security,stack,(void *)entry,flags,id);if(!h || entry(ctx))return 0;return h;
}
int capture_win32_idle(void) {return 1;}
int tw_palette_win32_uncertain(void) {return 0;}
uint16_t capture_win32_acquire(void *ctx,struct tw_page *p) {(void)ctx;(void)p;return TWC_CC_NODS;}
int capture_win32_release(void *ctx,const struct tw_page *p) {(void)ctx;(void)p;return -1;}
uint16_t capture_win32_acquire_stream(struct tw_source *s,const struct capture_stream *sink) {
    sink->event(sink->context,9,1);
    for(unsigned i=0;i<active->count;i++) {
        unsigned char pixels[24];for(unsigned j=0;j<24;j++)pixels[j]=(unsigned char)(i*43+j*17);
        struct tw_palette palette;zero(&palette,sizeof(palette));palette.count=256;for(unsigned j=0;j<256;j++)palette.colors[j][0]=(unsigned char)(i*43+j);
        if(active->pixel==3) {uint16_t cc=tw_source_palette8_conversion(s,&palette);if(cc)return cc;for(unsigned j=0;j<256;j++)palette.colors[j][0]^=1;}
        struct tw_page page={pixels,0,active->pixel==2?24:8,3,2,active->pixel==2?12:4,150,150,(uint16_t)active->pixel};
        uint16_t cc=sink->page(sink->context,&page,active->pixel==3?&palette:0,i,i,0);if(cc)return cc;
        sink->event(sink->context,24,6);
    }
    sink->event(sink->context,12,8);return 0;
}
/* Actual bound imports expect stdcall on x86, including the thread entry. */
void *OS os_GetProcessHeap(void) {return GetProcessHeap();}
void *OS os_HeapAlloc(void *h,uint32_t f,size_t n) {return HeapAlloc(h,f,n);}
int OS os_HeapFree(void *h,uint32_t f,void *p) {return HeapFree(h,f,p);}
uint32_t OS os_GetTickCount(void) {return GetTickCount();}
int OS os_InitializeCriticalSectionAndSpinCount(void *p,uint32_t spin) {return InitializeCriticalSectionAndSpinCount(p,spin);}
void OS os_EnterCriticalSection(void *p) {EnterCriticalSection(p);}
void OS os_LeaveCriticalSection(void *p) {LeaveCriticalSection(p);}
void OS os_DeleteCriticalSection(void *p) {DeleteCriticalSection(p);}
int OS os_GetModuleHandleExW(uint32_t f,const uint16_t *p,void **out) {return GetModuleHandleExW(f,p,out);}
int OS os_FreeLibrary(void *p) {return FreeLibrary(p);}
void *OS os_CreateEventW(void *s,int m,int i,const uint16_t *n) {return CreateEventW(s,m,i,n);}
int OS os_SetEvent(void *p) {return SetEvent(p);}
int OS os_ResetEvent(void *p) {return ResetEvent(p);}
uint32_t OS os_WaitForSingleObject(void *p,uint32_t ms) {return WaitForSingleObject(p,ms);}
int OS os_CloseHandle(void *p) {return CloseHandle(p);}
int OS os_PostMessageW(void *p,uint32_t msg,uintptr_t s,intptr_t g) {return PostMessageW(p,msg,s,g);}
void *OS os_CreateThread(void *security,size_t stack,void *entry,void *ctx,uint32_t flags,uint32_t *id) {
    void *h=thread_begin(security,stack,entry,flags,id);if(!h || ((uint32_t(OS *)(void *))entry)(ctx))return 0;return h;
}
static uint16_t notify(void *ctx,const struct tw_identity *s,const struct tw_identity *a,uint16_t msg) {(void)ctx;(void)s;(void)a;(void)msg;return 0;}
struct native_critical_layout {void *debug;int32_t count,recursive;void *owner,*semaphore;uintptr_t spin;};
_Static_assert(sizeof(struct native_critical_layout)==(sizeof(void *)==4?24:40),"SDK critical section ABI");
uint32_t probe_info(uint32_t *out) {
    out[0]=sizeof(struct probe);out[1]=sizeof(struct tw_source);out[2]=sizeof(struct tw_stream_update);
    out[3]=sizeof(struct native_critical_layout);out[4]=6*sizeof(uintptr_t);return 0;
}
uint32_t probe_setup(struct probe *p,uint32_t pixel,uint32_t count) {
    if(pixel>3 || !count || count>4)return 1;zero(p,sizeof(*p));active=p;p->pixel=pixel;p->count=count;p->pending.eoj=0xa5a5a5a5;p->app.id=42;
    p->entry=tw_source_entry;p->release=tw_bound_release;p->async=tw_bound_async_backend;p->stream=tw_bound_stream_backend;
    return 0;
}
uint32_t probe_bind(struct probe *p,uintptr_t entry,uintptr_t async,uintptr_t channel,uintptr_t release) {
    p->entry=(void *)entry;p->async=(void *)async;p->stream=(void *)channel;p->release=(void *)release;return 0;
}
uint32_t probe_fail(struct probe *p,uint32_t ordinal) {p->fail=ordinal;return 0;}
uint32_t probe_run(struct probe *p,uint32_t op,void *out) {
    if(op==0) {
        struct tw_backend b={p,capture_win32_acquire,p->release,0,0,0,0,0};tw_source_initialize(&p->source,&b,(struct tw_profile){(uint16_t)p->pixel,150,150});
        struct tw_event_backend e={p,notify,0,0};
        if(!tw_source_enable_events(&p->source,&e) || !tw_source_enable_scan_settings(&p->source) || !tw_source_enable_async(&p->source,p->async()) ||
           !tw_source_enable_page_queue(&p->source,p->slots,7) || !tw_source_enable_stream(&p->source,p->stream()))return 2;
        struct tw_identity identity;zero(&identity,sizeof(identity));identity.id=77;uint16_t rc=p->entry(&p->source,&p->app,1,TWC_IDENTITY,TWC_OPENDS,&identity);if(rc)return rc;
        p->source.xfer_mech=2;p->source.palette_selector=1002;struct tw_ui ui={0,1,p};return p->entry(&p->source,&p->app,1,TWC_UI,TWC_ENABLEDS,&ui);
    }
    if(op==1 || op==3 || op==4) {p->pending.count=0x4242;return p->entry(&p->source,&p->app,1,TWC_PENDING,op==1?TWC_GET:op==3?TWC_ENDXFER:TWC_RESET,&p->pending);}
    if(op==2) {struct tw_image_memory x={0};x.memory=(struct tw_memory){9,16384,out};return p->entry(&p->source,&p->app,2,TWC_IMAGE_MEMORY,TWC_GET,&x);}
    if(op==5)return p->entry(&p->source,&p->app,1,TWC_IDENTITY,TWC_CLOSEDS,0);
    return 0xffff;
}
uint32_t probe_state(struct probe *p,uint32_t *out) {
    uint32_t v[]={p->source.state,p->source.condition,p->pending.count,p->pending.eoj,p->live,p->allocations,p->attempts,
        p->module,p->module_frees,p->source.pending_count,p->source.held,p->source.uncertain,p->source.async_pending,
        p->source.stream_more,p->source.stream_ended,p->source.stream_cache_sequence,p->source.palette8[TWC_PALETTE_DEFAULT].colors[0].blue,
        p->source.palette.count,p->source.palette.colors[0][0],p->closes,p->crit_gets,p->crit_frees,p->posts};
    copy(out,v,sizeof(v));return 0;
}
