/* SPDX-License-Identifier: GPL-2.0-or-later. Real pthreads, synthetic scanner
 * protocol frames, independent page leases. No USB, GUI or user-file access. */
#include "twain_core.h"
#include "twain_publication.h"
#include "scanner_acquire.h"
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static const struct tw_identity app={.id=42},identity={.id=77};
struct record {struct tw_page page;struct tw_palette palette;unsigned char *pixels;unsigned retired;};
struct fixture {
    struct tw_source source,snapshot;
    struct {unsigned char before[16];struct tw_page_slot slots[1];unsigned char after[16];} storage;
    struct tp_channel channel;struct tp_slot ready[4];struct record records[4];
    pthread_mutex_t mutex,queue_mutex,release_mutex;pthread_cond_t changed;pthread_t worker;
    unsigned pixel,method,count,chunk,paused,grant,cancel,done,joined,created,module,produced;
    unsigned attempts,releases,finished,jobs,notifications,closed,writes,ui_completed,ui_closed;
    unsigned fail_release,guard_fail,timeout_cancel,corrupt,collect_bad,ui,all_queued,force_error,memory_cancel,observations,ui_cancel,join_race;
    uint16_t result;
    struct ac_state scan;unsigned char frame[150000],raw[150000],pixels[150000],wire[600000];
    uint32_t wire_bytes,offset;
};
static uint16_t call(struct fixture *f,uint32_t dg,uint16_t dat,uint16_t msg,void *data) {
    return tw_source_entry(&f->source,&app,dg,dat,msg,data);
}
static void no_reentry(struct fixture *f) {
    assert(f->source.callback_busy);uint16_t condition=f->source.condition;
    assert(call(f,1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==TWC_FAILURE && f->source.condition==condition);
}
static int lock_queue(void *ctx) {struct fixture *f=ctx;return f->guard_fail?-1:pthread_mutex_lock(&f->queue_mutex);}
static void unlock_queue(void *ctx) {struct fixture *f=ctx;assert(!pthread_mutex_unlock(&f->queue_mutex));}
static void changed(struct fixture *f) {
    assert(!pthread_mutex_lock(&f->mutex));assert(!pthread_cond_broadcast(&f->changed));assert(!pthread_mutex_unlock(&f->mutex));
}
static struct timespec deadline(void) {struct timespec t;assert(!clock_gettime(CLOCK_REALTIME,&t));t.tv_sec+=3;return t;}
static void await(struct fixture *f,unsigned checkpoint,int done) {
    struct timespec t=deadline();assert(!pthread_mutex_lock(&f->mutex));
    while(done?!f->done:f->paused<checkpoint)assert(!pthread_cond_timedwait(&f->changed,&f->mutex,&t));
    assert(!pthread_mutex_unlock(&f->mutex));
}
static void grant(struct fixture *f,unsigned checkpoint) {
    assert(!pthread_mutex_lock(&f->mutex));f->grant=checkpoint;assert(!pthread_cond_broadcast(&f->changed));assert(!pthread_mutex_unlock(&f->mutex));
}
static int release(void *ctx,const struct tw_page *p) {
    struct fixture *f=ctx;no_reentry(f);
    uintptr_t a=(uintptr_t)f->records,b=(uintptr_t)p->lease;assert(b>=a && b-a<sizeof(f->records) && !((b-a)%sizeof(*f->records)));
    unsigned i=(unsigned)((b-a)/sizeof(*f->records));struct record *r=&f->records[i];
    assert(!pthread_mutex_lock(&f->release_mutex));assert(!r->retired && p->data==r->pixels && f->module);
    f->attempts++;if(f->fail_release==i+1) {assert(!pthread_mutex_unlock(&f->release_mutex));return -1;}
    r->retired=1;free(r->pixels);r->pixels=NULL;f->releases++;assert(!pthread_mutex_unlock(&f->release_mutex));return 0;
}
static uint16_t unused_acquire(void *ctx,struct tw_page *p) {(void)ctx;(void)p;assert(0);return TWC_CC_NODS;}
static void *allocate(void *ctx,uint32_t n) {(void)ctx;return malloc(n);}
static void *lock(void *ctx,void *p) {(void)ctx;return p;}
static void unlock(void *ctx,void *p) {(void)ctx;assert(p);}
static void free_handle(void *ctx,void *p) {(void)ctx;free(p);}
static uint16_t notify(void *ctx,const struct tw_identity *s,const struct tw_identity *a,uint16_t msg) {
    struct fixture *f=ctx;assert(s->id==77 && a->id==42 && !f->source.acquiring);
    if(msg==0x101)f->notifications++;else {assert(msg==0x102);f->closed++;}return 0;
}
static void put(unsigned char *p,uint32_t v) {p[0]=(unsigned char)(v>>24);p[1]=(unsigned char)(v>>16);p[2]=(unsigned char)(v>>8);p[3]=(unsigned char)v;}
static uint32_t get(const unsigned char *p) {return (uint32_t)p[0]<<24|(uint32_t)p[1]<<16|(uint32_t)p[2]<<8|p[3];}
static void append(struct fixture *f,unsigned op,const unsigned char *data,uint32_t bytes) {
    assert(f->wire_bytes+32+bytes<=sizeof(f->wire));unsigned char *p=f->wire+f->wire_bytes;memset(p,0,32);
    put(p,AC_MAGIC);put(p+4,op);put(p+20,bytes);if(bytes)memcpy(p+32,data,bytes);f->wire_bytes+=32+bytes;
}
static void make_wire(struct fixture *f) {
    unsigned char settings[100]={0};put(settings+88,1500);put(settings+92,850);append(f,6,settings,100);
    put(settings+12,150);put(settings+60,f->pixel==2?10:6);put(settings+72,100);put(settings+76,100);put(settings+96,f->pixel==2);
    append(f,0,NULL,0);append(f,7,NULL,0);append(f,2,NULL,0);append(f,9,settings,100);
    for(unsigned i=0;i<f->count;i++) {
        append(f,10,NULL,0);append(f,11,NULL,0);
        uint32_t width=3+i,stride=width+1,rows=5000+i*31,components=f->pixel==2?3:1,bytes=24+stride*rows*components;
        unsigned char *p=calloc(1,bytes);assert(p);put(p,f->pixel==2?10:6);put(p+12,1);put(p+16,width);put(p+20,stride);
        for(unsigned j=24;j<bytes;j++)p[j]=(unsigned char)(i*43+j*17);
        append(f,5,p,bytes);free(p);append(f,14,NULL,0);append(f,13,NULL,0);
    }
    append(f,12,NULL,0);append(f,1,NULL,0);
}
static int receive_page(void *ctx,const struct ac_page *p) {
    struct fixture *f=ctx;unsigned i=p->index;assert(i<f->count && p->rows && p->pixel_bytes);
    struct record *r=&f->records[i];unsigned logical=f->pixel==0?(p->width+7)/8:p->width*(f->pixel==2?3u:1u),stride=(logical+3)&~3u;
    r->pixels=calloc(stride,p->rows);assert(r->pixels);
    for(unsigned y=0;y<p->rows;y++) {
        if(f->pixel==0)for(unsigned x=0;x<p->width;x++) {if(p->pixels[y*p->width+x]>=128)r->pixels[y*stride+x/8]|=(unsigned char)(128u>>(x%8));}
        else memcpy(r->pixels+y*stride,p->pixels+y*logical,logical);
    }
    r->page=(struct tw_page){r->pixels,r,stride*p->rows,p->width,p->rows,stride,150,150,(uint16_t)f->pixel};
    r->palette.count=256;for(unsigned j=0;j<256;j++)for(unsigned k=0;k<4;k++)r->palette.colors[j][k]=(unsigned char)(i*51+j+k*27);
    struct tw_palette local=r->palette;assert(!tp_publish(&f->channel,&r->page,f->pixel==3?&local:NULL));memset(&local,0,sizeof(local));
    assert(!pthread_mutex_lock(&f->mutex));f->produced++;assert(!pthread_cond_broadcast(&f->changed));assert(!pthread_mutex_unlock(&f->mutex));return AC_PAGE_ACCEPT;
}
static void receive_event(void *ctx,uint32_t op,uint32_t state) {
    struct fixture *f=ctx;(void)state;
    if(op==24 || op==12) {assert(!tp_state(&f->channel,op==24,op==12));changed(f);}
    if(op==24) {
        assert(!pthread_mutex_lock(&f->mutex));f->paused=f->produced;assert(!pthread_cond_broadcast(&f->changed));
        while(!f->cancel && f->grant<f->paused && (!f->all_queued || f->paused==f->count))assert(!pthread_cond_wait(&f->changed,&f->mutex));
        assert(!pthread_mutex_unlock(&f->mutex));
    }
}
static void *worker(void *ctx) {
    struct fixture *f=ctx;struct ac_config config={150,f->pixel==2?AC_BRG8:AC_GRAY8,0,0,100,100,0,0,30000,30000,180000};
    struct ac_storage storage={f->frame,f->raw,f->pixels,sizeof(f->frame),sizeof(f->raw),sizeof(f->pixels)};
    struct ac_receiver receiver={f,receive_page,receive_event,4,1000,UINT64_C(1)<<32};assert(ac_begin_stream(&f->scan,&config,&storage,&receiver,0)==AC_WRITE);
    make_wire(f);unsigned cancelled=0;uint32_t frame_end=0;
    while(ac_action(&f->scan)==AC_WRITE || ac_action(&f->scan)==AC_READ) {
        assert(!pthread_mutex_lock(&f->mutex));unsigned stop=f->cancel || (f->force_error && f->paused);assert(!pthread_mutex_unlock(&f->mutex));
        if(stop && !cancelled) {
            assert(!frame_end || f->offset==frame_end);cancelled=1;assert(ac_cancel(&f->scan,0)!=AC_ARGUMENT);
            f->wire_bytes=f->offset;append(f,3,NULL,0);append(f,1,NULL,0);frame_end=f->offset;
        }
        if(ac_action(&f->scan)==AC_WRITE) {
            const unsigned char *p;uint32_t n;assert(ac_next_write(&f->scan,&p,&n)==AC_WRITE && p);assert(ac_write_result(&f->scan,1,n,0)!=AC_ARGUMENT);
        } else {
            assert(f->offset<f->wire_bytes);if(f->offset==frame_end)frame_end=f->offset+32+get(f->wire+f->offset+20);
            uint32_t n=frame_end-f->offset,used=0;if(n>f->chunk)n=f->chunk;
            assert(ac_feed(&f->scan,f->wire+f->offset,n,&used,0)!=AC_ARGUMENT && used && used<=n);f->offset+=used;
        }
    }
    assert(ac_action(&f->scan)==(cancelled?AC_CANCELLED:AC_DONE) && !f->scan.ownership && !f->scan.job_possible);
    if(cancelled)assert(!tp_state(&f->channel,0,0));
    assert(!pthread_mutex_lock(&f->mutex));f->result=f->force_error?TWC_CC_NODS:cancelled?TWC_ACQUIRE_CANCEL:0;f->done=1;
    assert(!pthread_cond_broadcast(&f->changed));assert(!pthread_mutex_unlock(&f->mutex));return NULL;
}
static uint16_t start(void *ctx,const struct tw_source *s,void *parent) {
    struct fixture *f=ctx;(void)parent;assert(!f->created && s->stream_active && s->acquiring && s->async_pending && !s->held);
    f->snapshot=*s;f->snapshot.state=4;f->module=1;f->jobs++;struct tp_guard guard={f,lock_queue,unlock_queue};
    assert(!tp_initialize(&f->channel,f->ready,4,&guard,s->owner,s->session_generation,s->async_generation,release,f));
    f->created=1;assert(!pthread_create(&f->worker,NULL,worker,f));return 0;
}
static uint16_t collect(void *ctx,int mode,const struct tw_source **out) {
    struct fixture *f=ctx;no_reentry(f);assert(f->created && !f->joined);*out=NULL;
    assert(!pthread_mutex_lock(&f->mutex));
    if(mode==1) {f->cancel=1;assert(!pthread_cond_broadcast(&f->changed));if(f->timeout_cancel) {f->timeout_cancel=0;assert(!pthread_mutex_unlock(&f->mutex));return TWC_ASYNC_PENDING;}}
    if(!mode && !f->done) {assert(!pthread_mutex_unlock(&f->mutex));return TWC_ASYNC_PENDING;}
    struct timespec t=deadline();while(!f->done)assert(!pthread_cond_timedwait(&f->changed,&f->mutex,&t));
    assert(!pthread_mutex_unlock(&f->mutex));assert(!pthread_join(f->worker,NULL));f->joined=1;*out=&f->snapshot;
    if(f->collect_bad)f->snapshot.page.lease=f;
    return f->result;
}
static uint16_t finish(void *ctx) {
    struct fixture *f=ctx;no_reentry(f);if(!f->module)return 0;
    assert(f->joined && !f->source.held && !f->source.pending_count && !f->source.stream_update.has_page);int idle=0;
    assert(!tp_idle(&f->channel,&idle) && idle && f->releases==f->produced);f->module=0;f->finished++;return 0;
}
static uint16_t receipt(void *ctx,int mode,uint32_t room,uint32_t after,struct tw_stream_update *out) {
    struct fixture *f=ctx;no_reentry(f);assert(mode==0 || mode==2);struct timespec t=deadline();
    assert(!pthread_mutex_lock(&f->mutex));uint16_t cc;
    for(;;) {
        cc=tp_receive(&f->channel,room,out);
        if(cc || !mode || out->has_page || out->revision!=after || out->ended || out->waiting || f->done)break;
        int rc=pthread_cond_timedwait(&f->changed,&f->mutex,&t);if(rc==ETIMEDOUT) {memset(out,0,sizeof(*out));cc=TWC_ASYNC_PENDING;break;}assert(!rc);
    }
    assert(!pthread_mutex_unlock(&f->mutex));
    if(!cc && f->join_race && out->has_page) {grant(f,4);await(f,0,1);}
    if(!cc && f->corrupt) {
        unsigned kind=f->corrupt;f->corrupt=0;
        if(kind==1)out->owner++;
        if(kind==2)out->session++;
        if(kind==3)out->generation++;
        if(kind==4)out->revision=0;
        if(kind==5)out->has_page=2;
        if(kind==6)out->image_sequence++;
        if(kind==7)out->image.page.data=NULL;
        if(kind==8)out->image.page.x_dpi++;
        if(kind==9)out->image.page.lease=f->source.page.lease;
        if(kind==10) {out->revision=f->source.stream_revision;out->more_pages=!f->source.stream_more;}
        if(kind==11)out->cache_valid=2;
        if(kind==12)out->cache_valid=1;
        if(kind==13) {out->cache_valid=1;out->cache_sequence=1;out->palette8[0].count=1;}
        if(kind==14) {out->cache_valid=1;out->cache_sequence=65536;}
    }
    return cc;
}
static uint16_t discard(void *ctx) {struct fixture *f=ctx;no_reentry(f);assert(f->joined);return tp_discard(&f->channel);}
static uint16_t prepare(void *ctx,const char *name,uint16_t *out) {(void)ctx;(void)name;out[0]='x';out[1]=0;return 0;}
static uint16_t temporary(void *ctx,uint16_t *out) {return prepare(ctx,"",out);}
static uint16_t write_page(void *ctx,const uint16_t *path,const struct tw_page *p) {
    struct fixture *f=ctx;assert(path[0]=='x');unsigned i=(unsigned)((struct record *)p->lease-f->records);assert(i<f->count && !memcmp(p->data,f->records[i].pixels,p->bytes));
    const struct tw_palette *pal=tw_source_page_palette(&f->source,p);if(f->pixel==3)assert(pal && !memcmp(pal,&f->records[i].palette,sizeof(*pal)));f->writes++;return 0;
}
static uint16_t ui_open(void *ctx,struct tw_source *s,void *parent) {(void)parent;struct fixture *f=ctx;assert(s==&f->source);no_reentry(f);return 0;}
static uint16_t ui_command(void *ctx,struct tw_source *s,uint16_t cmd) {(void)ctx;return tw_source_settings_scan(s,cmd,NULL);}
static uint16_t ui_complete(void *ctx,struct tw_source *s,uint16_t job,uint16_t cc) {
    struct fixture *f=ctx;assert(s==&f->source && job==TWC_SETTINGS_ACCEPT && s->held);
    if(cc)assert(cc==TWC_ACQUIRE_CANCEL && f->ui_cancel && f->joined && s->settings_cancelled);
    else assert(s->async_pending && !f->joined);
    no_reentry(f);f->ui_completed++;return 0;
}
static uint16_t ui_close(void *ctx) {struct fixture *f=ctx;no_reentry(f);assert(!f->module && !f->source.held);f->ui_closed++;return 0;}
static int memory_cancelled(void *ctx) {struct fixture *f=ctx;return f->memory_cancel && ++f->observations==3;}
static struct fixture *setup(unsigned pixel,unsigned method,unsigned count,unsigned chunk,int ui) {
    struct fixture *f=calloc(1,sizeof(*f));assert(f);f->pixel=pixel;f->method=method;f->count=count;f->chunk=chunk;f->ui=(unsigned)ui;
    assert(!pthread_mutex_init(&f->mutex,NULL) && !pthread_mutex_init(&f->queue_mutex,NULL) && !pthread_mutex_init(&f->release_mutex,NULL) && !pthread_cond_init(&f->changed,NULL));
    struct tw_backend b={f,unused_acquire,release,NULL,allocate,lock,unlock,free_handle};tw_source_initialize(&f->source,&b,(struct tw_profile){(uint16_t)pixel,150,150});
    struct tw_memory_control control={f,memory_cancelled,NULL};assert(tw_source_enable_memory_control(&f->source,&control));
    struct tw_event_backend e={f,notify,NULL,NULL};struct tw_async_backend a={f,start,collect,finish};struct tw_stream_backend stream={f,receipt,discard};
    assert(!tw_source_enable_stream(&f->source,&stream));assert(tw_source_enable_events(&f->source,&e) && tw_source_enable_scan_settings(&f->source));
    assert(tw_source_enable_async(&f->source,&a));assert(!tw_source_enable_stream(&f->source,&stream));memset(&f->storage,0xa5,sizeof(f->storage));
    assert(tw_source_enable_page_queue(&f->source,f->storage.slots,1) && tw_source_enable_stream(&f->source,&stream) && !tw_source_enable_stream(&f->source,&stream));
    struct tw_file_backend file={f,prepare,temporary,write_page};if(method==1)assert(tw_source_enable_file_transfer(&f->source,&file));
    if(ui) {struct tw_window_backend w={f,ui_close};struct tw_settings_backend settings={f,ui_open,ui_command,ui_complete};assert(tw_source_enable_windows(&f->source,&w) && tw_source_enable_settings(&f->source,&settings));}
    assert(!call(f,1,TWC_IDENTITY,TWC_OPENDS,(void *)&identity));f->source.profile=(struct tw_profile){(uint16_t)pixel,150,150};f->source.xfer_mech=(uint16_t)method;
    if(method==1) {struct tw_setup_file file_setup={.name="synthetic.bmp",.format=2};assert(!call(f,1,TWC_SETUP_FILE,TWC_SET,&file_setup));}
    return f;
}
static void enable(struct fixture *f) {
    struct tw_ui ui={(uint16_t)f->ui,1,NULL};assert(!call(f,1,TWC_UI,TWC_ENABLEDS,&ui) && !ui.modal_ui);
    if(f->ui)assert(!tw_source_settings_scan(&f->source,TWC_SETTINGS_ACCEPT,NULL));
    assert(f->source.async_pending && f->module && !f->source.acquiring);
}
static void pending(struct fixture *f,uint16_t msg,uint16_t expected,uint16_t rc) {
    unsigned char raw[38];memset(raw,0xa5,sizeof(raw));struct tw_pending *p=(void *)(raw+16);p->count=0x4242;
    uint16_t got=call(f,1,TWC_PENDING,msg,p);
    if(got!=rc || p->count!=(rc?0x4242:expected))fprintf(stderr,"pending msg=%u format=%u method=%u ui=%u queue=%u pause=%u got=%u/%u expected=%u/%u state=%u cc=%u more=%u end=%u owned=%u+%u+%u joined=%u\n",msg,f->pixel,f->method,f->ui,f->all_queued,f->paused,got,p->count,rc,expected,f->source.state,f->source.condition,f->source.stream_more,f->source.stream_ended,f->source.held,f->source.pending_count,f->source.stream_waiting,f->joined);
    assert(got==rc && p->count==(rc?0x4242:expected));
    for(unsigned i=0;i<sizeof(raw);i++)if(i<16 || i>=18)assert(raw[i]==0xa5);
}
static void wake(struct fixture *f) {
    struct {void *window;uint32_t message;uintptr_t w;intptr_t l;} m={NULL,0x108a,f->source.session_generation,(intptr_t)f->source.async_generation};
    struct tw_event event={&m,0xa55a};assert(call(f,1,TWC_EVENT,TWC_PROCESSEVENT,&event)==TWC_NOTDSEVENT && event.message==0xa55a);
}
static void transfer(struct fixture *f,unsigned index) {
    struct tw_image_info info;assert(!call(f,2,TWC_IMAGE_INFO,TWC_GET,&info));struct record *r=&f->records[index];
    assert(info.width==(int32_t)r->page.width && info.height==(int32_t)r->page.height && f->source.page.lease==r && !r->retired);
    if(f->pixel==3)assert(!memcmp(&f->source.palette,&r->palette,sizeof(r->palette)));
    if(f->method==0) {
        void *dib=NULL;assert(call(f,2,TWC_IMAGE_NATIVE,TWC_GET,&dib)==TWC_XFERDONE && dib);
        if(f->pixel==3)for(unsigned j=0;j<256;j++)assert(!memcmp((unsigned char *)dib+40+j*4,r->palette.colors[j],3));
        uint32_t offset=40+(f->pixel==0?8:f->pixel==1 || f->pixel==3?1024:0),stride=(r->page.width*(f->pixel==2?3u:1u)+3)&~3u;
        if(f->pixel==0)stride=r->page.stride;
        unsigned logical=f->pixel==0?r->page.stride:r->page.width*(f->pixel==2?3u:1u);
        for(unsigned y=0;y<r->page.height;y++) {
            const unsigned char *d=(unsigned char *)dib+offset+(r->page.height-1-y)*stride,*p=r->pixels+y*r->page.stride;
            if(f->pixel==2)for(unsigned x=0;x<r->page.width;x++)assert(d[3*x]==p[3*x+2] && d[3*x+1]==p[3*x+1] && d[3*x+2]==p[3*x]);
            else assert(!memcmp(d,p,logical));
        }
        free(dib);
    } else if(f->method==1)assert(call(f,2,TWC_IMAGE_FILE,TWC_GET,NULL)==TWC_XFERDONE);
    else {
        unsigned char out[16416];uint32_t row=0;uint16_t rc;
        do {
            memset(out,0xa5,sizeof(out));struct tw_image_memory x={0};x.memory=(struct tw_memory){9,16384,out+16};rc=call(f,2,TWC_IMAGE_MEMORY,TWC_GET,&x);
            assert(rc==0 || rc==TWC_XFERDONE);assert(x.y_offset==row && x.rows && x.bytes_written==x.rows*x.bytes_per_row);
            unsigned logical=f->pixel==0?r->page.stride:r->page.width*(f->pixel==2?3u:1u);
            for(unsigned y=0;y<x.rows;y++)assert(!memcmp(out+16+y*x.bytes_per_row,r->pixels+(row+y)*r->page.stride,logical));
            for(unsigned i=0;i<16;i++)assert(out[i]==0xa5 && out[16400+i]==0xa5);
            row+=x.rows;
        } while(rc!=TWC_XFERDONE);
        assert(row==r->page.height);
    }
    assert(f->source.state==7 && f->source.done && !r->retired && f->module);
}
static void cleanup(struct fixture *f) {
    if(!f->source.uncertain) {
        assert(!call(f,1,TWC_IDENTITY,TWC_CLOSEDS,NULL) && f->joined && !f->module && f->finished==f->jobs && f->releases==f->produced);
        if(f->ui)assert(f->ui_completed==1+f->ui_cancel && f->ui_closed==1);
    } else {
        unsigned attempts=f->attempts;assert(call(f,1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==TWC_FAILURE && attempts==f->attempts && !f->finished && f->module);
        if(!f->joined) {assert(!pthread_mutex_lock(&f->mutex));f->grant=4;assert(!pthread_cond_broadcast(&f->changed));assert(!pthread_mutex_unlock(&f->mutex));assert(!pthread_join(f->worker,NULL));}
    }
    for(unsigned i=0;i<16;i++)assert(f->storage.before[i]==0xa5 && f->storage.after[i]==0xa5);
    for(unsigned i=0;i<4;i++)free(f->records[i].pixels);
    assert(!pthread_mutex_destroy(&f->mutex) && !pthread_mutex_destroy(&f->queue_mutex) && !pthread_mutex_destroy(&f->release_mutex) && !pthread_cond_destroy(&f->changed));free(f);
}
static void matrix(void) {
    unsigned flows=0;
    for(unsigned pixel=0;pixel<4;pixel++)for(unsigned method=0;method<3;method++)for(unsigned schedule=0;schedule<4;schedule++) {
        struct fixture *f=setup(pixel,method,3,schedule&1?65536:13,schedule==3);f->all_queued=schedule==1 || schedule==2;enable(f);
        if(f->all_queued)await(f,3,0);else await(f,1,0);
        if(schedule==2) {grant(f,3);await(f,0,1);}
        pending(f,TWC_GET,f->ui?1:65535,0);wake(f);wake(f);assert(f->notifications==1);
        for(unsigned i=0;i<3;i++) {
            if(!f->all_queued && i)await(f,i+1,0);
            transfer(f,i);
            if(schedule!=2)assert(f->source.async_pending && !f->joined && !f->finished);
            if(i==2 && schedule!=2) {grant(f,3);await(f,0,1);}
            pending(f,TWC_ENDXFER,(uint16_t)(i==2?0:schedule==2?2-i:65535),0);
            if(i<2 && !f->all_queued)grant(f,i+1);
        }
        assert(f->closed==1 && f->releases==3 && f->joined && !f->module);cleanup(f);flows++;
    }
    assert(flows==48);puts("48 live TWAIN flows passed; raw frames, real pthreads, four formats, three transfers");
}
static void failure(const char *mode) {
    struct fixture *f=setup(1,2,3,13,0);
    if(!strcmp(mode,"discard-fail") || !strcmp(mode,"duplicate") || !strcmp(mode,"snapshot"))f->all_queued=1;
    enable(f);await(f,f->all_queued?3:1,0);
    if(!strncmp(mode,"metadata-",9) && strcmp(mode,"metadata-10"))f->corrupt=(unsigned)atoi(mode+9);
    if(!strcmp(mode,"invalid-page"))f->corrupt=8;
    if(!strcmp(mode,"guard-fail"))f->guard_fail=1;
    struct tw_image_info info;uint16_t info_rc=call(f,2,TWC_IMAGE_INFO,TWC_GET,&info);
    if(!strcmp(mode,"metadata-10")) {assert(!info_rc);f->corrupt=10;info_rc=call(f,2,TWC_IMAGE_INFO,TWC_GET,&info);}
    if(!strncmp(mode,"metadata-",9) || !strcmp(mode,"guard-fail")) {
        assert(info_rc==TWC_FAILURE && f->source.uncertain && !f->attempts);f->guard_fail=0;
    } else if(!strcmp(mode,"invalid-page")) {
        assert(info_rc==TWC_FAILURE && !f->source.uncertain && f->releases==1 && !f->source.held);
    } else {
        assert(!info_rc && f->source.held);
        if(!strcmp(mode,"release-fail")) {
            transfer(f,0);f->fail_release=1;pending(f,TWC_ENDXFER,0,TWC_FAILURE);assert(f->source.uncertain && f->attempts==1 && !f->joined);
        } else if(!strcmp(mode,"discard-fail")) {
            f->fail_release=3;assert(call(f,1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==TWC_FAILURE && f->source.uncertain && f->joined && f->attempts==1);
        } else if(!strcmp(mode,"duplicate")) {
            f->corrupt=9;assert(call(f,2,TWC_IMAGE_INFO,TWC_GET,&info)==TWC_FAILURE && f->source.uncertain && !f->attempts);
        } else if(!strcmp(mode,"snapshot")) {
            f->collect_bad=1;grant(f,3);await(f,0,1);assert(call(f,2,TWC_IMAGE_INFO,TWC_GET,&info)==TWC_FAILURE && f->source.uncertain && f->joined);
        } else if(!strcmp(mode,"timeout")) {
            f->timeout_cancel=1;pending(f,TWC_RESET,0,TWC_FAILURE);assert(!f->source.uncertain && f->source.async_pending && f->source.held && !f->finished);
        } else if(!strcmp(mode,"reset"))pending(f,TWC_RESET,0,0);
        else if(!strcmp(mode,"end-before-transfer"))pending(f,TWC_ENDXFER,0,0);
        else if(!strcmp(mode,"disable")) {struct tw_ui ui={0};assert(!call(f,1,TWC_UI,TWC_DISABLEDS,&ui));}
        else assert(!strcmp(mode,"close"));
    }
    cleanup(f);printf("%s live publication ownership passed\n",mode);
}
static void lifecycle(const char *mode) {
    unsigned count=!strcmp(mode,"empty")?0:!strcmp(mode,"join-race") || !strcmp(mode,"repeat")?1:3;
    struct fixture *f=setup(1,2,count,13,!strcmp(mode,"ui-cancel"));
    f->force_error=!strcmp(mode,"worker-error");f->join_race=!strcmp(mode,"join-race");enable(f);
    if(!f->count) {
        await(f,0,1);pending(f,TWC_GET,0,0);assert(!f->source.held && f->joined && !f->source.uncertain);
        assert(call(f,2,TWC_IMAGE_MEMORY,TWC_GET,NULL)==TWC_CANCEL);
    } else {
        await(f,1,0);if(f->ui)wake(f);struct tw_image_info info;assert(!call(f,2,TWC_IMAGE_INFO,TWC_GET,&info));
        if(!strcmp(mode,"memory-cancel") || !strcmp(mode,"partial-reset")) {
            f->memory_cancel=!strcmp(mode,"memory-cancel");unsigned char out[16384];struct tw_image_memory x={0};x.memory=(struct tw_memory){9,sizeof(out),out};
            uint16_t rc=call(f,2,TWC_IMAGE_MEMORY,TWC_GET,&x);
            if(f->memory_cancel)assert(rc==TWC_CANCEL && f->joined && !f->source.held && !f->module && f->releases==1);
            else {assert(!rc && x.rows<f->source.page.height && f->source.state==7);pending(f,TWC_RESET,0,0);}
        } else if(!strcmp(mode,"worker-error")) {
            grant(f,1);await(f,0,1);assert(!call(f,2,TWC_IMAGE_INFO,TWC_GET,&info) && f->joined && !f->source.uncertain && f->source.async_error==TWC_CC_NODS);
            transfer(f,0);pending(f,TWC_ENDXFER,0,0);assert(f->releases==1 && !f->module);
        } else if(!strcmp(mode,"join-race")) {
            assert(f->joined && f->source.stream_ended && !f->source.async_error && !f->source.uncertain);
            transfer(f,0);pending(f,TWC_ENDXFER,0,0);assert(f->releases==1 && !f->module);
        } else if(!strcmp(mode,"repeat")) {
            grant(f,1);await(f,0,1);transfer(f,0);pending(f,TWC_ENDXFER,0,0);assert(!call(f,1,TWC_IDENTITY,TWC_CLOSEDS,NULL));
            assert(f->joined && !f->module && f->finished==1 && f->source.state==3 && f->releases==1);
            uint32_t generation=f->source.async_generation,session=f->source.session_generation;
            memset(f->records,0,sizeof(f->records));f->created=f->joined=f->done=f->cancel=f->grant=f->paused=0;
            f->wire_bytes=f->offset=f->produced=f->releases=f->attempts=0;
            assert(!call(f,1,TWC_IDENTITY,TWC_OPENDS,(void *)&identity));f->source.xfer_mech=2;
            enable(f);await(f,1,0);assert(f->source.async_generation>generation && f->source.session_generation>session);
            grant(f,1);await(f,0,1);transfer(f,0);pending(f,TWC_ENDXFER,0,0);assert(f->finished==2 && f->jobs==2);
        } else if(!strcmp(mode,"ui-cancel")) {
            f->ui_cancel=1;assert(!tw_source_settings_cancel(&f->source) && f->joined && f->source.state==5 && !f->source.held && f->closed==1 && !f->module);
        } else {
            assert(!strcmp(mode,"late-end"));
            for(unsigned i=0;i<3;i++) {
                if(i)await(f,i+1,0);
                transfer(f,i);pending(f,TWC_ENDXFER,65535,0);
                assert(!f->source.held && !f->joined && f->source.async_pending && f->module);grant(f,i+1);
            }
            await(f,0,1);pending(f,TWC_GET,0,0);assert(f->joined && f->module && f->releases==3);
            assert(call(f,2,TWC_IMAGE_MEMORY,TWC_GET,NULL)==TWC_CANCEL);pending(f,TWC_ENDXFER,0,0);assert(!f->module);
        }
    }
    cleanup(f);printf("%s live publication lifecycle passed\n",mode);
}
static struct fixture *channel_fixture(void) {
    struct fixture *f=calloc(1,sizeof(*f));assert(f);assert(!pthread_mutex_init(&f->queue_mutex,NULL) && !pthread_mutex_init(&f->release_mutex,NULL));
    struct tp_guard guard={f,lock_queue,unlock_queue};f->source.callback_busy=1;f->module=1;
    assert(tp_initialize(&f->channel,f->ready,0,&guard,42,1,1,release,f)==TWC_CC_BADVALUE);
    assert(tp_initialize(&f->channel,(void *)&f->channel,1,&guard,42,1,1,release,f)==TWC_CC_BADVALUE);
    assert(!tp_initialize(&f->channel,f->ready,2,&guard,42,1,1,release,f));
    for(unsigned i=0;i<4;i++) {
        struct record *r=&f->records[i];r->pixels=malloc(8);assert(r->pixels);memset(r->pixels,(int)i,8);
        r->page=(struct tw_page){r->pixels,r,8,3,2,4,150,150,1};
    }
    return f;
}
static void free_channel_fixture(struct fixture *f) {
    for(unsigned i=0;i<4;i++)free(f->records[i].pixels);
    assert(!pthread_mutex_destroy(&f->queue_mutex) && !pthread_mutex_destroy(&f->release_mutex));free(f);
}
static void channel(void) {
    struct fixture *f=channel_fixture();struct tp_channel *c=&f->channel;struct tw_stream_update u;
    assert(!tp_publish(c,&f->records[0].page,NULL));assert(tp_publish(c,&f->records[0].page,NULL)==TWC_CC_BADVALUE);
    struct tw_page p=f->records[1].page;p.data=f->records[0].pixels+1;assert(tp_publish(c,&p,NULL)==TWC_CC_BADVALUE);
    p=f->records[1].page;p.data=(void *)(UINTPTR_MAX-3);assert(tp_publish(c,&p,NULL)==TWC_CC_BADVALUE);
    p=f->records[1].page;p.data=(void *)f->ready;assert(tp_publish(c,&p,NULL)==TWC_CC_BADVALUE);
    assert(tp_publish(c,&f->ready[0].image.page,NULL)==TWC_CC_BADVALUE);
    assert(!tp_publish(c,&f->records[1].page,NULL) && c->count==2 && c->bytes==16);
    assert(tp_publish(c,&f->records[2].page,NULL)==TWC_CC_LOWMEMORY);
    assert(tp_receive(c,8,(void *)c)==TWC_CC_BADVALUE && c->count==2);
    assert(tp_receive(c,8,(void *)f->ready)==TWC_CC_BADVALUE && c->count==2);
    assert(tp_receive(c,8,(void *)f->records[0].pixels)==TWC_CC_BADVALUE && c->count==2);
    assert(!tp_receive(c,7,&u) && !u.has_page && u.waiting==2 && u.blocked_bytes==8);
    assert(!tp_receive(c,8,&u) && u.has_page && u.image_sequence==1 && u.waiting==1 && u.image.page.lease==&f->records[0]);assert(!release(f,&u.image.page));
    assert(!tp_publish(c,&f->records[2].page,NULL) && c->head==1);
    assert(!tp_state(c,1,0));uint32_t revision=c->revision;assert(!tp_state(c,1,0) && c->revision==revision);
    assert(tp_state(c,1,1)==TWC_CC_BADVALUE && c->revision==revision);
    for(unsigned i=1;i<3;i++) {assert(!tp_receive(c,8,&u) && u.image_sequence==i+1 && u.image.page.lease==&f->records[i]);assert(!release(f,&u.image.page));}
    int idle=0;assert(!tp_idle(c,&idle) && idle && !c->bytes && f->releases==3);
    struct tp_channel before=*c;f->guard_fail=1;assert(tp_receive(c,8,&u)==TWC_ASYNC_UNCERTAIN && !memcmp(&before,c,sizeof(before)));f->guard_fail=0;
    assert(!tp_state(c,0,1) && tp_state(c,0,0)==TWC_CC_SEQERROR && tp_publish(c,&f->records[3].page,NULL)==TWC_CC_SEQERROR);
    revision=c->revision;assert(!tp_discard(c) && !tp_discard(c) && c->revision==revision);free_channel_fixture(f);

    f=channel_fixture();c=&f->channel;assert(!tp_publish(c,&f->records[0].page,NULL) && !tp_publish(c,&f->records[1].page,NULL));f->fail_release=2;
    assert(tp_discard(c)==TWC_ASYNC_UNCERTAIN && c->uncertain && c->count==1 && c->bytes==8 && f->attempts==2 && f->releases==1);
    assert(tp_discard(c)==TWC_ASYNC_UNCERTAIN && f->attempts==2);free_channel_fixture(f);

    f=channel_fixture();c=&f->channel;c->sequence=65535;assert(tp_publish(c,&f->records[0].page,NULL)==TWC_CC_SEQERROR);
    c->sequence=0;c->revision=UINT32_MAX;assert(tp_publish(c,&f->records[0].page,NULL)==TWC_CC_SEQERROR && tp_state(c,1,0)==TWC_CC_SEQERROR);
    assert(!tp_state(c,0,0));free_channel_fixture(f);

    f=channel_fixture();c=&f->channel;free(f->records[0].pixels);f->records[0].pixels=malloc(TWC_MAX_PAGE);assert(f->records[0].pixels);
    p=f->records[0].page;p.data=f->records[0].pixels;p.bytes=TWC_MAX_PAGE;p.stride=16384;p.width=16384;p.height=4096;
    assert(!tp_publish(c,&p,NULL) && tp_publish(c,&f->records[1].page,NULL)==TWC_CC_LOWMEMORY && c->bytes==TWC_MAX_PAGE);
    assert(!tp_discard(c) && f->releases==1);free_channel_fixture(f);
    puts("4 publication channel groups passed; FIFO, alias, budget, ownership, counters, guards");
}
int main(int argc,char **argv) {
    assert(argc==2);
    if(!strcmp(argv[1],"matrix"))matrix();else if(!strcmp(argv[1],"channel"))channel();
    else if(!strcmp(argv[1],"empty") || !strcmp(argv[1],"memory-cancel") || !strcmp(argv[1],"partial-reset") ||
            !strcmp(argv[1],"worker-error") || !strcmp(argv[1],"ui-cancel") || !strcmp(argv[1],"late-end") ||
            !strcmp(argv[1],"join-race") || !strcmp(argv[1],"repeat"))lifecycle(argv[1]);
    else failure(argv[1]);
    return 0;
}
