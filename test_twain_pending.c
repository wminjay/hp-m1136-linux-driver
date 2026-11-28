/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic finite page producers;
 * real pthread publication, no USB, OS GUI or user files. */
#include "twain_core.h"
#include <assert.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const struct tw_identity app={.id=42},identity={.id=77};
struct fixture {
    struct tw_source source,snapshot;
    struct {unsigned char before[16];struct tw_page_slot slots[3];unsigned char after[16];} storage;
    unsigned char *pixels[4];struct tw_page pages[4];struct tw_palette palettes[4];
    unsigned count,pixel,method,async,releases,order[4],attempts,fail,finished,closes,writes,job;
    unsigned cancel,observations,queue_first;int dirty,reject,duplicate,wrong_snapshot;
    pthread_t thread;pthread_mutex_t mutex;pthread_cond_t cond;int go,active;
};
static uint16_t call(struct fixture *f,uint32_t dg,uint16_t dat,uint16_t msg,void *p) {
    return tw_source_entry(&f->source,&app,dg,dat,msg,p);
}
static uint16_t pending(struct fixture *f,uint16_t msg,uint16_t count,uint16_t rc) {
    unsigned char raw[38];memset(raw,0xa5,sizeof(raw));struct tw_pending *p=(void *)(raw+16);p->count=0x4242;
    uint16_t got=call(f,1,TWC_PENDING,msg,p);assert(got==rc);
    for(unsigned i=0;i<sizeof(raw);i++)if(i<16 || i>=18)assert(raw[i]==0xa5);
    if(!rc)assert(p->count==count);else assert(p->count==0x4242);
    return got;
}
static void guard(struct fixture *f) {
    for(unsigned i=0;i<16;i++)assert(f->storage.before[i]==0xa5 && f->storage.after[i]==0xa5);
}
static uint16_t acquire(void *ctx,struct tw_page *out) {
    struct fixture *f=ctx;
    struct tw_source *s=(void *)((unsigned char *)out - offsetof(struct tw_source,page));
    *out=f->pages[0];
    assert(!tw_source_attach_palette(s,out,f->pixel==3?&f->palettes[0]:NULL));
    if(f->reject) {
        struct tw_page p=f->pages[1];struct tw_palette pal=f->palettes[1];
        uint32_t bytes=s->pending_bytes;
        p.lease=out->lease;assert(tw_source_enqueue_page(s,&p,NULL)==TWC_CC_BADVALUE);
        p=f->pages[1];p.data=out->data+1;assert(tw_source_enqueue_page(s,&p,NULL)==TWC_CC_BADVALUE);
        p=f->pages[1];p.x_dpi++;assert(tw_source_enqueue_page(s,&p,NULL)==TWC_CC_BADVALUE);
        p=f->pages[1];p.width=0;assert(tw_source_enqueue_page(s,&p,NULL)==TWC_CC_BADVALUE);
        p=f->pages[1];p.pixel_type=3;pal.count=0;assert(tw_source_enqueue_page(s,&p,&pal)==TWC_CC_BADVALUE);
        unsigned char *budget=malloc(TWC_MAX_PAGE);assert(budget);
        p=f->pages[1];p.data=budget;p.lease=budget;p.width=16384;p.height=4096;p.stride=16384;p.bytes=TWC_MAX_PAGE;
        assert(tw_source_enqueue_page(s,&p,NULL)==TWC_CC_BADVALUE);
        free(budget);
        assert(!s->pending_count && s->pending_bytes==bytes);
    }
    for(unsigned i=1;i<f->count;i++) {
        struct tw_palette pal=f->palettes[i];
        assert(!tw_source_enqueue_page(s,&f->pages[i],f->pixel==3?&pal:NULL));
        memset(&pal,0,sizeof(pal));
    }
    if(f->reject) {
        assert(s->pending_count==3);
        assert(tw_source_enqueue_page(s,&f->pages[1],NULL)==TWC_CC_LOWMEMORY);
    }
    if(f->duplicate)s->page=s->pending_pages[0].page;
    return f->dirty?TWC_CC_OPERATIONERROR:0;
}
static int release(void *ctx,const struct tw_page *p) {
    struct fixture *f=ctx;unsigned i=0;
    while(i<f->count && p->lease!=&f->pages[i])i++;
    assert(i<f->count && p->data==f->pixels[i]);
    f->attempts++;if(f->fail==i+1)return -1;
    assert(f->releases<4);f->order[f->releases++]=i;
    free(f->pixels[i]);f->pixels[i]=NULL;return 0;
}
static uint16_t notify(void *ctx,const struct tw_identity *s,const struct tw_identity *a,uint16_t message) {
    struct fixture *f=ctx;assert(s->id==77 && a->id==42);
    if(message==0x102)f->closes++;else assert(message==0x101);return 0;
}
static void *allocate(void *ctx,uint32_t n) {(void)ctx;return malloc(n);}
static void *lock(void *ctx,void *p) {(void)ctx;return p;}
static void unlock(void *ctx,void *p) {(void)ctx;assert(p);}
static void free_handle(void *ctx,void *p) {(void)ctx;free(p);}
static uint16_t prepare(void *ctx,const char *p,uint16_t *out) {(void)ctx;(void)p;out[0]='x';out[1]=0;return 0;}
static uint16_t temporary(void *ctx,uint16_t *out) {return prepare(ctx,"",out);}
static uint16_t write_page(void *ctx,const uint16_t *path,const struct tw_page *p) {
    struct fixture *f=ctx;unsigned i=f->writes++;assert(path[0]=='x' && i<f->count && p->lease==&f->pages[i]);
    const struct tw_palette *pal=tw_source_page_palette(&f->source,p);
    if(f->pixel==3)assert(pal && !memcmp(pal,&f->palettes[i],sizeof(*pal)));else assert(!pal);
    assert(!memcmp(p->data,f->pixels[i],p->bytes));return 0;
}
static void *worker(void *ctx) {
    struct fixture *f=ctx;assert(!pthread_mutex_lock(&f->mutex));
    while(!f->go)assert(!pthread_cond_wait(&f->cond,&f->mutex));
    assert(!pthread_mutex_unlock(&f->mutex));
    f->snapshot.async_error=acquire(f,&f->snapshot.page);return NULL;
}
static uint16_t start(void *ctx,const struct tw_source *s,void *parent) {
    struct fixture *f=ctx;(void)parent;assert(!f->active && !s->held && !s->pending_count);
    f->snapshot=*s;f->snapshot.state=4;f->active=1;f->job=1;f->go=0;
    assert(!pthread_create(&f->thread,NULL,worker,f));return 0;
}
static uint16_t collect(void *ctx,int mode,const struct tw_source **snapshot) {
    struct fixture *f=ctx;assert(f->active);*snapshot=NULL;
    if(!mode)return TWC_ASYNC_PENDING;
    assert(!pthread_mutex_lock(&f->mutex));f->go=1;assert(!pthread_cond_signal(&f->cond));assert(!pthread_mutex_unlock(&f->mutex));
    assert(!pthread_join(f->thread,NULL));f->active=0;*snapshot=&f->snapshot;
    if(f->wrong_snapshot)f->snapshot.pending_pages=NULL;
    return f->snapshot.async_error;
}
static uint16_t finish(void *ctx) {
    struct fixture *f=ctx;assert(!f->active);
    if(f->job) {assert(f->releases==f->count && !f->source.held && !f->source.pending_count);f->finished++;f->job=0;}
    return 0;
}
static int cancelled(void *ctx) {struct fixture *f=ctx;return f->cancel && ++f->observations==3;}
static void setup(struct fixture *f,unsigned pixel,unsigned method,unsigned async,unsigned count) {
    memset(f,0,sizeof(*f));f->pixel=pixel;f->method=method;f->async=async;f->count=count;
    assert(!pthread_mutex_init(&f->mutex,NULL) && !pthread_cond_init(&f->cond,NULL));
    struct tw_backend b={f,acquire,release,NULL,allocate,lock,unlock,free_handle};
    tw_source_initialize(&f->source,&b,(struct tw_profile){(uint16_t)pixel,150,150});
    memset(&f->storage,0xa5,sizeof(f->storage));
    assert(!tw_source_enable_page_queue(NULL,f->storage.slots,3));
    assert(!tw_source_enable_page_queue(&f->source,NULL,3));
    assert(!tw_source_enable_page_queue(&f->source,f->storage.slots,0));
    assert(!tw_source_enable_page_queue(&f->source,f->storage.slots,65535));
    assert(!tw_source_enable_page_queue(&f->source,(void *)&f->source,1));
    assert(tw_source_enable_page_queue(&f->source,f->storage.slots,3));
    assert(!tw_source_enable_page_queue(&f->source,f->storage.slots,3));
    const struct tw_event_backend e={f,notify,NULL,NULL};assert(tw_source_enable_events(&f->source,&e));
    if(async || method==1)assert(tw_source_enable_scan_settings(&f->source));
    if(async) {const struct tw_async_backend a={f,start,collect,finish};assert(tw_source_enable_async(&f->source,&a));}
    if(method==1) {const struct tw_file_backend file={f,prepare,temporary,write_page};assert(tw_source_enable_file_transfer(&f->source,&file));}
    assert(!call(f,1,TWC_IDENTITY,TWC_OPENDS,(void *)&identity));
    f->source.profile=(struct tw_profile){(uint16_t)pixel,150,150};f->source.xfer_mech=(uint16_t)method;
    assert(!tw_source_enable_page_queue(&f->source,f->storage.slots,3));
    for(unsigned i=0;i<count;i++) {
        uint32_t width=3+i,logical=pixel==0?(width+7)/8:width*(pixel==2?3u:1u),stride=(logical+3)&~3u,height=5000+i*41;
        f->pixels[i]=malloc(stride*height);assert(f->pixels[i]);
        for(uint32_t y=0;y<height;y++)for(uint32_t x=0;x<stride;x++)f->pixels[i][y*stride+x]=(unsigned char)(i*43+y*17+x*3);
        f->pages[i]=(struct tw_page){f->pixels[i],&f->pages[i],stride*height,width,height,stride,150,150,(uint16_t)pixel};
        f->palettes[i].count=256;
        for(unsigned j=0;j<256;j++)for(unsigned k=0;k<4;k++)f->palettes[i].colors[j][k]=(unsigned char)(i*51+j+k*27);
    }
    assert(tw_source_enqueue_page(&f->source,&f->pages[0],NULL)==TWC_CC_SEQERROR);
    pending(f,TWC_GET,0,0);guard(f);
    if(method==1) {struct tw_setup_file file={.name="synthetic.bmp",.format=2};assert(!call(f,1,TWC_SETUP_FILE,TWC_SET,&file));}
}
static uint16_t enable(struct fixture *f) {
    struct tw_ui ui={0};uint16_t rc=call(f,1,TWC_UI,TWC_ENABLEDS,&ui);
    if(!rc && f->async) {
        assert(f->source.async_pending && !f->source.held && !f->source.pending_count);
        pending(f,TWC_GET,65535,f->dirty || f->duplicate || f->wrong_snapshot?TWC_FAILURE:TWC_SUCCESS);
    }
    return rc;
}
static void transfer(struct fixture *f,unsigned page) {
    assert(f->source.page.lease==&f->pages[page] && f->source.row==0 && !f->source.done);
    const struct tw_palette *pal=tw_source_page_palette(&f->source,&f->source.page);
    if(f->pixel==3)assert(pal && !memcmp(pal,&f->palettes[page],sizeof(*pal)));else assert(!pal);
    if(f->method==0) {
        void *dib=NULL;assert(call(f,2,TWC_IMAGE_NATIVE,TWC_GET,&dib)==TWC_XFERDONE && dib);
        uint32_t width,height;memcpy(&width,(unsigned char *)dib+4,4);memcpy(&height,(unsigned char *)dib+8,4);
        assert(width==f->pages[page].width && height==f->pages[page].height);
        if(f->pixel==3)for(unsigned j=0;j<256;j++) {
            const unsigned char *color=(unsigned char *)dib+40+j*4;
            assert(!memcmp(color,f->palettes[page].colors[j],3) && !color[3]);
        }
        free(dib);
    } else if(f->method==1)assert(call(f,2,TWC_IMAGE_FILE,TWC_GET,NULL)==TWC_XFERDONE);
    else {
        unsigned char raw[16416];uint32_t row=0;uint16_t rc;
        do {
            memset(raw,0xa5,sizeof(raw));struct tw_image_memory x={0};x.memory=(struct tw_memory){9,16384,raw+16};
            rc=call(f,2,TWC_IMAGE_MEMORY,TWC_GET,&x);assert(rc==0 || rc==TWC_XFERDONE || (f->cancel && rc==TWC_CANCEL));
            assert(x.y_offset==row && x.rows && x.bytes_written==x.bytes_per_row*x.rows);
            uint32_t logical=f->pixel==0?f->pages[page].stride:f->pages[page].width*(f->pixel==2?3u:1u);
            if(rc!=TWC_CANCEL)for(uint32_t y=0;y<x.rows;y++)assert(!memcmp(raw+16+y*x.bytes_per_row,f->pixels[page]+(row+y)*f->pages[page].stride,logical));
            for(unsigned i=0;i<16;i++)assert(raw[i]==0xa5 && raw[16400+i]==0xa5);
            row+=x.rows;
            if(rc==TWC_CANCEL) {assert(!f->source.held && !f->source.pending_count);return;}
            pending(f,TWC_GET,f->source.pending_count?65535:0,0);
        } while(rc!=TWC_XFERDONE);
        assert(row==f->pages[page].height);
    }
    assert(f->source.state==7 && f->source.done && f->releases==page);
    pending(f,TWC_GET,f->source.pending_count?65535:0,0);
}
static void cleanup(struct fixture *f) {
    if(!f->source.uncertain) {
        assert(!call(f,1,TWC_IDENTITY,TWC_CLOSEDS,NULL));
        assert(!f->source.held && !f->source.pending_count && !f->source.pending_bytes && !f->source.pending_unknown);
        assert(f->releases==f->count && (!f->async || f->finished==1));
        for(unsigned i=0;i<f->count;i++)assert(f->order[i]==(f->queue_first?(i+1)%f->count:i));
        for(unsigned i=0;i<sizeof(f->storage.slots);i++)assert(((unsigned char *)f->storage.slots)[i]==0);
    }
    guard(f);for(unsigned i=0;i<f->count;i++)free(f->pixels[i]);
    assert(!pthread_cond_destroy(&f->cond) && !pthread_mutex_destroy(&f->mutex));
}
static int reference_release(void *ctx,const struct tw_page *page) {unsigned *count=ctx;assert(page->data && page->lease);(*count)++;return 0;}
static void reference(void) {
    unsigned msg,state,count,flag,active;
    while(scanf("%u %u %u %u %u",&msg,&state,&count,&flag,&active)==5) {
        struct tw_source s;struct tw_page_slot slots[3];unsigned char pixels[4][4]={{0}};unsigned released=0;
        struct tw_backend b={.context=&released,.release=reference_release};
        tw_source_initialize(&s,&b,(struct tw_profile){1,150,150});assert(tw_source_enable_page_queue(&s,slots,3));
        assert(count<=3 && active<=1);s.state=(uint16_t)state;s.owner=42;s.pending_unknown=(uint16_t)flag;
        for(unsigned i=0;i<count;i++)slots[i].page=(struct tw_page){pixels[i],pixels[i],4,1,1,4,150,150,1};
        s.pending_count=count;s.pending_bytes=count*4;
        if(active) {s.page=(struct tw_page){pixels[3],pixels[3],4,1,1,4,150,150,1};s.held=1;}
        struct tw_pending p={0,0xa5a5a5a5};uint16_t rc=tw_source_entry(&s,&app,1,TWC_PENDING,(uint16_t)msg,&p);
        printf("%u %u %u %u %u %u\n",rc,s.condition,p.count,s.state,p.eoj,released);
    }
}
int main(int argc,char **argv) {
    assert(argc==2);struct fixture f;
    if(!strcmp(argv[1],"reference")) {reference();return 0;}
    if(!strcmp(argv[1],"matrix")) {
        unsigned flows=0;
        for(unsigned a=0;a<2;a++)for(unsigned p=0;p<4;p++)for(unsigned m=0;m<3;m++)for(unsigned n=1;n<=4;n++) {
            setup(&f,p,m,a,n);assert(!enable(&f));pending(&f,TWC_GET,65535,0);
            for(unsigned i=0;i<n;i++) {
                transfer(&f,i);pending(&f,TWC_ENDXFER,(uint16_t)(n-i-1),0);
                assert(f.source.state==6 && f.releases==i+1 && f.closes==(unsigned)(i==n-1));
                assert(f.finished==(unsigned)(a && i==n-1));
            }
            pending(&f,TWC_GET,0,0);cleanup(&f);flows++;
        }
        assert(flows==96);
    } else {
        setup(&f,1,2,1,4);
        if(!strcmp(argv[1],"reject"))f.reject=1;
        if(!strcmp(argv[1],"dirty"))f.dirty=1;
        if(!strcmp(argv[1],"duplicate"))f.duplicate=1;
        if(!strcmp(argv[1],"snapshot"))f.wrong_snapshot=1;
        assert(!enable(&f));
        if(f.dirty || f.duplicate || f.wrong_snapshot) {
            assert(f.source.uncertain && !f.releases && !f.finished);pending(&f,TWC_RESET,0,TWC_FAILURE);
            assert(call(&f,1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==TWC_FAILURE);cleanup(&f);
        } else if(!strcmp(argv[1],"fail-first") || !strcmp(argv[1],"fail-third")) {
            /* RESET first disposes queued pages1..3; active page0 is retained. */
            f.fail=!strcmp(argv[1],"fail-first")?2:4;pending(&f,TWC_RESET,0,TWC_FAILURE);
            assert(f.source.uncertain && f.attempts==f.fail-1 && f.releases==f.fail-2 && !f.finished && f.source.reset_held);
            pending(&f,TWC_RESET,0,TWC_FAILURE);assert(call(&f,1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==TWC_FAILURE && f.attempts==f.fail-1);cleanup(&f);
        } else {
            f.queue_first=!strcmp(argv[1],"end-before-start") || !strcmp(argv[1],"partial-reset") || !strcmp(argv[1],"alias-next") || !strcmp(argv[1],"reject");
            if(!strcmp(argv[1],"cancel")) {const struct tw_memory_control c={&f,cancelled,NULL};f.source.memory_control=c;f.cancel=1;transfer(&f,0);pending(&f,TWC_ENDXFER,0,0);}
            else if(!strcmp(argv[1],"end-before-start"))pending(&f,TWC_ENDXFER,0,0);
            else if(!strcmp(argv[1],"disable")) {struct tw_ui ui={0};assert(!call(&f,1,TWC_UI,TWC_DISABLEDS,&ui));}
            else if(!strcmp(argv[1],"partial-reset")) {unsigned char raw[16384];struct tw_image_memory x={0};x.memory=(struct tw_memory){9,sizeof(raw),raw};assert(!call(&f,2,TWC_IMAGE_MEMORY,TWC_GET,&x));pending(&f,TWC_RESET,0,0);}
            else if(!strcmp(argv[1],"alias-next")) {struct tw_image_memory x={0};x.memory=(struct tw_memory){9,16384,f.pixels[1]};assert(call(&f,2,TWC_IMAGE_MEMORY,TWC_GET,&x)==TWC_FAILURE && f.source.condition==TWC_CC_BADVALUE && !f.source.row);pending(&f,TWC_RESET,0,0);}
            else if(!strcmp(argv[1],"reject"))pending(&f,TWC_RESET,0,0);
            else if(strcmp(argv[1],"close"))abort();
            cleanup(&f);
        }
    }
    printf("%s pending transfer ownership passed; synthetic pages only\n",argv[1]);return 0;
}
