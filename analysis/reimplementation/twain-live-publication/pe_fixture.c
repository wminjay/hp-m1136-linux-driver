/* Import-free synthetic live producer, used only for current PE CPU checks. */
#include "twain_core.h"
#include "twain_publication.h"
struct probe {
    struct tw_source source,snapshot;struct tw_page_slot slots[1];struct tp_slot ready[4];struct tp_channel channel;
    struct tw_page pages[4];struct tw_palette palettes[4];unsigned char pixels[4][24];
    struct tw_identity app;struct tw_pending pending;
    uint32_t count,published,released,attempts,fail,closed,live,module,joined,finished,locked,reentry;
    uint16_t (*entry)(struct tw_source *,const struct tw_identity *,uint32_t,uint16_t,uint16_t,void *);
};
static void copy(void *a,const void *b,size_t n) {unsigned char *x=a;const unsigned char *y=b;for(size_t i=0;i<n;i++)x[i]=y[i];}
static int guarded(struct probe *p) {
    if(!p->source.callback_busy)return 0;
    uint16_t cc=p->source.condition;
    if(p->entry(&p->source,&p->app,1,TWC_IDENTITY,TWC_CLOSEDS,0)!=TWC_FAILURE || p->source.condition!=cc)return 0;
    p->reentry++;return 1;
}
static int enter(void *ctx) {struct probe *p=ctx;if(p->locked)return 1;p->locked=1;return 0;}
static void leave(void *ctx) {struct probe *p=ctx;p->locked=0;}
static int release(void *ctx,const struct tw_page *page) {
    struct probe *p=ctx;p->attempts++;if(!p->module || !guarded(p))return 1;
    for(uint32_t i=0;i<p->count;i++)if(page->lease==&p->pages[i] && page->data==p->pixels[i]) {
        if(p->fail==i+1 || (p->released&(1u<<i)))return 1;
        p->released|=1u<<i;return 0;
    }
    return 1;
}
static uint16_t acquire(void *ctx,struct tw_page *page) {(void)ctx;(void)page;return TWC_CC_NODS;}
static uint16_t notify(void *ctx,const struct tw_identity *s,const struct tw_identity *a,uint16_t msg) {
    struct probe *p=ctx;if(s->id!=77 || a->id!=42)return 1;if(msg==0x102)p->closed++;return 0;
}
static uint16_t start(void *ctx,const struct tw_source *s,void *parent) {
    struct probe *p=ctx;(void)parent;if(p->module || !s->stream_active || !s->acquiring)return TWC_CC_OPERATIONERROR;
    copy(&p->snapshot,s,sizeof(*s));p->snapshot.state=4;p->live=p->module=1;
    struct tp_guard guard={p,enter,leave};return tp_initialize(&p->channel,p->ready,4,&guard,s->owner,s->session_generation,s->async_generation,release,p);
}
static uint16_t collect(void *ctx,int mode,const struct tw_source **out) {
    struct probe *p=ctx;if(!guarded(p) || !p->module || p->joined)return TWC_ASYNC_UNCERTAIN;*out=0;
    if(mode==1)p->live=0;
    if(p->live)return TWC_ASYNC_PENDING;
    p->joined=1;*out=&p->snapshot;return 0;
}
static uint16_t finish(void *ctx) {
    struct probe *p=ctx;if(!guarded(p))return TWC_ASYNC_UNCERTAIN;if(!p->module)return 0;
    if(!p->joined || p->source.held || p->source.pending_count || p->channel.count || p->locked || p->released!=((1u<<p->published)-1))return TWC_ASYNC_UNCERTAIN;
    p->module=0;p->finished++;return 0;
}
static uint16_t receive(void *ctx,int mode,uint32_t room,uint32_t after,struct tw_stream_update *out) {
    struct probe *p=ctx;(void)mode;(void)after;if(!guarded(p))return TWC_ASYNC_UNCERTAIN;return tp_receive(&p->channel,room,out);
}
static uint16_t discard(void *ctx) {struct probe *p=ctx;if(!guarded(p) || !p->joined)return TWC_ASYNC_UNCERTAIN;return tp_discard(&p->channel);}
uint32_t probe_info(uint32_t *out) {out[0]=sizeof(struct probe);out[1]=sizeof(struct tw_source);out[2]=sizeof(struct tw_stream_update);return 0;}
uint32_t probe_setup(struct probe *p,uint32_t pixel,uint32_t count) {
    if(pixel>3 || !count || count>4)return 1;
    unsigned char *b=(void *)p;for(size_t i=0;i<sizeof(*p);i++)b[i]=0;
    p->count=count;p->app.id=42;p->pending.eoj=0xa5a5a5a5;p->entry=tw_source_entry;
    struct tw_backend backend={0};backend.context=p;backend.acquire=acquire;backend.release=release;
    tw_source_initialize(&p->source,&backend,(struct tw_profile){(uint16_t)pixel,150,150});
    if(!tw_source_enable_page_queue(&p->source,p->slots,1))return 2;
    struct tw_event_backend events={0};events.context=p;events.notify=notify;
    struct tw_async_backend async={p,start,collect,finish};struct tw_stream_backend stream={p,receive,discard};
    if(!tw_source_enable_events(&p->source,&events) || !tw_source_enable_scan_settings(&p->source) ||
       !tw_source_enable_async(&p->source,&async) || !tw_source_enable_stream(&p->source,&stream))return 3;
    for(uint32_t i=0;i<count;i++) {
        for(uint32_t j=0;j<24;j++)p->pixels[i][j]=(unsigned char)(i*43+j*17);
        struct tw_page page={p->pixels[i],&p->pages[i],pixel==2?24:8,3,2,pixel==2?12:4,150,150,(uint16_t)pixel};
        copy(&p->pages[i],&page,sizeof(page));p->palettes[i].count=256;
        for(unsigned j=0;j<256;j++)p->palettes[i].colors[j][0]=(unsigned char)(i*43+j);
    }
    struct tw_identity identity;unsigned char *id=(void *)&identity;for(size_t i=0;i<sizeof(identity);i++)id[i]=0;
    identity.id=77;uint16_t rc=p->entry(&p->source,&p->app,1,TWC_IDENTITY,TWC_OPENDS,&identity);
    p->source.profile=(struct tw_profile){(uint16_t)pixel,150,150};p->source.xfer_mech=2;return rc;
}
uint32_t probe_bind(struct probe *p,uintptr_t entry) {p->entry=(void *)entry;return 0;}
uint32_t probe_fail(struct probe *p,uint32_t ordinal) {p->fail=ordinal;return 0;}
uint32_t probe_run(struct probe *p,uint32_t op,void *buffer) {
    if(op==0) {struct tw_ui ui={0};return p->entry(&p->source,&p->app,1,TWC_UI,TWC_ENABLEDS,&ui);}
    if(op==1 || op==3 || op==4) {p->pending.count=0x4242;return p->entry(&p->source,&p->app,1,TWC_PENDING,op==1?TWC_GET:op==3?TWC_ENDXFER:TWC_RESET,&p->pending);}
    if(op==2) {struct tw_image_memory x={0};x.memory.flags=9;x.memory.length=16384;x.memory.data=buffer;return p->entry(&p->source,&p->app,2,TWC_IMAGE_MEMORY,TWC_GET,&x);}
    if(op==5)return p->entry(&p->source,&p->app,1,TWC_IDENTITY,TWC_CLOSEDS,0);
    if(op==6) {
        uint32_t i=p->published;if(i>=p->count)return TWC_CC_BADVALUE;
        uint16_t cc=tp_publish(&p->channel,&p->pages[i],p->pages[i].pixel_type==3?&p->palettes[i]:0);if(cc)return cc;
        p->published++;return tp_state(&p->channel,1,0);
    }
    if(op==7) {uint16_t cc=tp_state(&p->channel,0,1);if(!cc)p->live=0;return cc;}
    return 0xffff;
}
uint32_t probe_state(struct probe *p,uint32_t *out) {
    uint32_t v[]={p->source.state,p->source.condition,p->pending.count,p->pending.eoj,p->released,p->attempts,
        p->source.pending_count,p->source.held,p->source.uncertain,p->closed,p->source.row,p->source.done,
        p->source.held && !p->source.uncertain?p->source.page.data[0]:0,p->source.palette.count,p->source.palette.colors[0][0],
        p->source.stream_active,p->source.async_pending,p->source.stream_more,p->source.stream_ended,p->channel.count,
        p->finished,p->module,p->joined,p->source.stream_sequence,p->reentry};
    copy(out,v,sizeof(v));return 0;
}
