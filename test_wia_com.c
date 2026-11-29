/* SPDX-License-Identifier: GPL-2.0-or-later. COM/service/heap substitutes only. */
#include "wia_com_win32.h"
#include <pthread.h>
#define main tree_fixture_main
#include "test_wia_tree.c"
#undef main
#define main hardware_fixture_main
#include "test_wia_hardware.c"
#undef main
#define main initialization_fixture_main
#include "test_wia_init.c"
#undef main
#define main capabilities_fixture_main
#include "test_wia_capabilities.c"
#undef main
#define main formats_fixture_main
#include "test_wia_formats.c"
#undef main
#define wiasUpdateValidFormat fixture_update_format
#define SysAllocString property_allocate_string
#define SysFreeString property_free_string
#define wiasReadPropStr property_read_string
#define wiasReadPropLong property_read_long
#define wiasGetItemType property_item_type
#define wiasReadPropGuid property_read_guid
#define wiasWriteMultiple property_write_multiple
#define wiasWritePropLong property_write_long
#define main property_fixture_main
#include "test_wia_properties.c"
#undef main
#undef wiasUpdateValidFormat
#undef SysAllocString
#undef SysFreeString
#undef wiasReadPropStr
#undef wiasReadPropLong
#undef wiasGetItemType
#undef wiasReadPropGuid
#undef wiasWriteMultiple
#undef wiasWritePropLong
#include "test_wia_acquire_fixture.c"
#include "test_wia_item_actions_fixture.c"
static int tree_strings,tree_events;
static int initialization_mode;
static int acquisition_mode;
static int item_actions_mode;
uint16_t *SysAllocString(const uint16_t *p) {return initialization_mode?ii_duplicate(&ii,p):tree_strings?tx_duplicate(&tx,p):property_allocate_string(p);}
uint16_t *SysAllocStringLen(const uint16_t *p,uint32_t n) {assert(!p);return tx_string(&tx,n);}
void SysFreeString(uint16_t *p) {if(mx_owned(p))mx_free(p);else if(qf_owned(p))qf_free_string(p);else if(ii_owned(p))ii_free_string(&ii,p);else if(tx_string_owned(p))tx_free_string(&tx,p);else property_free_string(p);}
int32_t wiasReadPropLong(void *item,uint32_t id,int32_t *out,struct wa_property_context *pc,int32_t required) {if(acquisition_mode) {assert(!pc && required==1);return qf_long(item,id,out);}if(initialization_mode) {assert(!pc && required==1);return ii_long(&ii,item,id,out);}return property_read_long(item,id,out,pc,required);}
int32_t wiasWritePropLong(void *item,uint32_t id,int32_t value) {return acquisition_mode?qf_write_long(item,id,value):property_write_long(item,id,value);}
int32_t wiasReadMultiple(void *item,uint32_t n,const struct wa_propspec *p,struct wa_variant *v,struct wa_variant *old) {assert(acquisition_mode && !old);return qf_multiple(item,n,p,v);}
int32_t PropVariantClear(struct wa_variant *v) {return qf_clear(v);}
int32_t wiasGetItemType(void *item,int32_t *out) {return initialization_mode?ii_type(&ii,item,out):property_item_type(item,out);}
int32_t wiasReadPropGuid(void *item,uint32_t id,struct wa_guid *out,struct wa_property_context *pc,int32_t required) {if(item_actions_mode) {assert(id==0x101d && !pc && required==1);return mx_guid(NULL,item,out);}if(acquisition_mode) {assert(!pc && required==1);return qf_guid(item,id,out);}if(initialization_mode) {assert(!pc && required==1);return ii_guid(&ii,item,id,out);}return property_read_guid(item,id,out,pc,required);}
int32_t wiasWriteMultiple(void *item,uint32_t n,const struct wa_propspec *spec,const struct wa_variant *v) {return initialization_mode?ii_values(&ii,item,n,spec,v):property_write_multiple(item,n,spec,v);}
static int32_t wi_vcontext(void *p,void **out) {(void)p;struct wt_item_context *context=NULL;int32_t hr=ii_private(&ii,(void *)10,&context);*out=context;return hr;}
static int32_t wi_vfull(void *p,uint16_t **out) {(void)p;*out=ii_duplicate(&ii,u"dev\\Root\\Flatbed");return *out?0:WA_OUTOFMEMORY;}
static uint32_t wi_vrelease(void *p) {(void)p;assert(ii.item_refs);return --ii.item_refs;}
static uint32_t wi_vadd(void *p) {(void)p;return ++ii.item_refs;}
static const struct wt_item_vtable wi_item_vtable={.add_ref=wi_vadd,.release=wi_vrelease,.context=wi_vcontext,.full_name=wi_vfull};
static struct wt_item wi_driver_item={&wi_item_vtable};
int32_t wiasGetDrvItem(void *item,struct wt_item **out) {if(item_actions_mode) {void *p=NULL;int32_t hr=mx_get(NULL,item,&p);if(hr>=0 && p)mx.refs--;*out=p;return hr;}assert(initialization_mode && item==(void *)10 && out);*out=&wi_driver_item;return 0;}
int DeleteFileW(const uint16_t *name) {assert(item_actions_mode);return mx_delete(NULL,name);}
int32_t wiasGetContextFromName(void *item,int32_t flags,const uint16_t *name,void **out) {assert(initialization_mode && !flags && name);return ii_derived(&ii,item,out);}
int32_t wiasSetItemPropNames(void *item,int32_t n,uint32_t *ids,const uint16_t **names) {assert(initialization_mode);return ii_names(&ii,item,(uint32_t)n,ids,names);}
int32_t wiasSetItemPropAttribs(void *item,int32_t n,const struct wa_propspec *spec,const struct wi_info *info) {assert(initialization_mode);return ii_attributes(&ii,item,(uint32_t)n,spec,info);}
uint32_t CharUpperBuffW(uint16_t *text,uint32_t n) {assert(initialization_mode);ii_upper(&ii,text,n);return n;}
int32_t wiasCreateDrvItem(int32_t flags,const uint16_t *name,const uint16_t *full,struct wc_wia *driver,int32_t bytes,void **context,struct wt_item **out) {
    struct wt_item_context *ctx=NULL;void *item=NULL;int32_t hr=tx_create(&tx,(uint32_t)flags,name,full,driver,(uint32_t)bytes,context?&ctx:NULL,&item);
    if(context)*context=ctx;
    *out=item;return hr;
}
int32_t wiasReadPropStr(void *item,uint32_t id,uint16_t **out,struct wa_property_context *pc,int32_t required) {
    if(item_actions_mode) {assert(!pc && required==1);return mx_event_string(item,id,out);}
    if(acquisition_mode) {assert(!pc && required==1);return qf_string(item,id,out);}
    if(initialization_mode) {assert(!pc && required==1);return ii_string(&ii,item,id,out);}
    if(!tree_events)return property_read_string(item,id,out,pc,required);
    assert(!pc && required==1 && out && !*out && ((id==0x1003 && item==(void *)10) || (id==2 && item==(void *)30)));
    if(++tx.notify_steps==tx.notify_fail)return TX_BAD;
    *out=tx_duplicate(&tx,id==2?tx_id:tx_root);return *out?0:WA_OUTOFMEMORY;
}
int32_t wiasGetRootItem(void *item,void **out) {if(item_actions_mode)return mx_event_root(item,out);assert(tree_events && item==(void *)10 && out);if(++tx.notify_steps==tx.notify_fail)return TX_BAD;*out=(void *)30;return 0;}
int32_t wiasQueueEvent(const uint16_t *id,const struct wa_guid *event,const uint16_t *full) {if(item_actions_mode)return mx_event_queue(id,event,full);assert(tree_events && tx_same(id,"dev") && tx_same(full,"dev\\Root") && !memcmp(event,&wcap_tree_updated,16));tx.queued++;return ++tx.notify_steps==tx.notify_fail?TX_BAD:0;}
static int32_t tree_device_lock(void *device,uint32_t n) {(void)device;assert(n==1000);tx.counts[TX_LOCK]++;return 0;}
static int32_t tree_device_unlock(void *device) {(void)device;tx.counts[TX_UNLOCK]++;return 0;}
static const struct wt_device_vtable tree_device_vt={.lock=tree_device_lock,.unlock=tree_device_unlock};
static struct wc_wia *expected_wia;
static uint32_t hardware_error;
int32_t RegOpenKeyExW(void *key,const uint16_t *sub,uint32_t flags,uint32_t access,void **out) {assert(hh_text(sub,u"DeviceData") && !flags && access==0x20019);return hh_open_key(&hh,key,out);}
int32_t RegQueryValueExW(void *key,const uint16_t *name,uint32_t *reserved,uint32_t *type,void *data,uint32_t *bytes) {assert(!reserved);return hh_query(&hh,key,name,type,data,bytes);}
int32_t RegCloseKey(void *key) {return hh_close_key(&hh,key);}
uint32_t GetWindowsDirectoryW(uint16_t *text,uint32_t n) {return hh_directory(&hh,text,n);}
int PathAppendW(uint16_t *text,const uint16_t *more) {return hh_append(&hh,text,more);}
void *CreateFileW(const uint16_t *name,uint32_t access,uint32_t sharing,void *security,uint32_t creation,uint32_t flags,void *template) {
    assert(access==0xc0000000 && !sharing && !security && creation==3 && flags==0x40000004 && !template);void *out=NULL;
    int32_t hr=hh_file(&hh,name,&out);hardware_error=(uint32_t)hr&0xffff;return hr<0?(void *)(intptr_t)-1:out;
}
void *CreateEventW(void *security,int manual,int initial,const uint16_t *name) {assert(!security && !manual && !initial && !name);void *out=NULL;int32_t hr=hh_event(&hh,&out);hardware_error=(uint32_t)hr&0xffff;return out;}
uint32_t GetLastError(void) {return hardware_error;}
int CloseHandle(void *p) {return hh_close(&hh,p)?0:1;}
static int32_t hardware_port(void *self,uint16_t *text,uint32_t n) {(void)self;return hh_port(&hh,(void *)42,text,n);}
static const struct wh_control_vtable hardware_control_vt={.port=hardware_port};
static struct wh_control hardware_control={&hardware_control_vt};
static int acquisition_unknown,acquisition_held,acquisition_owner_tag,check_contention;
static _Thread_local uint32_t thread_number=41;
uint32_t GetCurrentThreadId(void) {return thread_number;}
static void *competing_acquire(void *arg) {
    struct wc_wia *wia=arg;
    struct wq_transfer transfer=qf_transfer();int32_t error=123;
    assert(wia->vt->acquire(wia,(void *)10,2,&transfer,&error)==(int32_t)0x80210006u);
    assert(error==123 && !transfer.item_size);
    assert(wia->vt->pnp(wia,&wa_category_flatbed,NULL,0)==(int32_t)0x80210006u);
    return NULL;
}
static void *competing_thread(void *arg) {thread_number=42;return competing_acquire(arg);}
int cp_acquire(struct cp_state **owner,const struct cp_request *request,struct cp_page *page,struct cp_result *result,cp_callback callback,void *context) {
    assert(acquisition_mode && !*owner && !acquisition_held && request->file==(void *)100 && request->event==(void *)101 && hh.live==4);
    memset(result,0,sizeof(*result));*owner=(struct cp_state *)&acquisition_owner_tag;acquisition_held=1;
    if(acquisition_unknown)return CP_UNKNOWN;
    if(check_contention) {
        pthread_t worker;
        assert(!competing_acquire(expected_wia));
        assert(!pthread_create(&worker,NULL,competing_thread,expected_wia));
        assert(!pthread_join(worker,NULL));
    }
    struct cp_progress p={.elapsed_ms=1,.action=AC_WRITE};int answer=callback(context,&p);if(answer) {acquisition_held=0;*owner=NULL;return answer==1?CP_CANCELLED:CP_FAILED;}
    *page=(struct cp_page){(const unsigned char *)"abcdef",6,3,2,3,150,AC_GRAY8};return CP_OK;
}
int cp_release(struct cp_state **owner) {assert(!acquisition_unknown && acquisition_held && *owner==(struct cp_state *)&acquisition_owner_tag);*owner=NULL;acquisition_held=0;return CP_OK;}
static int nested_formats;
static void fail_nested_format_allocation(void);
int32_t wiasUpdateValidFormat(void *item,struct wa_property_context *pc,void *driver) {
    assert(driver==(void *)20 || driver==expected_wia);
    if(nested_formats && driver==expected_wia) {
        int32_t count=123,error=7;void *formats=(void *)1;
        if(nested_formats==2)fail_nested_format_allocation();
        int32_t hr=expected_wia->vt->formats(expected_wia,item,0,&count,&formats,&error);
        if(nested_formats==2) {assert(hr==WA_OUTOFMEMORY && !count && !formats && !error);return hr;}
        assert(hr==0 && count==2 && formats && !error);
        struct wf_info *info=formats;assert(!memcmp(&info->format,f.item_type&1?&wa_format_bmp:&wf_format_undefined,16) && info->tymed==2);
        assert(wa_guid_equal(&info[1].format,&wa_format_raw) && info[1].tymed==2);
        f.format=info->format;
    }
    return fixture_update_format(item,pc,(void *)20);
}
static struct {
    unsigned allocated,freed,live,fail_alloc,fail_free,initialized,disposed,dirty_init,fail_init,fail_dispose,disable_calls,attempts,fail_at;
    unsigned operation,count,dispatches;uintptr_t args[9];struct wa_state *state;struct wc_wia *wia;
    int block_state;
} mem;
static void fail_nested_format_allocation(void) {mem.fail_at=mem.attempts+2;}
void *GetProcessHeap(void) {return (void *)50;}
void *HeapAlloc(void *h,uint32_t flags,size_t n) {
    assert(h==(void *)50 && !flags);mem.attempts++;if(mem.fail_alloc || mem.attempts==mem.fail_at)return NULL;
    void *p=malloc(n);assert(p);memset(p,0xa5,n);mem.allocated++;mem.live++;return p;
}
int HeapFree(void *h,uint32_t flags,void *p) {
    assert(h==(void *)50 && !flags && p && mem.live);if(mem.fail_free)return 0;
    free(p);mem.freed++;mem.live--;return 1;
}
int DisableThreadLibraryCalls(void *module) {assert(module==(void *)77);mem.disable_calls++;return 1;}
void *GetModuleHandleW(const uint16_t *name) {assert(!name);return (void *)78;}
int LoadStringW(void *module,uint32_t id,uint16_t *text,int capacity) {assert(module==(void *)77 || module==(void *)78);return cx_resource_text(id,text,capacity);}
static void *custom_allocate(void *c,uint32_t n) {(void)c;return HeapAlloc((void *)50,0,n);}
static int custom_deallocate(void *c,void *p) {(void)c;return HeapFree((void *)50,0,p)?0:1;}
static int32_t custom_initialize(void *c,void **p) {
    (void)c;assert(!*p);mem.initialized++;
    if(!mem.fail_init || mem.dirty_init) {*p=malloc(4);assert(*p);*(uint32_t *)*p=0x12345678;}
    return mem.fail_init?FAILED_HR:0;
}
static int custom_dispose(void *c,void *p) {
    (void)c;assert(p && *(uint32_t *)p==0x12345678);mem.disposed++;
    if(mem.fail_dispose)return 1;
    free(p);return 0;
}
static int32_t custom_dispatch(void *c,void *p,struct wa_state *state,struct wc_wia *wia,uint32_t op,uint32_t count,const uintptr_t *args) {
    (void)c;assert(p && *(uint32_t *)p==0x12345678 && state && wia && count<=9);
    mem.operation=op;mem.count=count;mem.dispatches++;mem.state=state;mem.wia=wia;
    for(unsigned i=0;i<count;i++)mem.args[i]=args[i];
    if(mem.block_state)state->blocked=1;
    return (int32_t)(0x80210000u|op);
}
static uint32_t custom_thread(void *c) {(void)c;return GetCurrentThreadId();}
static const struct wc_backend backend={NULL,custom_allocate,custom_deallocate,custom_initialize,custom_dispose,custom_dispatch,custom_thread};
static struct wc_factory *factory(int custom) {
    struct wc_factory *result=NULL;int32_t hr=custom?wc_get_class_object(&backend,&wc_clsid,&wc_iid_factory,(void **)&result):DllGetClassObject(&wc_clsid,&wc_iid_factory,(void **)&result);
    assert(hr==0 && result);return result;
}
static struct wc_unknown *create(struct wc_factory *factory) {
    struct wc_unknown *u=NULL;assert(factory->vt->create(factory,NULL,&wc_iid_unknown,(void **)&u)==0 && u);return u;
}
struct outer {struct wc_unknown unknown;uint32_t refs,queries,adds,releases;struct wc_unknown *inner;};
static int32_t outer_query(void *self,const struct wa_guid *iid,void **out) {
    struct outer *o=self;o->queries++;assert(out);*out=NULL;
    if(!memcmp(iid,&wc_iid_unknown,16)) {*out=self;o->unknown.vt->add_ref(self);return 0;}
    return o->inner->vt->query(o->inner,iid,out);
}
static uint32_t outer_add(void *self) {struct outer *o=self;o->adds++;return ++o->refs;}
static uint32_t outer_release(void *self) {struct outer *o=self;assert(o->refs);o->releases++;return --o->refs;}
static const struct wc_unknown_vtable outer_vt={outer_query,outer_add,outer_release};
static void route(unsigned op,unsigned n,const uintptr_t *expected,int32_t hr) {
    assert(hr==(int32_t)(0x80210000u|op) && mem.operation==op && mem.count==n);
    for(unsigned i=0;i<n;i++)assert(mem.args[i]==expected[i]);
}
#define CHECK_ROUTE(op,call,...) do {const uintptr_t values[]={__VA_ARGS__};route(op,sizeof(values)/sizeof(values[0]),values,(call));}while(0)
struct thread_args {struct wc_sti *sti;struct wc_unknown *identity;};
static void *references(void *arg) {
    struct thread_args *a=arg;
    for(unsigned i=0;i<1000;i++) {
        struct wc_wia *w=NULL;void *identity=NULL;
        assert(a->sti->vt->query(a->sti,&wc_iid_wia,(void **)&w)==0 && w);
        assert(w->vt->query(w,&wc_iid_unknown,&identity)==0 && identity==a->identity);
        assert(DllCanUnloadNow()==1);
        ((struct wc_unknown *)identity)->vt->release(identity);w->vt->release(w);
    }
    a->sti->vt->release(a->sti);return NULL;
}
static void *lock_cycles(void *arg) {
    struct wc_factory *fct=arg;
    for(unsigned i=0;i<1000;i++)assert(fct->vt->lock(fct,1)==0 && fct->vt->lock(fct,0)==0);
    return NULL;
}
int main(void) {
    unsigned groups=0;const struct wa_guid unknown={0x12345678,1,2,{3}};void *out=(void *)99;
    const struct wa_guid vendor_class={0x73611158,0x2eb8,0x42cc,{0x9f,0x6d,0x32,0xe2,0x7f,0x15,0xf5,0xc9}};
    assert(DllGetClassObject(&vendor_class,&wc_iid_factory,&out)==WC_CLASS_UNAVAILABLE && !out && !mem.live);
    assert(DllGetClassObject(&unknown,&wc_iid_factory,&out)==WC_CLASS_UNAVAILABLE && !out && !mem.live);
    assert(DllGetClassObject(&wc_clsid,&unknown,&out)==WC_NOINTERFACE && !out && !mem.live);
    assert(DllGetClassObject(&wc_clsid,&wc_iid_factory,NULL)==WA_INVALIDARG);
    assert(DllGetClassObject(NULL,&wc_iid_factory,&out)==WA_INVALIDARG && !out);groups++;
    mem.fail_alloc=1;assert(DllGetClassObject(&wc_clsid,&wc_iid_factory,&out)==WA_OUTOFMEMORY && !out);mem.fail_alloc=0;
    struct wc_factory *fct=factory(1);assert(fct->vt->query(fct,&wc_iid_unknown,&out)==0 && out==fct);
    assert(fct->vt->release(out)==1 && fct->vt->add_ref(fct)==2 && fct->vt->release(fct)==1);
    assert(DllCanUnloadNow()==1 && fct->vt->lock(fct,0)==WA_UNEXPECTED);
    assert(fct->vt->lock(fct,1)==0 && fct->vt->lock(fct,1)==0 && fct->vt->release(fct)==0);
    assert(!mem.live && DllCanUnloadNow()==1);
    fct=factory(1);assert(fct->vt->lock(fct,0)==0 && fct->vt->release(fct)==0 && DllCanUnloadNow()==1);
    fct=factory(1);assert(fct->vt->lock(fct,0)==0 && fct->vt->release(fct)==0 && DllCanUnloadNow()==0);
    fct=factory(1);groups++;
    struct outer o={{&outer_vt},1,0,0,0,NULL};
    assert(fct->vt->create(fct,&o.unknown,&wc_iid_wia,&out)==WC_NO_AGGREGATION && !out && !o.adds);
    assert(fct->vt->create(fct,NULL,&wc_iid_unknown,NULL)==WA_INVALIDARG);
    mem.fail_alloc=1;assert(fct->vt->create(fct,NULL,&wc_iid_unknown,&out)==WA_OUTOFMEMORY && !out);mem.fail_alloc=0;
    unsigned disposed=mem.disposed;assert(fct->vt->create(fct,NULL,&unknown,&out)==WC_NOINTERFACE && !out && mem.disposed==disposed+1);groups++;
    struct wc_unknown *u=create(fct);struct wc_sti *sti=NULL;struct wc_wia *wia=NULL;
    assert(u->vt->query(u,&wc_iid_sti,(void **)&sti)==0 && u->vt->query(u,&wc_iid_wia,(void **)&wia)==0);
    assert((uintptr_t)sti==(uintptr_t)u+sizeof(void *) && (uintptr_t)wia==(uintptr_t)u+2*sizeof(void *));
    assert(sti->vt->query(sti,&wc_iid_unknown,&out)==0 && out==u);assert(u->vt->release(out)==3);
    assert(wia->vt->query(wia,&unknown,&out)==WC_NOINTERFACE && !out);
    assert(sti->vt->release(sti)==2 && wia->vt->release(wia)==1 && u->vt->release(u)==0);groups++;
    assert(fct->vt->create(fct,&o.unknown,&wc_iid_unknown,(void **)&o.inner)==0 && o.refs==1 && !o.adds);
    assert(o.inner->vt->query(o.inner,&wc_iid_sti,(void **)&sti)==0 && o.refs==2 && o.adds==1);
    assert(sti->vt->query(sti,&wc_iid_wia,(void **)&wia)==0 && o.refs==3 && o.queries==1);
    assert(wia->vt->query(wia,&wc_iid_unknown,&out)==0 && out==&o && o.refs==4);
    assert(o.unknown.vt->release(out)==3 && wia->vt->release(wia)==2 && sti->vt->release(sti)==1);
    assert(o.inner->vt->release(o.inner)==0 && o.refs==1);groups++;
    u=create(fct);assert(u->vt->query(u,&wc_iid_sti,(void **)&sti)==0 && u->vt->query(u,&wc_iid_wia,(void **)&wia)==0);
    void *p=(void *)0x101,*q=(void *)0x202,*r=(void *)0x303;uint32_t flag=0xf0000001u;int32_t signed_flag=(int32_t)flag;
    CHECK_ROUTE(WC_STI_INITIALIZE,sti->vt->initialize(sti,p,flag,q),0x101,flag,0x202);
    CHECK_ROUTE(WC_STI_CAPABILITIES,sti->vt->capabilities(sti,p),0x101);
    CHECK_ROUTE(WC_STI_STATUS,sti->vt->status(sti,p),0x101);
    route(WC_STI_RESET,0,NULL,sti->vt->reset(sti));
    CHECK_ROUTE(WC_STI_DIAGNOSTIC,sti->vt->diagnostic(sti,p),0x101);
    CHECK_ROUTE(WC_STI_ESCAPE,sti->vt->escape(sti,flag,p,7,q,9,r),flag,0x101,7,0x202,9,0x303);
    CHECK_ROUTE(WC_STI_LAST_ERROR,sti->vt->last_error(sti,p),0x101);
    route(WC_STI_LOCK,0,NULL,sti->vt->lock(sti));route(WC_STI_UNLOCK,0,NULL,sti->vt->unlock(sti));
    CHECK_ROUTE(WC_STI_READ_DATA,sti->vt->read_data(sti,p,q,r),0x101,0x202,0x303);
    CHECK_ROUTE(WC_STI_WRITE_DATA,sti->vt->write_data(sti,p,flag,r),0x101,flag,0x303);
    CHECK_ROUTE(WC_STI_READ_COMMAND,sti->vt->read_command(sti,p,q,r),0x101,0x202,0x303);
    CHECK_ROUTE(WC_STI_WRITE_COMMAND,sti->vt->write_command(sti,p,flag,r),0x101,flag,0x303);
    CHECK_ROUTE(WC_STI_NOTIFICATION_HANDLE,sti->vt->notification_handle(sti,p),0x101);
    CHECK_ROUTE(WC_STI_NOTIFICATION_DATA,sti->vt->notification_data(sti,p),0x101);
    CHECK_ROUTE(WC_STI_LAST_ERROR_INFO,sti->vt->last_error_info(sti,p),0x101);
    CHECK_ROUTE(WC_WIA_INITIALIZE,wia->vt->initialize(wia,p,signed_flag,q,r,p,q,r,p,q),0x101,flag,0x202,0x303,0x101,0x202,0x303,0x101,0x202);
    CHECK_ROUTE(WC_WIA_ACQUIRE,wia->vt->acquire(wia,p,signed_flag,q,r),0x101,flag,0x202,0x303);
    CHECK_ROUTE(WC_WIA_INIT_PROPERTIES,wia->vt->init_properties(wia,p,signed_flag,q),0x101,flag,0x202);
    CHECK_ROUTE(WC_WIA_VALIDATE,wia->vt->validate(wia,p,signed_flag,7,q,r),0x101,flag,7,0x202,0x303);
    CHECK_ROUTE(WC_WIA_WRITE_PROPERTIES,wia->vt->write_properties(wia,p,signed_flag,q,r),0x101,flag,0x202,0x303);
    CHECK_ROUTE(WC_WIA_READ_PROPERTIES,wia->vt->read_properties(wia,p,signed_flag,7,q,r),0x101,flag,7,0x202,0x303);
    CHECK_ROUTE(WC_WIA_LOCK,wia->vt->lock(wia,p,signed_flag,q),0x101,flag,0x202);
    CHECK_ROUTE(WC_WIA_UNLOCK,wia->vt->unlock(wia,p,signed_flag,q),0x101,flag,0x202);
    CHECK_ROUTE(WC_WIA_ANALYZE,wia->vt->analyze(wia,p,signed_flag,q),0x101,flag,0x202);
    CHECK_ROUTE(WC_WIA_ERROR_STRING,wia->vt->error_string(wia,signed_flag,-1,p,q),flag,UINT32_MAX,0x101,0x202);
    CHECK_ROUTE(WC_WIA_COMMAND,wia->vt->command(wia,p,signed_flag,q,r,p),0x101,flag,0x202,0x303,0x101);
    CHECK_ROUTE(WC_WIA_CAPABILITIES,wia->vt->capabilities(wia,p,signed_flag,q,r,p),0x101,flag,0x202,0x303,0x101);
    CHECK_ROUTE(WC_WIA_DELETE,wia->vt->delete_item(wia,p,signed_flag,q),0x101,flag,0x202);
    CHECK_ROUTE(WC_WIA_FREE_CONTEXT,wia->vt->free_context(wia,signed_flag,p,q),flag,0x101,0x202);
    CHECK_ROUTE(WC_WIA_FORMATS,wia->vt->formats(wia,p,signed_flag,q,r,p),0x101,flag,0x202,0x303,0x101);
    CHECK_ROUTE(WC_WIA_PNP,wia->vt->pnp(wia,p,q,flag),0x101,0x202,flag);
    CHECK_ROUTE(WC_WIA_UNINITIALIZE,wia->vt->uninitialize(wia,p),0x101);
    assert(mem.dispatches==33 && mem.wia==wia && mem.state);sti->vt->release(sti);wia->vt->release(wia);u->vt->release(u);fct->vt->release(fct);groups++;
    fct=factory(0);unsigned before_default_live=mem.live;mem.fail_at=mem.attempts+2;
    assert(fct->vt->create(fct,NULL,&wc_iid_sti,&out)==WA_OUTOFMEMORY && !out && mem.live==before_default_live);mem.fail_at=0;
    assert(fct->vt->create(fct,NULL,&wc_iid_sti,(void **)&sti)==0);uint32_t caps[4]={0xa5a5a5a5,0,0,0xa5a5a5a5};
    assert(sti->vt->capabilities(sti,caps+1)==0 && caps[1]==0x1000003 && caps[2]==0x13 && caps[0]==caps[3]);
    uint32_t status[7]={0xa5a5a5a5,20,3,0,0,0xff,0xa5a5a5a5};assert(sti->vt->status(sti,status+1)==1 && status[3]==1 && status[5]==0xfb && status[0]==status[6]);
    unsigned char bytes[0x21e];memset(bytes,0xa5,sizeof(bytes));assert(sti->vt->diagnostic(sti,bytes+1)==0);for(unsigned i=1;i<=0x21c;i++)assert(!bytes[i]);assert(bytes[0]==0xa5 && bytes[0x21d]==0xa5);
    memset(bytes,0xa5,sizeof(bytes));assert(sti->vt->last_error_info(sti,bytes+1)==0);for(unsigned i=1;i<=0x20c;i++)assert(!bytes[i]);assert(bytes[0]==0xa5 && bytes[0x20d]==0xa5);
    uint32_t error=123;assert(sti->vt->last_error(sti,&error)==0 && !error && sti->vt->reset(sti)==0 && sti->vt->lock(sti)==0 && sti->vt->unlock(sti)==0);
    assert(sti->vt->initialize(sti,NULL,1,q)==WA_INVALIDARG && sti->vt->read_data(sti,p,q,r)==WC_NOTIMPL);groups++;
    assert(sti->vt->query(sti,&wc_iid_wia,(void **)&wia)==0);expected_wia=wia;int32_t device_error=0x12345678;
    int32_t capability_count=99;void *capabilities=(void *)1;
    assert(wia->vt->capabilities(wia,NULL,3,&capability_count,&capabilities,&device_error)==0 && capability_count==4 && capabilities && device_error==0x12345678);cx_check(capabilities,4);
    void *all_capabilities=capabilities;assert(wia->vt->capabilities(wia,NULL,1,&capability_count,&capabilities,&device_error)==0 && capability_count==1 && capabilities==(struct wcap_info *)all_capabilities+3);
    (void)tx_fresh();tx.driver=wia;tree_strings=tree_events=1;struct wt_device device={&tree_device_vt};
    void *root_item=NULL;struct wc_unknown *inner=(void *)9;
    assert(wia->vt->initialize(wia,(void *)10,0x1234,tx_id,tx_root,(struct wc_unknown *)&device,NULL,&root_item,&inner,&device_error)==0 && root_item && inner==(void *)9 && !device_error && tx.items==2);
    assert(wia->vt->lock(wia,(void *)10,0,&device_error)==0 && wia->vt->unlock(wia,(void *)10,0,&device_error)==0 && tx.counts[TX_LOCK]==1 && tx.counts[TX_UNLOCK]==1);
    void *command_out=(void *)3;
    assert(wia->vt->command(wia,(void *)10,0,&wcap_synchronize,&command_out,&device_error)==0 && command_out==(void *)3 && !device_error && tx.queued==1 && tx.notify_steps==4);
    for(unsigned fault=1;fault<=4;fault++) {tx.notify_fail=fault;tx.notify_steps=0;assert(wia->vt->command(wia,(void *)10,0,&wcap_synchronize,&command_out,&device_error)==0 && tx.notify_steps==fault && tx.strings==2);}
    tx.notify_fail=0;struct wt_item_context item_context={0};item_context.filename=tx_duplicate(&tx,tx_id);
    assert(wia->vt->free_context(wia,0,&item_context,&device_error)==0 && !item_context.filename);
    assert(wia->vt->uninitialize(wia,(void *)10)==WA_INVALIDARG && !tx.items && tx.strings==2);
    tree_strings=tree_events=0;device_error=0x12345678;
    initialize(&wa_category_flatbed);assert(wia->vt->validate(wia,(void *)10,0,1,&specification,&device_error)==0 && device_error==0x12345678 && f.pc_created==f.pc_freed);
    initialize(&wa_category_flatbed);f.item_type=1;nested_formats=1;assert(wia->vt->validate(wia,(void *)10,0,1,&specification,&device_error)==0 && !f.live_pc && f.written_extension[0]=='B');
    initialize(&wa_category_flatbed);f.item_type=1;nested_formats=2;assert(wia->vt->validate(wia,(void *)10,0,1,&specification,&device_error)==WA_OUTOFMEMORY && !f.live_pc);nested_formats=0;mem.fail_at=0;
    initialize(&wa_category_flatbed);f.item_type=8;assert(wia->vt->validate(wia,(void *)10,0,1,&specification,&device_error)==0 && f.steps==2);
    assert(wia->vt->validate(wia,NULL,0,1,&specification,&device_error)==WA_INVALIDARG && wia->vt->acquire(wia,p,0,q,&device_error)==WA_UNEXPECTED);
    wia->vt->release(wia);sti->vt->release(sti);fct->vt->release(fct);expected_wia=NULL;groups++;
    assert(!tx.items && !tx.strings && hardware_fixture_main()==0 && initialization_fixture_main()==0 && tree_fixture_main()==0 && capabilities_fixture_main()==0 && formats_fixture_main()==0 && property_fixture_main()==0);groups++;
    fct=factory(1);assert(fct->vt->create(fct,NULL,&wc_iid_sti,(void **)&sti)==0);u=NULL;assert(sti->vt->query(sti,&wc_iid_unknown,(void **)&u)==0);u->vt->release(u);fct->vt->release(fct);
    assert(DllCanUnloadNow()==1);
    pthread_t threads[4];struct thread_args args={sti,u};
    for(unsigned i=0;i<4;i++) {sti->vt->add_ref(sti);assert(!pthread_create(&threads[i],NULL,references,&args));}
    for(unsigned i=0;i<4;i++)assert(!pthread_join(threads[i],NULL));
    assert(sti->vt->release(sti)==0 && mem.live==0 && wc_can_unload()==0);
    fct=factory(1);
    for(unsigned i=0;i<4;i++)assert(!pthread_create(&threads[i],NULL,lock_cycles,fct));
    for(unsigned i=0;i<4;i++)assert(!pthread_join(threads[i],NULL));
    assert(fct->vt->lock(fct,0)==WA_UNEXPECTED && fct->vt->release(fct)==0 && mem.live==0 && wc_can_unload()==0);groups++;
    fct=factory(1);mem.fail_init=1;unsigned live=mem.live;assert(fct->vt->create(fct,NULL,&wc_iid_unknown,&out)==FAILED_HR && !out && mem.live==live);mem.fail_init=0;fct->vt->release(fct);
    assert(wc_dll_entry((void *)77,1,NULL)==1 && mem.disable_calls==1 && wc_dll_entry((void *)77,0,NULL)==1);
    assert(DllRegisterServer()==0 && DllUnregisterServer()==0 && DllCanUnloadNow()==0 && !mem.live);
    fct=factory(0);assert(fct->vt->create(fct,NULL,&wc_iid_wia,(void **)&wia)==0);
    assert(wia->vt->capabilities(wia,NULL,3,&capability_count,&capabilities,&device_error)==0 && capability_count==4);cx_check(capabilities,4);
    initialization_mode=1;(void)ii_fresh(8,NULL);device_error=123;
    assert(wia->vt->init_properties(wia,(void *)10,0,&device_error)==0 && device_error==123 && ii.count==4 && !ii.strings);
    (void)ii_fresh(0x82007,&wa_category_flatbed);assert(wia->vt->init_properties(wia,(void *)10,0,&device_error)==0 && !ii.strings && !ii.item_refs);ii_basic_scan();
    ii.private.initialized=99;assert(wia->vt->write_properties(wia,(void *)10,-1,(void *)20,&device_error)==0 && !ii.private.initialized && !ii.item_refs && device_error==123);
    assert(wia->vt->write_properties(wia,NULL,0,(void *)20,&device_error)==WA_INVALIDARG && wia->vt->delete_item(wia,NULL,0,&device_error)==WA_INVALIDARG);
    (void)ii_fresh(0x4004,&wa_category_folder);assert(wia->vt->init_properties(wia,(void *)10,0,&device_error)==0 && ii.count==2 && !ii.strings && !ii.item_refs);
    initialization_mode=0;
    assert(wia->vt->query(wia,&wc_iid_sti,(void **)&sti)==0);(void)hh_fresh();hh.adf=u"Yes";
    assert(sti->vt->initialize(sti,&hardware_control,0xffffffffu,(void *)40)==0 && hh.live==4 && !hh.keys);
    (void)tx_fresh();tx.driver=wia;tree_strings=1;root_item=NULL;
    assert(wia->vt->initialize(wia,(void *)10,0,tx_id,tx_root,(struct wc_unknown *)&device,NULL,&root_item,&inner,&device_error)==0 && tx.items==3);
    assert(wia->vt->lock(wia,(void *)10,0,&device_error)==0);
    item_actions_mode=1;mx_fresh();mx.private.initialized=1;
    assert(wia->vt->write_properties(wia,(void *)10,0,(void *)20,&device_error)==0 && !mx.private.initialized && !mx.refs && mx.adds==1 && mx.releases==1);item_actions_mode=0;
    acquisition_mode=1;check_contention=1;expected_wia=wia;qf_fresh();struct wq_transfer transfer=qf_transfer();device_error=123;
    assert(wia->vt->acquire(wia,(void *)10,2,&transfer,&device_error)==0 && !device_error && qf.bytes==1086 && !qf.string_count && !qf.callback_refs && !qf.stream_refs && !acquisition_held);
    check_contention=0;expected_wia=NULL;
    unsigned char original_pixels[1086];memcpy(original_pixels,qf.output,sizeof(original_pixels));
    const int32_t tone_values[][2]={{-1000,1000},{1000,-1000},{INT32_MIN,INT32_MAX}};
    for(unsigned tone=0;tone<3;tone++) {
        qf_fresh();qf.values[7]=tone_values[tone][0];qf.values[8]=tone_values[tone][1];transfer=qf_transfer();device_error=123;
        assert(wia->vt->acquire(wia,(void *)10,2,&transfer,&device_error)==0 && !device_error && qf.bytes==sizeof(original_pixels));
        assert(!memcmp(original_pixels,qf.output,sizeof(original_pixels)) && !qf.string_count && !qf.callback_refs && !qf.stream_refs && !acquisition_held);
    }
    acquisition_mode=0;
    initialize(&wa_category_flatbed);f.item_type=0x82007;f.x_extent=3;f.y_extent=2;expected_wia=wia;
    f.format=wa_format_bmp;
    assert(wia->vt->validate(wia,(void *)10,0,1,&specification,&device_error)==0 && f.written_extension[0]=='B');
    f.format=wa_format_raw;
    assert(wia->vt->validate(wia,(void *)10,0,1,&specification,&device_error)==0 && !f.written_extension[0]);
    expected_wia=NULL;
    acquisition_mode=1;qf_fresh();qf.values[4]=f.x_extent;qf.values[5]=f.y_extent;qf.values[6]=f.type;
    transfer=qf_transfer();transfer.format=f.format;transfer.depth=f.depth;
    assert(wia->vt->acquire(wia,(void *)10,2,&transfer,&device_error)==0 && !device_error && !acquisition_held);
    assert(qf.bytes==88 && !memcmp(qf.output,"WRAW",4) && !memcmp(qf.output+80,"abc\0def\0",8));
    assert(transfer.row_bytes==f.row_bytes && transfer.depth==f.depth && !qf.callback_refs && !qf.stream_refs && !qf.string_count);
    acquisition_mode=0;
    assert(wia->vt->unlock(wia,(void *)10,0,&device_error)==0 && tx.counts[TX_LOCK]==1 && tx.counts[TX_UNLOCK]==1);
    item_actions_mode=1;
    for(unsigned fault=0;fault<=4;fault++) {
        mx_fresh();mx.event_fail=fault;device_error=123;
        assert(wia->vt->delete_item(wia,(void *)10,-1,&device_error)==0 && mx.deletes==1 && !mx.refs && !mx.string_count && device_error==123 && mx.adds==1 && mx.releases==1);
        assert(mx.event_steps==(fault?fault:4));
    }
    mx_fresh();mx.delete_result=0;assert(wia->vt->delete_item(wia,(void *)10,0,&device_error)==0 && mx.deletes==1 && mx.notices==1 && !mx.refs && !mx.string_count);
    mx_fresh();mx.category=wa_category_flatbed;assert(wia->vt->delete_item(wia,(void *)10,0,&device_error)==0 && !mx.deletes && !mx.get_calls && mx.notices==1 && !mx.string_count);
    item_actions_mode=0;
    assert(wia->vt->uninitialize(wia,(void *)10)==WA_INVALIDARG && !tx.items);tree_strings=0;
    sti->vt->release(sti);wia->vt->release(wia);fct->vt->release(fct);assert(!mem.live && !hh.live && !tx.strings);groups++;
    fct=factory(1);mem.fail_init=mem.dirty_init=1;assert(fct->vt->create(fct,NULL,&wc_iid_unknown,&out)==FAILED_HR && !out);mem.fail_init=mem.dirty_init=0;
    u=create(fct);mem.fail_dispose=1;assert(u->vt->release(u)==0);mem.fail_dispose=0;
    u=create(fct);mem.block_state=1;assert(u->vt->query(u,&wc_iid_wia,(void **)&wia)==0);assert(wia->vt->uninitialize(wia,p)==(int32_t)(0x80210000u|WC_WIA_UNINITIALIZE));mem.block_state=0;unsigned calls=mem.dispatches;assert(wia->vt->acquire(wia,p,0,q,r)==WA_UNEXPECTED && calls==mem.dispatches);wia->vt->release(wia);u->vt->release(u);
    mem.fail_free=1;fct->vt->release(fct);mem.fail_free=0;
    assert(wc_quarantined()==4 && DllCanUnloadNow()==1 && mem.live==4);
    fct=factory(0);assert(fct->vt->create(fct,NULL,&wc_iid_wia,(void **)&wia)==0);
    assert(wia->vt->capabilities(wia,NULL,3,&capability_count,&capabilities,&device_error)==0 && capability_count==4);
    mem.fail_free=1;assert(wia->vt->release(wia)==0);mem.fail_free=0;fct->vt->release(fct);
    assert(wc_quarantined()==5 && mem.live==23);
    fct=factory(0);assert(fct->vt->create(fct,NULL,&wc_iid_wia,(void **)&wia)==0);mem.fail_free=1;
    assert(wia->vt->capabilities(wia,NULL,3,&capability_count,&capabilities,&device_error)==WA_UNEXPECTED);
    assert(wia->vt->acquire(wia,p,0,q,r)==WA_UNEXPECTED);mem.fail_free=0;
    wia->vt->release(wia);fct->vt->release(fct);assert(wc_quarantined()==6 && DllCanUnloadNow()==1 && mem.live==32);groups++;
    fct=factory(0);assert(fct->vt->create(fct,NULL,&wc_iid_wia,(void **)&wia)==0);initialization_mode=1;(void)ii_fresh(8,NULL);mem.fail_free=1;
    assert(wia->vt->init_properties(wia,(void *)10,0,&device_error)==WA_UNEXPECTED && !ii.strings && ii.phase==3);
    assert(wia->vt->acquire(wia,p,0,q,r)==WA_UNEXPECTED);mem.fail_free=0;initialization_mode=0;
    wia->vt->release(wia);fct->vt->release(fct);assert(wc_quarantined()==7 && DllCanUnloadNow()==1 && mem.live==35);
    fct=factory(0);assert(fct->vt->create(fct,NULL,&wc_iid_sti,(void **)&sti)==0);(void)hh_fresh();
    assert(sti->vt->initialize(sti,&hardware_control,1,(void *)40)==0);hh.fail_handle_close=1;
    sti->vt->release(sti);fct->vt->release(fct);assert(wc_quarantined()==8 && DllCanUnloadNow()==1 && mem.live==37 && hh.live==4);
    /* The fake alone can discard its handle registry; the retained product
     * state remains blocked and has no recovery/reuse path. */
    struct wh_state discarded={0};hh_discard(&discarded);(void)hh_fresh();
    fct=factory(0);assert(fct->vt->create(fct,NULL,&wc_iid_sti,(void **)&sti)==0);assert(sti->vt->initialize(sti,&hardware_control,1,(void *)40)==0);
    assert(sti->vt->query(sti,&wc_iid_wia,(void **)&wia)==0);acquisition_mode=1;acquisition_unknown=1;qf_fresh();transfer=qf_transfer();
    assert(wia->vt->acquire(wia,(void *)10,2,&transfer,&device_error)==WA_UNEXPECTED && acquisition_held && hh.live==4 && !qf.callback_refs && !qf.stream_refs && !qf.string_count);
    assert(wia->vt->acquire(wia,(void *)10,2,&transfer,&device_error)==WA_UNEXPECTED);
    wia->vt->release(wia);sti->vt->release(sti);fct->vt->release(fct);acquisition_mode=0;
    assert(wc_quarantined()==9 && DllCanUnloadNow()==1 && mem.live==40 && hh.live==4);
    fct=factory(0);assert(fct->vt->create(fct,NULL,&wc_iid_wia,(void **)&wia)==0);item_actions_mode=1;mx_fresh();mx.get_hr=MX_BAD;mx.dirty_get=1;
    assert(wia->vt->write_properties(wia,(void *)10,0,(void *)20,&device_error)==WA_UNEXPECTED && mx.refs==1 && !mx.adds && !mx.releases);
    unsigned action_calls=mx.used;assert(wia->vt->delete_item(wia,(void *)10,0,&device_error)==WA_UNEXPECTED && mx.used==action_calls);
    wia->vt->release(wia);fct->vt->release(fct);item_actions_mode=0;
    assert(wc_quarantined()==10 && DllCanUnloadNow()==1 && mem.live==42 && mx.refs==1 && !mx.releases);
    assert(groups==12);printf("12 WIA COM groups passed; 33 method routes; 4000 concurrent reference cycles; synthetic services only\n");return 0;
}
