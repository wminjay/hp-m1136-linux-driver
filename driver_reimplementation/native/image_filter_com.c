/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "image_filter_com.h"
#include "image_filter_identity.h"
#include <stdatomic.h>
const struct ifc_guid ifc_clsid={0xae169625,0x6478,0x4a84,{0xa4,0x25,0x71,0x52,0x16,0x09,0xec,0x5b}};
const struct ifc_guid ifc_scan_clsid=IFC_SCAN_CLASS_INITIALIZER;
const struct ifc_guid ifc_iid_unknown={0,0,0,{0xc0,0,0,0,0,0,0,0x46}};
const struct ifc_guid ifc_iid_factory={1,0,0,{0xc0,0,0,0,0,0,0,0x46}};
const struct ifc_guid ifc_iid_stream={12,0,0,{0xc0,0,0,0,0,0,0,0x46}};
const struct ifc_guid ifc_iid_filter={0xa8a79ffa,0x450b,0x41f1,{0x8f,0x87,0x84,0x9c,0xcd,0x94,0xeb,0xf6}};
const struct ifc_guid ifc_iid_callback={0x27d4eaaf,0x28a6,0x4ca5,{0x9a,0xab,0xe6,0x78,0x16,0x8b,0x95,0x27}};
const struct ifc_guid ifc_iid_properties={0x98b5e8a0,0x29cc,0x491a,{0xaa,0xc0,0xe6,0xdb,0x4f,0xdc,0xce,0xb6}};
const struct ifc_guid ifc_category_file={0xff2b77ca,0xcf84,0x432b,{0xa7,0x35,0x3a,0x13,0x0d,0xde,0x2a,0x88}};
const struct ifc_guid ifc_category_folder={0xc692a446,0x6f5a,0x481d,{0x85,0xbb,0x92,0xe2,0xe8,0x6f,0xd3,0x0a}};
const struct ifc_guid ifc_category_root={0xf193526f,0x59b8,0x4a26,{0x98,0x88,0xe1,0x6e,0x4f,0x97,0xce,0x10}};
const struct ifc_guid ifc_format_bmp={0xb96b3cab,0x0728,0x11d3,{0x9d,0x7b,0,0,0xf8,0x1e,0xf3,0x2e}};
const struct ifc_guid ifc_format_raw={0x6f120719,0xf1a8,0x4e07,{0x9a,0xde,0x9b,0x64,0xc6,0x3a,0x3d,0xcc}};
struct record {
    atomic_uint_least32_t refs;uint32_t busy,blocked,retained;
    struct ifc_services services;struct record *next;
};
struct cache {
    struct imf_stream iface;struct record r;struct imf_stream *app,*buffer;
    struct imf_request request;struct ifc_guid format;struct ifc_job job;uint32_t closed;struct imf_stream *uncertain_clone;
};
struct filter {
    struct ifc_filter iface;struct ifc_callback callback;struct record r;
    void *root;struct ifc_callback *app;struct cache *current;struct ifc_hold hold;
    void *uncertain_item;struct imf_stream *uncertain_stream;uint16_t *names[2];
    struct ifc_job preview_job;uint32_t cancelled;
};
static atomic_int_least32_t modules;
static _Atomic(struct record *) retained;
static const struct imf_stream_vtable cache_vtable;
static const struct ifc_filter_vtable filter_vtable;
static const struct ifc_callback_vtable callback_vtable;
static const struct ifc_factory_vtable factory_vtable;
_Static_assert(offsetof(struct filter,callback)==sizeof(void *),"Filter callback identity offset");
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static int same(const struct ifc_guid *a,const struct ifc_guid *b) {
    const unsigned char *x=(const void *)a,*y=(const void *)b;
    for(unsigned i=0;i<16;i++)if(x[i]!=y[i])return 0;
    return 1;
}
static void own(void *p) {struct ifc_unknown *u=p;u->vt->add_ref(p);}
static void drop(void *p) {if(p) {struct ifc_unknown *u=p;u->vt->release(p);}}
static void init_record(struct record *r,const struct ifc_services *s) {
    atomic_init(&r->refs,1);r->services=*s;atomic_fetch_add(&modules,1);
}
static void quarantine(struct record *r) {
    r->blocked=1;if(r->retained)return;r->retained=1;
    struct record *head=atomic_load_explicit(&retained,memory_order_relaxed);
    do {r->next=head;}while(!atomic_compare_exchange_weak_explicit(&retained,&head,r,memory_order_release,memory_order_relaxed));
}
static uint32_t add(struct record *r) {return atomic_fetch_add(&r->refs,1)+1;}
static int last(struct record *r,uint32_t *n) {*n=atomic_fetch_sub(&r->refs,1)-1;return !*n;}
static int enter(struct record *r) {if(r->busy || r->blocked)return 0;r->busy=1;return 1;}
static int32_t leave(struct record *r,int32_t hr) {r->busy=0;return r->blocked?IMF_UNEXPECTED:hr;}
static void dispose(struct record *r,void *p) {
    struct ifc_services s=r->services;
    if(s.deallocate(s.context,p))quarantine(r);else atomic_fetch_sub(&modules,1);
}
int32_t ifc_can_unload(void) {return atomic_load(&modules)?1:0;}
static struct filter *from_callback(void *p) {return (void *)((unsigned char *)p - offsetof(struct filter,callback));}
static int blocked_category(const struct ifc_guid *g) {
    return same(g,&ifc_category_file)||same(g,&ifc_category_folder)||same(g,&ifc_category_root);
}
static uint32_t IMF_CALL cache_add(struct imf_stream *self) {return add(&((struct cache *)self)->r);}
static void close_cache(struct cache *c) {
    c->closed=1;if(c->job.blocked || c->job.engine.blocked) {quarantine(&c->r);return;}
    struct imf_stream *app=c->app,*buffer=c->buffer;c->app=c->buffer=NULL;
    drop(app);drop(buffer);
}
static uint32_t IMF_CALL cache_release(struct imf_stream *self) {
    struct cache *c=(void *)self;uint32_t n;if(!last(&c->r,&n))return n;
    if(c->r.busy || c->r.blocked) {quarantine(&c->r);return 0;}
    close_cache(c);if(!c->r.blocked)dispose(&c->r,c);return 0;
}
static int32_t IMF_CALL cache_query(struct imf_stream *self,const void *iid,void **out) {
    if(!out)return IFC_POINTER;
    *out=NULL;if(!iid)return IMF_INVALIDARG;
    if(!same(iid,&ifc_iid_unknown) && !same(iid,&ifc_iid_stream))return IFC_NOINTERFACE;
    *out=self;cache_add(self);return 0;
}
static int cache_enter(struct cache *c) {return !c->closed && c->buffer && enter(&c->r);}
static int32_t IMF_CALL cache_read(struct imf_stream *self,void *data,uint32_t n,uint32_t *done) {
    struct cache *c=(void *)self;if(!cache_enter(c))return IMF_UNEXPECTED;
    return leave(&c->r,c->buffer->vt->read(c->buffer,data,n,done));
}
/* The cache budget is an explicit implementation limit. Clone still returns
 * the underlying stream, matching the original, so this is not an RSS bound.
 */
static int32_t IMF_CALL cache_write(struct imf_stream *self,const void *data,uint32_t n,uint32_t *done) {
    struct cache *c=(void *)self;if(!cache_enter(c))return IMF_UNEXPECTED;
    uint64_t position=0;int32_t hr=c->buffer->vt->seek(c->buffer,0,1,&position);
    if(hr>=0) {
        if(position>c->r.services.max_bytes || n>c->r.services.max_bytes-position) {if(done)*done=0;hr=IMF_NOMEM;}
        else hr=c->buffer->vt->write(c->buffer,data,n,done);
    }
    return leave(&c->r,hr);
}
static int32_t IMF_CALL cache_seek(struct imf_stream *self,int64_t move,uint32_t origin,uint64_t *position) {
    struct cache *c=(void *)self;if(!cache_enter(c))return IMF_UNEXPECTED;
    return leave(&c->r,c->buffer->vt->seek(c->buffer,move,origin,position));
}
static int32_t IMF_CALL cache_size(struct imf_stream *self,uint64_t n) {
    struct cache *c=(void *)self;if(!cache_enter(c))return IMF_UNEXPECTED;
    return leave(&c->r,n>c->r.services.max_bytes?IMF_NOMEM:c->buffer->vt->set_size(c->buffer,n));
}
static int32_t IMF_CALL cache_copy(struct imf_stream *self,struct imf_stream *to,uint64_t n,uint64_t *read,uint64_t *written) {
    struct cache *c=(void *)self;if(!cache_enter(c))return IMF_UNEXPECTED;
    return leave(&c->r,c->buffer->vt->copy_to(c->buffer,to,n,read,written));
}
static int32_t IMF_CALL cache_commit(struct imf_stream *self,uint32_t flags) {
    struct cache *c=(void *)self;if(!cache_enter(c))return IMF_UNEXPECTED;
    return leave(&c->r,c->buffer->vt->commit(c->buffer,flags));
}
static int32_t IMF_CALL cache_revert(struct imf_stream *self) {
    struct cache *c=(void *)self;if(!cache_enter(c))return IMF_UNEXPECTED;
    return leave(&c->r,c->buffer->vt->revert(c->buffer));
}
static int32_t IMF_CALL cache_lock(struct imf_stream *self,uint64_t offset,uint64_t n,uint32_t type) {
    struct cache *c=(void *)self;if(!cache_enter(c))return IMF_UNEXPECTED;
    return leave(&c->r,c->buffer->vt->lock_region(c->buffer,offset,n,type));
}
static int32_t IMF_CALL cache_unlock(struct imf_stream *self,uint64_t offset,uint64_t n,uint32_t type) {
    struct cache *c=(void *)self;if(!cache_enter(c))return IMF_UNEXPECTED;
    return leave(&c->r,c->buffer->vt->unlock_region(c->buffer,offset,n,type));
}
static int32_t IMF_CALL cache_stat(struct imf_stream *self,void *stat,uint32_t flags) {
    struct cache *c=(void *)self;if(!cache_enter(c))return IMF_UNEXPECTED;
    return leave(&c->r,c->buffer->vt->stat(c->buffer,stat,flags));
}
static int32_t IMF_CALL cache_clone(struct imf_stream *self,struct imf_stream **out) {
    struct cache *c=(void *)self;if(!out)return IFC_POINTER;*out=NULL;if(!cache_enter(c))return IMF_UNEXPECTED;
    int32_t hr=c->buffer->vt->clone(c->buffer,out);
    if(hr<0 && *out) {c->uncertain_clone=*out;*out=NULL;quarantine(&c->r);}
    return leave(&c->r,hr);
}
static const struct imf_stream_vtable cache_vtable={cache_query,cache_add,cache_release,cache_read,cache_write,cache_seek,cache_size,cache_copy,cache_commit,cache_revert,cache_lock,cache_unlock,cache_stat,cache_clone};
static int32_t IMF_CALL filter_query(void *self,const struct ifc_guid *iid,void **out) {
    if(!out)return IFC_POINTER;
    *out=NULL;if(!iid)return IMF_INVALIDARG;struct filter *f=self;
    if(same(iid,&ifc_iid_unknown)||same(iid,&ifc_iid_filter))*out=&f->iface;
    else if(same(iid,&ifc_iid_callback))*out=&f->callback;
    else return IFC_NOINTERFACE;
    add(&f->r);return 0;
}
static uint32_t IMF_CALL filter_add(void *self) {return add(&((struct filter *)self)->r);}
static uint32_t IMF_CALL filter_release(void *self) {
    struct filter *f=self;uint32_t n;if(!last(&f->r,&n))return n;
    if(f->r.busy || f->r.blocked || f->hold.blocked || f->preview_job.blocked || f->preview_job.engine.blocked) {quarantine(&f->r);return 0;}
    /* Release our unfinished cache reference without processing the page. The
     * caller's stream remains usable; the acquired DLL leaked this reference.
     */
    if(f->current)cache_release(&f->current->iface);
    drop(f->root);drop(f->app);dispose(&f->r,f);return 0;
}
static int32_t IMF_CALL callback_query(void *self,const struct ifc_guid *iid,void **out) {return filter_query(from_callback(self),iid,out);}
static uint32_t IMF_CALL callback_add(void *self) {return filter_add(from_callback(self));}
static uint32_t IMF_CALL callback_release(void *self) {return filter_release(from_callback(self));}
static int32_t IMF_CALL initialize(void *self,void *root,struct ifc_callback *app) {
    struct filter *f=self;if(!enter(&f->r))return IMF_UNEXPECTED;f->cancelled=0;
    int32_t hr=IMF_INVALIDARG;struct ifc_guid category;
    if(root && app) {
        hr=f->r.services.category(f->r.services.context,root,&category);
        if(hr>=0 && blocked_category(&category))hr=IFC_NOTIMPL;
        if(hr>=0) {own(root);own(app);drop(f->root);drop(f->app);f->root=root;f->app=app;}
    }
    return leave(&f->r,hr);
}
static int32_t IMF_CALL set_callback(void *self,struct ifc_callback *app) {
    struct filter *f=self;if(!enter(&f->r))return IMF_UNEXPECTED;
    if(app)own(app);
    struct ifc_callback *old=f->app;f->app=app;drop(old);return leave(&f->r,0);
}
static int32_t read_long(struct filter *f,void *item,uint32_t id,int32_t *out) {
    int32_t hr=f->r.services.read_long(f->r.services.context,&f->hold,item,id,out);
    if(f->hold.blocked) {quarantine(&f->r);return IMF_UNEXPECTED;}return hr;
}
static int32_t read_guid(struct filter *f,void *item,uint32_t id,struct ifc_guid *out) {
    int32_t hr=f->r.services.read_guid(f->r.services.context,&f->hold,item,id,out);
    if(f->hold.blocked) {quarantine(&f->r);return IMF_UNEXPECTED;}return hr;
}
static int32_t read_name(struct filter *f,void *item,unsigned at,uint32_t id) {
    int32_t hr=f->r.services.read_string(f->r.services.context,&f->hold,item,id,&f->names[at]);
    if(f->hold.blocked || (hr<0 && f->names[at])) {quarantine(&f->r);return IMF_UNEXPECTED;}
    if(hr>=0 && !f->names[at])hr=IMF_NOMEM;
    return hr;
}
static void free_names(struct filter *f) {
    if(f->r.blocked)return;
    for(unsigned i=0;i<2;i++)if(f->names[i]) {f->r.services.free_string(f->r.services.context,f->names[i]);f->names[i]=NULL;}
}
static int32_t read_tone(struct filter *f,void *item,struct imf_request *r) {
    const uint32_t ids[]={0x180a,0x180b,0x180d,0x1812,0x1813};
    int32_t *out[]={&r->brightness,&r->contrast,&r->rotation,&r->deskew_x,&r->deskew_y};
    int32_t hr=0;for(unsigned i=0;i<5 && hr>=0;i++)hr=read_long(f,item,ids[i],out[i]);return hr;
}
static int32_t IMF_CALL next(void *self,int32_t flags,const uint16_t *name,const uint16_t *full,struct imf_stream **out) {
    struct filter *f=from_callback(self);if(!enter(&f->r))return IMF_UNEXPECTED;
    if(out)*out=NULL;
    if(f->current) {struct cache *old=f->current;f->current=NULL;cache_release(&old->iface);}
    int32_t hr= !out||!name||!full?IMF_INVALIDARG:!f->root||!f->app?IMF_UNEXPECTED:0;
    struct imf_stream *app=NULL;void *item=NULL;struct ifc_guid category,format;struct imf_request request={0};
    struct ifc_services *s=&f->r.services;request.max_output_bytes=s->max_bytes;
    if(hr>=0) {
        hr=f->app->vt->next(f->app,flags,name,full,&app);
        if((hr<0 || hr==1 || hr==IFC_SKIP_ITEM) && app) {f->uncertain_stream=app;quarantine(&f->r);}
        if(hr==1 || hr==IFC_SKIP_ITEM)return leave(&f->r,hr);
        if(hr>=0 && !app)hr=IMF_UNEXPECTED;
        if(hr<0 && app)app=NULL; /* retained in uncertain_stream */
    }
    if(hr>=0) {
        hr=s->find(s->context,f->root,full,&item);
        if(hr<0 && item) {f->uncertain_item=item;item=NULL;quarantine(&f->r);}
        if(hr>=0 && !item)hr=IMF_UNEXPECTED;
    }
    if(hr>=0)hr=read_guid(f,item,0x101d,&category);
    if(hr>=0)hr=read_guid(f,item,0x100a,&format);
    int bypass=hr>=0 && (same(&category,&ifc_category_file)||same(&category,&ifc_category_folder));
    if(hr>=0 && !bypass)hr=read_tone(f,item,&request);
    /* Independent flatbed downloads already carry the minidriver's rotation. */
    if(hr>=0 && s->scan_formats && (same(&format,&ifc_format_raw)||same(&format,&ifc_format_bmp)))request.rotation=0;
    int32_t unused;
    const uint32_t ids[]={0x1807,0x1808,0x1008};
    for(unsigned i=0;i<3 && hr>=0 && !bypass;i++)hr=read_long(f,item,ids[i],&unused);
    if(hr>=0) {
        if(bypass) {*out=app;app=NULL;}
        else {
            struct cache *c=s->allocate(s->context,sizeof(*c));
            if(!c)hr=IMF_NOMEM;
            else {
                zero(c,sizeof(*c));c->iface.vt=&cache_vtable;init_record(&c->r,s);c->app=app;app=NULL;c->request=request;c->format=format;
                hr=s->new_stream(s->context,&c->buffer);
                if(hr<0 && c->buffer) {quarantine(&c->r);quarantine(&f->r);}
                if(hr>=0 && !c->buffer)hr=IMF_UNEXPECTED;
                if(hr>=0) {f->current=c;*out=&c->iface;cache_add(*out);}
                else cache_release(&c->iface);
            }
        }
    }
    drop(item);drop(app);return leave(&f->r,hr);
}
static int32_t IMF_CALL message(void *self,int32_t flags,struct ifc_params *params) {
    struct filter *f=from_callback(self);if(!enter(&f->r))return IMF_UNEXPECTED;
    if(!f->app)return leave(&f->r,IMF_UNEXPECTED);
    if(!params)return leave(&f->r,IMF_INVALIDARG);
    enum {END_OF_STREAM=2,END_OF_TRANSFER=3};
    int32_t hr=0;struct cache *c=f->current;
    int end_stream=params->message==END_OF_STREAM,end_transfer=params->message==END_OF_TRANSFER;
    if(c) {
        params->transferred=c->job.written;
        if(end_stream || end_transfer) {
            if(end_stream && !f->cancelled) {
                if(!enter(&c->r))hr=IMF_UNEXPECTED;
                else {
                    struct ifc_services *s=&c->r.services;
                    hr=s->filter(s->context,&c->job,&c->request,&c->format,c->buffer,c->app);
                    if(c->job.blocked || c->job.engine.blocked)quarantine(&c->r);
                    hr=leave(&c->r,hr);params->transferred=c->job.written;
                }
            }
            close_cache(c);
        }
    }
    int32_t callback_hr=f->app->vt->message(f->app,flags,params);if(hr>=0)hr=callback_hr;
    if(c && (end_stream || end_transfer)) {f->current=NULL;cache_release(&c->iface);}
    if(end_transfer)f->cancelled=0;
    else if(hr)f->cancelled=1;
    return leave(&f->r,hr);
}
static int32_t IMF_CALL preview(void *self,int32_t flags,void *item,struct ifc_rect extent,struct imf_stream *input) {
    (void)flags;struct filter *f=self;if(!enter(&f->r))return IMF_UNEXPECTED;
    struct ifc_services *s=&f->r.services;struct imf_request r={0};struct ifc_guid category,format;
    r.max_output_bytes=s->max_bytes;
    int64_t w=(int64_t)extent.right-extent.left,h=(int64_t)extent.bottom-extent.top;
    int32_t hr= !item||!input||!extent.right||!extent.bottom||w<=0||h<=0||w>INT32_MAX||h>INT32_MAX?IMF_INVALIDARG:!f->app?IMF_UNEXPECTED:0;
    if(hr>=0)hr=read_guid(f,item,0x101d,&category);
    if(hr>=0 && blocked_category(&category))hr=IMF_INVALIDARG;
    int32_t limits[4];const uint32_t ids[]={0x1817,0x1815,0x1818,0x1816};
    for(unsigned i=0;i<4 && hr>=0;i++)hr=read_long(f,item,ids[i],&limits[i]);
    if(hr>=0 && (w<limits[0]||w>limits[1]||h<limits[2]||h>limits[3]))hr=IMF_INVALIDARG;
    const uint32_t crop_ids[]={0x1805,0x1806,0x1807,0x1808};int32_t *crop[]={&r.left,&r.top,&r.width,&r.height};
    for(unsigned i=0;i<4 && hr>=0;i++)hr=read_long(f,item,crop_ids[i],crop[i]);
    if(hr>=0)hr=read_name(f,item,0,0x1002);
    if(hr>=0)hr=read_name(f,item,1,0x1003);
    if(hr>=0)hr=read_tone(f,item,&r);
    if(hr>=0)hr=read_guid(f,item,0x100a,&format);
    struct imf_stream *app=NULL;
    if(hr>=0) {
        int64_t left=(int64_t)r.left-extent.left,top=(int64_t)r.top-extent.top;
        if(left<INT32_MIN||left>INT32_MAX||top<INT32_MIN||top>INT32_MAX)hr=IMF_INVALIDARG;
        else {
            r.left=(int32_t)left;r.top=(int32_t)top;
            if(s->preview) {
                zero(&f->preview_job,sizeof(f->preview_job));hr=s->preview(s->context,&f->preview_job,&r,&format,input,f->app,f->names[0],f->names[1]);
                if(f->preview_job.blocked || f->preview_job.engine.blocked)quarantine(&f->r);
                free_names(f);return leave(&f->r,hr);
            }
            hr=f->app->vt->next(f->app,0,f->names[0],f->names[1],&app);
        }
        if((hr<0 || hr==1 || hr==IFC_SKIP_ITEM) && app) {f->uncertain_stream=app;app=NULL;quarantine(&f->r);}
        if(hr==1 || hr==IFC_SKIP_ITEM) {free_names(f);return leave(&f->r,hr);}
        if(hr>=0 && !app)hr=IMF_UNEXPECTED;
    }
    if(hr>=0) {
        zero(&f->preview_job,sizeof(f->preview_job));hr=s->filter(s->context,&f->preview_job,&r,&format,input,app);
        if(f->preview_job.blocked || f->preview_job.engine.blocked)quarantine(&f->r);
    }
    /* The processing job retains its own input/output references on blocking. */
    drop(app);free_names(f);return leave(&f->r,hr);
}
static int32_t IMF_CALL apply(void *self,void *storage) {
    struct filter *f=self;if(!enter(&f->r))return IMF_UNEXPECTED;
    return leave(&f->r,storage?f->r.services.apply(f->r.services.context,storage):IMF_INVALIDARG);
}
static const struct ifc_filter_vtable filter_vtable={{filter_query,filter_add,filter_release},initialize,set_callback,preview,apply};
static const struct ifc_callback_vtable callback_vtable={{callback_query,callback_add,callback_release},message,next};
static uint32_t IMF_CALL factory_add(void *self) {(void)self;atomic_fetch_add(&modules,1);return 2;}
static uint32_t IMF_CALL factory_release(void *self) {(void)self;atomic_fetch_sub(&modules,1);return 1;}
static int32_t IMF_CALL factory_query(void *self,const struct ifc_guid *iid,void **out) {
    if(!out)return IFC_POINTER;
    *out=NULL;if(!iid)return IMF_INVALIDARG;
    if(!same(iid,&ifc_iid_unknown) && !same(iid,&ifc_iid_factory))return IFC_NOINTERFACE;
    *out=self;factory_add(self);return 0;
}
static int32_t IMF_CALL factory_create(void *self,void *outer,const struct ifc_guid *iid,void **out) {
    if(!out)return IFC_POINTER;
    *out=NULL;if(!iid)return IMF_INVALIDARG;if(outer)return IFC_NOAGGREGATION;
    const struct ifc_services *s=((struct ifc_factory *)self)->services;
    if(!s || !s->max_bytes || !s->allocate || !s->deallocate || !s->new_stream || !s->category || !s->find || !s->read_long || !s->read_guid || !s->read_string || !s->free_string || !s->apply || !s->filter)return IMF_INVALIDARG;
    struct filter *f=s->allocate(s->context,sizeof(*f));if(!f)return IMF_NOMEM;
    zero(f,sizeof(*f));f->iface.vt=&filter_vtable;f->callback.vt=&callback_vtable;init_record(&f->r,s);
    int32_t hr=filter_query(f,iid,out);filter_release(f);return hr;
}
static int32_t IMF_CALL factory_lock(void *self,int32_t lock) {(void)self;atomic_fetch_add(&modules,lock?1:-1);return 0;}
static const struct ifc_factory_vtable factory_vtable={{factory_query,factory_add,factory_release},factory_create,factory_lock};
void ifc_factory_initialize(struct ifc_factory *f,const struct ifc_services *s) {f->vt=&factory_vtable;f->services=s;}
int32_t ifc_get_class_object(struct ifc_factory *f,const struct ifc_guid *clsid,const struct ifc_guid *iid,void **out) {
    if(!out)return IFC_POINTER;
    *out=NULL;if(!f||!clsid||!iid)return IMF_INVALIDARG;
    if(!same(clsid,f->services && f->services->scan_formats?&ifc_scan_clsid:&ifc_clsid))return IFC_NOCLASS;
    return factory_query(f,iid,out);
}
