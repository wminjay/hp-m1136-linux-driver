/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_com.h"
#include "wia_identity.h"
#include <stdatomic.h>
const struct wa_guid wc_iid_unknown={0,0,0,{0xc0,0,0,0,0,0,0,0x46}};
const struct wa_guid wc_iid_factory={1,0,0,{0xc0,0,0,0,0,0,0,0x46}};
const struct wa_guid wc_iid_sti={0x0c9bb460,0x51ac,0x11d0,{0x90,0xea,0,0xaa,0,0x60,0xf8,0x6c}};
const struct wa_guid wc_iid_wia={0xd8cdee14,0x3c6c,0x11d2,{0x9a,0x35,0,0xc0,0x4f,0xa3,0x61,0x45}};
const struct wa_guid wc_clsid=WC_CLASS_INITIALIZER;
struct record {atomic_int_least32_t references;struct wc_backend backend;void *allocation;struct record *next;};
struct factory {struct wc_factory iface;struct record record;};
struct driver {
    struct wc_unknown inner;struct wc_sti sti;struct wc_wia wia;struct record record;
    struct wc_unknown *controller;void *provider;struct wa_state properties;
    atomic_uint_least32_t owner_thread;uint32_t operation;
};
#define WC_DEVICE_BUSY ((int32_t)0x80210006u)
_Static_assert(offsetof(struct driver,sti)==sizeof(void *) && offsetof(struct driver,wia)==2*sizeof(void *),"COM interface prefixes");
_Static_assert(sizeof(struct wc_sti_vtable)==19*sizeof(void *) && sizeof(struct wc_wia_vtable)==20*sizeof(void *),"COM interface slot counts");
static _Atomic(struct record *) retained;
static atomic_uint_least32_t retained_count;
/* Live objects, server locks and quarantined records all pin the module. */
static atomic_uint_least32_t module_holds;
static atomic_uint_least32_t server_locks;
static const struct wc_unknown_vtable inner_vtable;
static const struct wc_factory_vtable factory_vtable;
static const struct wc_sti_vtable sti_vtable;
static const struct wc_wia_vtable wia_vtable;
static void zero(void *p,size_t n) {unsigned char *d=p;for(size_t i=0;i<n;i++)d[i]=0;}
static int same(const struct wa_guid *a,const struct wa_guid *b) {
    const unsigned char *x=(const void *)a,*y=(const void *)b;for(unsigned i=0;i<16;i++)if(x[i]!=y[i])return 0;
    return 1;
}
static void quarantine(struct record *r) {
    struct record *head=atomic_load_explicit(&retained,memory_order_relaxed);
    do {r->next=head;}while(!atomic_compare_exchange_weak_explicit(&retained,&head,r,memory_order_release,memory_order_relaxed));
    (void)atomic_fetch_add_explicit(&retained_count,1,memory_order_seq_cst);
}
uint32_t wc_quarantined(void) {return atomic_load_explicit(&retained_count,memory_order_seq_cst);}
int32_t wc_can_unload(void) {return atomic_load(&module_holds)?1:0;}
static uint32_t add(struct record *r) {return (uint32_t)atomic_fetch_add_explicit(&r->references,1,memory_order_seq_cst)+1u;}
static int drop(struct record *r,uint32_t *remaining) {
    int32_t old=atomic_fetch_sub_explicit(&r->references,1,memory_order_seq_cst);*remaining=(uint32_t)old-1u;return old==1;
}
static struct driver *from_sti(void *p) {return (void *)((unsigned char *)p - offsetof(struct driver,sti));}
static struct driver *from_wia(void *p) {return (void *)((unsigned char *)p - offsetof(struct driver,wia));}
static int32_t WA_CALL inner_query(void *self,const struct wa_guid *iid,void **out) {
    if(!out)return WA_INVALIDARG;
    *out=NULL;if(!self || !iid)return WA_INVALIDARG;
    struct driver *d=self;struct wc_unknown *selected;
    if(same(iid,&wc_iid_unknown))selected=&d->inner;
    else if(same(iid,&wc_iid_sti))selected=(void *)&d->sti;
    else if(same(iid,&wc_iid_wia))selected=(void *)&d->wia;
    else return WC_NOINTERFACE;
    *out=selected;selected->vt->add_ref(selected);return 0;
}
static uint32_t WA_CALL inner_add(void *self) {return add(&((struct driver *)self)->record);}
static uint32_t WA_CALL inner_release(void *self) {
    struct driver *d=self;uint32_t n;if(!drop(&d->record,&n))return n;
    if(d->properties.blocked || d->record.backend.dispose(d->record.backend.context,d->provider)!=0) {quarantine(&d->record);return 0;}
    struct wc_backend b=d->record.backend;if(b.deallocate(b.context,d)!=0)quarantine(&d->record);
    else (void)atomic_fetch_sub(&module_holds,1);
    return 0;
}
static int32_t delegate_query(struct driver *d,const struct wa_guid *iid,void **out) {
    if(!out)return WA_INVALIDARG;
    *out=NULL;if(!iid)return WA_INVALIDARG;
    return d->controller->vt->query(d->controller,iid,out);
}
static int32_t WA_CALL sti_query(void *self,const struct wa_guid *iid,void **out) {return delegate_query(from_sti(self),iid,out);}
static uint32_t WA_CALL sti_add(void *self) {struct driver *d=from_sti(self);return d->controller->vt->add_ref(d->controller);}
static uint32_t WA_CALL sti_release(void *self) {struct driver *d=from_sti(self);return d->controller->vt->release(d->controller);}
static int32_t WA_CALL wia_query(void *self,const struct wa_guid *iid,void **out) {return delegate_query(from_wia(self),iid,out);}
static uint32_t WA_CALL wia_add(void *self) {struct driver *d=from_wia(self);return d->controller->vt->add_ref(d->controller);}
static uint32_t WA_CALL wia_release(void *self) {struct driver *d=from_wia(self);return d->controller->vt->release(d->controller);}
static int32_t invoke_owned(struct driver *d,uint32_t operation,uint32_t count,const uintptr_t *args) {
    if(d->properties.blocked)return WA_UNEXPECTED;
    return d->record.backend.dispatch(d->record.backend.context,d->provider,&d->properties,&d->wia,operation,count,args);
}
static int32_t invoke(struct driver *d,uint32_t operation,uint32_t count,const uintptr_t *args) {
    struct wc_backend *b=&d->record.backend;
    uint_least32_t thread=b->thread_id(b->context),owner=0;
    if(!thread)return WA_UNEXPECTED;
    if(!atomic_compare_exchange_strong_explicit(&d->owner_thread,&owner,thread,memory_order_acquire,memory_order_relaxed)) {
        if(owner!=thread || operation==WC_WIA_ACQUIRE || d->operation==WC_WIA_ACQUIRE)return WC_DEVICE_BUSY;
        return invoke_owned(d,operation,count,args);
    }
    d->operation=operation;
    int32_t hr=invoke_owned(d,operation,count,args);
    atomic_store_explicit(&d->owner_thread,0,memory_order_release);
    return hr;
}
#define P(p) ((uintptr_t)(p))
#define U(n) ((uintptr_t)(uint32_t)(n))
#define STI(op,...) uintptr_t args[]={__VA_ARGS__};return invoke(from_sti(self),op,(uint32_t)(sizeof(args)/sizeof(args[0])),args)
#define WIA(op,...) uintptr_t args[]={__VA_ARGS__};return invoke(from_wia(self),op,(uint32_t)(sizeof(args)/sizeof(args[0])),args)
static int32_t WA_CALL sti_initialize(void *self,void *control,uint32_t version,void *key) {STI(WC_STI_INITIALIZE,P(control),U(version),P(key));}
static int32_t WA_CALL sti_capabilities(void *self,void *p) {STI(WC_STI_CAPABILITIES,P(p));}
static int32_t WA_CALL sti_status(void *self,void *p) {STI(WC_STI_STATUS,P(p));}
static int32_t WA_CALL sti_reset(void *self) {return invoke(from_sti(self),WC_STI_RESET,0,NULL);}
static int32_t WA_CALL sti_diagnostic(void *self,void *p) {STI(WC_STI_DIAGNOSTIC,P(p));}
static int32_t WA_CALL sti_escape(void *self,uint32_t code,void *in,uint32_t bytes,void *out,uint32_t capacity,uint32_t *actual) {STI(WC_STI_ESCAPE,U(code),P(in),U(bytes),P(out),U(capacity),P(actual));}
static int32_t WA_CALL sti_error(void *self,uint32_t *p) {STI(WC_STI_LAST_ERROR,P(p));}
static int32_t WA_CALL sti_lock(void *self) {return invoke(from_sti(self),WC_STI_LOCK,0,NULL);}
static int32_t WA_CALL sti_unlock(void *self) {return invoke(from_sti(self),WC_STI_UNLOCK,0,NULL);}
static int32_t WA_CALL sti_read(void *self,void *p,uint32_t *n,void *o) {STI(WC_STI_READ_DATA,P(p),P(n),P(o));}
static int32_t WA_CALL sti_write(void *self,void *p,uint32_t n,void *o) {STI(WC_STI_WRITE_DATA,P(p),U(n),P(o));}
static int32_t WA_CALL sti_read_command(void *self,void *p,uint32_t *n,void *o) {STI(WC_STI_READ_COMMAND,P(p),P(n),P(o));}
static int32_t WA_CALL sti_write_command(void *self,void *p,uint32_t n,void *o) {STI(WC_STI_WRITE_COMMAND,P(p),U(n),P(o));}
static int32_t WA_CALL sti_notification_handle(void *self,void *p) {STI(WC_STI_NOTIFICATION_HANDLE,P(p));}
static int32_t WA_CALL sti_notification_data(void *self,void *p) {STI(WC_STI_NOTIFICATION_DATA,P(p));}
static int32_t WA_CALL sti_error_info(void *self,void *p) {STI(WC_STI_LAST_ERROR_INFO,P(p));}
static int32_t WA_CALL wia_initialize(void *self,void *item,int32_t flags,const uint16_t *id,const uint16_t *name,struct wc_unknown *sti,struct wc_unknown *outer,void **root,struct wc_unknown **inner,int32_t *error) {WIA(WC_WIA_INITIALIZE,P(item),U(flags),P(id),P(name),P(sti),P(outer),P(root),P(inner),P(error));}
static int32_t WA_CALL wia_acquire(void *self,void *item,int32_t flags,void *transfer,int32_t *error) {WIA(WC_WIA_ACQUIRE,P(item),U(flags),P(transfer),P(error));}
static int32_t WA_CALL wia_init_properties(void *self,void *item,int32_t flags,int32_t *error) {WIA(WC_WIA_INIT_PROPERTIES,P(item),U(flags),P(error));}
static int32_t WA_CALL wia_validate(void *self,void *item,int32_t flags,uint32_t count,const struct wa_propspec *props,int32_t *error) {WIA(WC_WIA_VALIDATE,P(item),U(flags),U(count),P(props),P(error));}
static int32_t WA_CALL wia_write_properties(void *self,void *item,int32_t flags,void *transfer,int32_t *error) {WIA(WC_WIA_WRITE_PROPERTIES,P(item),U(flags),P(transfer),P(error));}
static int32_t WA_CALL wia_read_properties(void *self,void *item,int32_t flags,uint32_t count,const struct wa_propspec *props,int32_t *error) {WIA(WC_WIA_READ_PROPERTIES,P(item),U(flags),U(count),P(props),P(error));}
static int32_t WA_CALL wia_lock(void *self,void *item,int32_t flags,int32_t *error) {WIA(WC_WIA_LOCK,P(item),U(flags),P(error));}
static int32_t WA_CALL wia_unlock(void *self,void *item,int32_t flags,int32_t *error) {WIA(WC_WIA_UNLOCK,P(item),U(flags),P(error));}
static int32_t WA_CALL wia_analyze(void *self,void *item,int32_t flags,int32_t *error) {WIA(WC_WIA_ANALYZE,P(item),U(flags),P(error));}
static int32_t WA_CALL wia_error_string(void *self,int32_t flags,int32_t code,uint16_t **text,int32_t *error) {WIA(WC_WIA_ERROR_STRING,U(flags),U(code),P(text),P(error));}
static int32_t WA_CALL wia_command(void *self,void *item,int32_t flags,const struct wa_guid *command,void **out,int32_t *error) {WIA(WC_WIA_COMMAND,P(item),U(flags),P(command),P(out),P(error));}
static int32_t WA_CALL wia_capabilities(void *self,void *item,int32_t flags,int32_t *count,void **out,int32_t *error) {WIA(WC_WIA_CAPABILITIES,P(item),U(flags),P(count),P(out),P(error));}
static int32_t WA_CALL wia_delete(void *self,void *item,int32_t flags,int32_t *error) {WIA(WC_WIA_DELETE,P(item),U(flags),P(error));}
static int32_t WA_CALL wia_free_context(void *self,int32_t flags,void *context,int32_t *error) {WIA(WC_WIA_FREE_CONTEXT,U(flags),P(context),P(error));}
static int32_t WA_CALL wia_formats(void *self,void *item,int32_t flags,int32_t *count,void **out,int32_t *error) {WIA(WC_WIA_FORMATS,P(item),U(flags),P(count),P(out),P(error));}
static int32_t WA_CALL wia_pnp(void *self,const struct wa_guid *event,const uint16_t *device,uint32_t reserved) {WIA(WC_WIA_PNP,P(event),P(device),U(reserved));}
static int32_t WA_CALL wia_uninitialize(void *self,void *item) {WIA(WC_WIA_UNINITIALIZE,P(item));}
static int32_t WA_CALL factory_query(void *self,const struct wa_guid *iid,void **out) {
    if(!out)return WA_INVALIDARG;
    *out=NULL;if(!iid || !self)return WA_INVALIDARG;
    if(!same(iid,&wc_iid_unknown) && !same(iid,&wc_iid_factory))return WC_NOINTERFACE;
    *out=self;add(&((struct factory *)self)->record);return 0;
}
static uint32_t WA_CALL factory_add(void *self) {return add(&((struct factory *)self)->record);}
static uint32_t WA_CALL factory_release(void *self) {
    struct factory *f=self;uint32_t n;if(!drop(&f->record,&n))return n;
    struct wc_backend b=f->record.backend;if(b.deallocate(b.context,f)!=0)quarantine(&f->record);
    else (void)atomic_fetch_sub(&module_holds,1);
    return 0;
}
static void initialize_record(struct record *r,const struct wc_backend *b,void *allocation) {
    atomic_init(&r->references,1);r->backend=*b;r->allocation=allocation;r->next=NULL;
    (void)atomic_fetch_add(&module_holds,1);
}
static int32_t WA_CALL factory_create(void *self,struct wc_unknown *outer,const struct wa_guid *iid,void **out) {
    if(!out)return WA_INVALIDARG;
    *out=NULL;if(!iid)return WA_INVALIDARG;
    if(outer && !same(iid,&wc_iid_unknown))return WC_NO_AGGREGATION;
    struct factory *f=self;struct wc_backend b=f->record.backend;
    struct driver *d=b.allocate(b.context,sizeof(*d));if(!d)return WA_OUTOFMEMORY;
    zero(d,sizeof(*d));atomic_init(&d->owner_thread,0);d->inner.vt=&inner_vtable;d->sti.vt=&sti_vtable;d->wia.vt=&wia_vtable;initialize_record(&d->record,&b,d);d->controller=outer?outer:&d->inner;
    int32_t hr=b.initialize(b.context,&d->provider);
    if(hr<0) {
        if(d->provider || b.deallocate(b.context,d)!=0)quarantine(&d->record);
        else (void)atomic_fetch_sub(&module_holds,1);
        return hr;
    }
    hr=inner_query(&d->inner,iid,out);inner_release(&d->inner);return hr;
}
static int32_t WA_CALL factory_lock(void *self,int32_t lock) {
    (void)self;
    if(lock) {
        (void)atomic_fetch_add(&module_holds,1);
        (void)atomic_fetch_add(&server_locks,1);
        return 0;
    }
    uint_least32_t count=atomic_load(&server_locks);
    do {if(!count)return WA_UNEXPECTED;}
    while(!atomic_compare_exchange_weak(&server_locks,&count,count-1));
    (void)atomic_fetch_sub(&module_holds,1);
    return 0;
}
static const struct wc_unknown_vtable inner_vtable={inner_query,inner_add,inner_release};
static const struct wc_factory_vtable factory_vtable={factory_query,factory_add,factory_release,factory_create,factory_lock};
static const struct wc_sti_vtable sti_vtable={sti_query,sti_add,sti_release,sti_initialize,sti_capabilities,sti_status,sti_reset,sti_diagnostic,sti_escape,sti_error,sti_lock,sti_unlock,sti_read,sti_write,sti_read_command,sti_write_command,sti_notification_handle,sti_notification_data,sti_error_info};
static const struct wc_wia_vtable wia_vtable={wia_query,wia_add,wia_release,wia_initialize,wia_acquire,wia_init_properties,wia_validate,wia_write_properties,wia_read_properties,wia_lock,wia_unlock,wia_analyze,wia_error_string,wia_command,wia_capabilities,wia_delete,wia_free_context,wia_formats,wia_pnp,wia_uninitialize};
int32_t wc_get_class_object(const struct wc_backend *b,const struct wa_guid *clsid,const struct wa_guid *iid,void **out) {
    if(!out)return WA_INVALIDARG;
    *out=NULL;if(!b || !b->allocate || !b->deallocate || !b->initialize || !b->dispose || !b->dispatch || !b->thread_id || !clsid || !iid)return WA_INVALIDARG;
    if(!same(clsid,&wc_clsid))return WC_CLASS_UNAVAILABLE;
    struct factory *f=b->allocate(b->context,sizeof(*f));if(!f)return WA_OUTOFMEMORY;
    zero(f,sizeof(*f));f->iface.vt=&factory_vtable;initialize_record(&f->record,b,f);
    int32_t hr=factory_query(f,iid,out);factory_release(f);return hr;
}
