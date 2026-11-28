/* Synthetic callbacks for current private/bound x86/x64 core CPU tests. */
#include "twain_core.h"
struct probe {
    struct tw_source source;struct tw_page_slot slots[3];struct tw_page pages[4];
    struct tw_palette palettes[4];unsigned char pixels[4][24];
    struct tw_identity app;struct tw_pending pending;
    uint32_t count,released,attempts,fail,closed;
    uint16_t (*entry)(struct tw_source *,const struct tw_identity *,uint32_t,uint16_t,uint16_t,void *);
};
static void copy(void *a,const void *b,size_t n) {unsigned char *x=a;const unsigned char *y=b;for(size_t i=0;i<n;i++)x[i]=y[i];}
static uint16_t acquire(void *ctx,struct tw_page *page) {
    struct probe *p=ctx;if(page!=&p->source.page)return TWC_CC_OPERATIONERROR;
    copy(page,&p->pages[0],sizeof(*page));
    uint16_t cc=tw_source_attach_palette(&p->source,page,page->pixel_type==3?&p->palettes[0]:0);if(cc)return cc;
    for(uint32_t i=1;i<p->count;i++) {cc=tw_source_enqueue_page(&p->source,&p->pages[i],page->pixel_type==3?&p->palettes[i]:0);if(cc)return cc;}
    return 0;
}
static int release(void *ctx,const struct tw_page *page) {
    struct probe *p=ctx;p->attempts++;
    for(uint32_t i=0;i<p->count;i++)if(page->lease==&p->pages[i] && page->data==p->pixels[i]) {
        if(p->fail==i+1)return 1;
        if(p->released&(1u<<i))return 1;
        p->released|=1u<<i;return 0;
    }
    return 1;
}
static uint16_t notify(void *ctx,const struct tw_identity *s,const struct tw_identity *a,uint16_t msg) {
    struct probe *p=ctx;if(s->id!=77 || a->id!=42)return 1;if(msg==0x102)p->closed++;return 0;
}
uint32_t probe_info(uint32_t *out) {out[0]=sizeof(struct probe);out[1]=sizeof(struct tw_source);out[2]=sizeof(struct tw_page_slot);return 0;}
uint32_t probe_setup(struct probe *p,uint32_t pixel,uint32_t count) {
    if(pixel>3 || !count || count>4)return 1;
    unsigned char *b=(void *)p;for(size_t i=0;i<sizeof(*p);i++)b[i]=0;
    p->count=count;p->app.id=42;p->pending.eoj=0xa5a5a5a5;p->entry=tw_source_entry;
    struct tw_backend backend={0};backend.context=p;backend.acquire=acquire;backend.release=release;
    tw_source_initialize(&p->source,&backend,(struct tw_profile){(uint16_t)pixel,150,150});
    if(!tw_source_enable_page_queue(&p->source,p->slots,3))return 2;
    struct tw_event_backend events={0};events.context=p;events.notify=notify;if(!tw_source_enable_events(&p->source,&events))return 3;
    for(uint32_t i=0;i<count;i++) {
        for(uint32_t j=0;j<24;j++)p->pixels[i][j]=(unsigned char)(i*43+j*17);
        struct tw_page page={p->pixels[i],&p->pages[i],pixel==2?24:8,3,2,pixel==2?12:4,150,150,(uint16_t)pixel};
        copy(&p->pages[i],&page,sizeof(page));p->palettes[i].count=256;
        for(unsigned j=0;j<256;j++)p->palettes[i].colors[j][0]=(unsigned char)(i*43+j);
    }
    struct tw_identity identity;unsigned char *id=(void *)&identity;for(size_t i=0;i<sizeof(identity);i++)id[i]=0;
    identity.id=77;uint16_t rc=p->entry(&p->source,&p->app,1,TWC_IDENTITY,TWC_OPENDS,&identity);
    p->source.xfer_mech=2;return rc;
}
uint32_t probe_bind(struct probe *p,uintptr_t entry) {p->entry=(void *)entry;return 0;}
uint32_t probe_fail(struct probe *p,uint32_t ordinal) {p->fail=ordinal;return 0;}
uint32_t probe_run(struct probe *p,uint32_t op,void *buffer) {
    if(op==0) {struct tw_ui ui={0};return p->entry(&p->source,&p->app,1,TWC_UI,TWC_ENABLEDS,&ui);}
    if(op==1 || op==3 || op==4) {p->pending.count=0x4242;return p->entry(&p->source,&p->app,1,TWC_PENDING,op==1?TWC_GET:op==3?TWC_ENDXFER:TWC_RESET,&p->pending);}
    if(op==2) {struct tw_image_memory x={0};x.memory.flags=9;x.memory.length=16384;x.memory.data=buffer;return p->entry(&p->source,&p->app,2,TWC_IMAGE_MEMORY,TWC_GET,&x);}
    if(op==5)return p->entry(&p->source,&p->app,1,TWC_IDENTITY,TWC_CLOSEDS,0);
    return 0xffff;
}
uint32_t probe_state(struct probe *p,uint32_t *out) {
    uint32_t v[]={p->source.state,p->source.condition,p->pending.count,p->pending.eoj,p->released,p->attempts,
        p->source.pending_count,p->source.held,p->source.uncertain,p->closed,p->source.row,p->source.done,
        p->source.held && !p->source.uncertain?p->source.page.data[0]:0,p->source.palette.count,p->source.palette.colors[0][0]};
    copy(out,v,sizeof(v));return 0;
}
