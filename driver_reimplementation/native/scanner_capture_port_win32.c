/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scanner_capture_port_win32.h"
#include "scanner_win32_api.h"
SW_IMPORT uint32_t SW_CALL GetTickCount(void);
struct cp_state {
    void *heap;unsigned char *frame,*source,*pixels;struct sw_context *device;
    struct ac_state engine;struct sw_result native;cp_callback callback;void *callback_context;
    uint32_t started,quarantined,cancel_requested,callback_failed,read_at,read_size;
    unsigned char incoming[65536];
};
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static uint32_t elapsed(struct cp_state *s) {return GetTickCount()-s->started;}
static void observe(struct cp_state *s) {
    if(!s->callback || s->cancel_requested)return;
    const struct cp_progress p={elapsed(s),s->engine.result,s->engine.width,s->engine.rows,s->engine.pixel_bytes,
        s->engine.source_bytes,s->engine.job_possible && s->engine.command==AC_NO_COMMAND};
    int answer=s->callback(s->callback_context,&p);if(answer) {s->cancel_requested=1;s->callback_failed=answer!=1;}
}
static int settled(struct cp_state *s,int result) {
    while(result==SW_PENDING && elapsed(s)<ac_deadline(&s->engine)) {observe(s);result=sw_poll(s->device,100,&s->native);}
    if(result==SW_PENDING) {
        (void)sw_cancel(s->device,&s->native);uint32_t start=elapsed(s);
        do {result=sw_poll(s->device,100,&s->native);}while(result==SW_PENDING && elapsed(s)-start<5000);
    }
    if(result==SW_PENDING)s->quarantined=1;
    return result;
}
int cp_release(struct cp_state **owner) {
    if(!owner || !*owner)return CP_ARGUMENT;
    struct cp_state *s=*owner;if(s->quarantined)return CP_UNKNOWN;
    if(s->device && sw_close(&s->device,&s->native)!=SW_OK) {s->quarantined=1;return CP_UNKNOWN;}
    unsigned char **buffers[]={&s->frame,&s->source,&s->pixels};
    for(unsigned i=0;i<3;i++)if(*buffers[i]) {
        if(!HeapFree(s->heap,0,*buffers[i])) {s->quarantined=1;return CP_UNKNOWN;}
        *buffers[i]=NULL;
    }
    if(!HeapFree(s->heap,0,s)) {s->quarantined=1;return CP_UNKNOWN;}
    *owner=NULL;return CP_OK;
}
static int finish(struct cp_state **owner,struct cp_result *out,int code,int keep_page) {
    struct cp_state *s=*owner;
    out->engine_action=s->engine.result;out->engine_error=s->engine.error;out->ownership=s->engine.ownership;
    out->job_possible=s->engine.job_possible;out->pending_io=s->native.pending;out->native=s->native;
    if(s->quarantined || s->engine.ownership || s->engine.job_possible) {s->quarantined=1;out->code=CP_UNKNOWN;return CP_UNKNOWN;}
    if(s->device && sw_close(&s->device,&s->native)!=SW_OK) {s->quarantined=1;out->native=s->native;out->code=CP_UNKNOWN;return CP_UNKNOWN;}
    if(!keep_page && cp_release(owner)!=CP_OK) {out->code=CP_UNKNOWN;return CP_UNKNOWN;}
    out->code=(uint32_t)code;return code;
}
int cp_acquire(struct cp_state **owner,const struct cp_request *r,struct cp_page *page,struct cp_result *out,cp_callback callback,void *context) {
    if(!owner || !r || !page || !out)return CP_ARGUMENT;
    if(*owner)return CP_BUSY;
    if(!r->file || r->file==(void *)(intptr_t)-1 || !r->event || r->event==(void *)(intptr_t)-1 || r->file==r->event ||
       r->frame_capacity<100 || r->frame_capacity>16u*1024*1024 || !r->source_capacity || r->source_capacity>64u*1024*1024 || !r->pixel_capacity || r->pixel_capacity>64u*1024*1024)return CP_ARGUMENT;
    zero(page,sizeof(*page));zero(out,sizeof(*out));void *heap=GetProcessHeap();
    struct cp_state *s=heap?HeapAlloc(heap,0,sizeof(*s)):NULL;
    if(!s) {out->code=CP_NOMEM;return CP_NOMEM;}
    zero(s,sizeof(*s));s->heap=heap;s->callback=callback;s->callback_context=context;*owner=s;
    s->frame=HeapAlloc(heap,0,r->frame_capacity);s->source=HeapAlloc(heap,0,r->source_capacity);s->pixels=HeapAlloc(heap,0,r->pixel_capacity);
    if(!s->frame || !s->source || !s->pixels)return finish(owner,out,CP_NOMEM,0);
    const struct ac_storage storage={s->frame,s->source,s->pixels,r->frame_capacity,r->source_capacity,r->pixel_capacity};
    s->started=GetTickCount();
    if(ac_begin(&s->engine,&r->config,&storage,0)!=AC_WRITE)return finish(owner,out,CP_ARGUMENT,0);
    observe(s);
    if(s->cancel_requested) {int action=ac_cancel(&s->engine,elapsed(s));if(action==AC_CANCELLED)return finish(owner,out,s->callback_failed?CP_FAILED:CP_CANCELLED,0);}
    int borrowed=sw_borrow(r->file,r->event,&s->device,&s->native);
    if(borrowed!=SW_OK)
        return finish(owner,out,borrowed==SW_BUSY?CP_BUSY:s->native.error==8?CP_NOMEM:CP_FAILED,0);
    for(unsigned steps=0;steps<1000000;steps++) {
        int action=ac_action(&s->engine);
        if(action==AC_DONE || action==AC_CANCELLED || action==AC_ABORTED) {
            if(s->read_at!=s->read_size) {s->quarantined=1;return finish(owner,out,CP_FAILED,0);}
            if(action==AC_CANCELLED || action==AC_ABORTED)return finish(owner,out,action==AC_CANCELLED && !s->callback_failed?CP_CANCELLED:CP_FAILED,0);
            if(s->callback_failed)return finish(owner,out,CP_FAILED,0);
            int result=finish(owner,out,CP_OK,1);if(result!=CP_OK)return result;
            page->data=s->pixels;page->bytes=s->engine.pixel_bytes;page->width=s->engine.width;page->height=s->engine.rows;
            page->stride=s->engine.width*(r->config.layout==AC_GRAY8?1:3);page->dpi=r->config.dpi;page->layout=r->config.layout;return CP_OK;
        }
        observe(s);
        if(s->cancel_requested && !s->engine.cancel)action=ac_cancel(&s->engine,elapsed(s));
        if(action==AC_CANCELLED)continue;
        if(action==AC_WRITE) {
            const unsigned char *bytes=NULL;uint32_t count=0;
            if(ac_next_write(&s->engine,&bytes,&count)!=AC_WRITE)return finish(owner,out,CP_FAILED,0);
            int result=settled(s,sw_start(s->device,SW_WRITE,bytes,count,&s->native));
            int known=(result==SW_OK || result==SW_SHORT)?s->native.actual_known:!s->native.submitted;
            int next=ac_write_result(&s->engine,known,s->native.actual,elapsed(s));
            if(s->native.submitted && (result!=SW_OK || next==AC_FAILED))s->quarantined=1;
            if(result==SW_PENDING || next==AC_FAILED || sw_acknowledge(s->device)!=SW_OK)return finish(owner,out,CP_FAILED,0);
        } else if(action==AC_READ) {
            if(s->read_at==s->read_size) {
                int result=settled(s,sw_start(s->device,SW_READ,NULL,sizeof(s->incoming),&s->native));
                if(result!=SW_OK || !s->native.actual_known || !s->native.actual) {s->quarantined=1;(void)ac_transport_failed(&s->engine,elapsed(s));return finish(owner,out,CP_FAILED,0);}
                s->read_at=0;
                if(sw_copy_read(s->device,s->incoming,sizeof(s->incoming),&s->read_size)!=SW_OK || sw_acknowledge(s->device)!=SW_OK)return finish(owner,out,CP_FAILED,0);
            }
            uint32_t used=0;int next=ac_feed(&s->engine,s->incoming+s->read_at,s->read_size-s->read_at,&used,elapsed(s));s->read_at+=used;
            if(next==AC_FAILED || next==AC_ARGUMENT || !used) {s->quarantined=1;if(next!=AC_FAILED)(void)ac_transport_failed(&s->engine,elapsed(s));return finish(owner,out,CP_FAILED,0);}
        } else return finish(owner,out,CP_FAILED,0);
    }
    (void)ac_transport_failed(&s->engine,elapsed(s));return finish(owner,out,CP_FAILED,0);
}
