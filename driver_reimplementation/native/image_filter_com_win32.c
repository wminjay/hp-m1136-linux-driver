/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "image_filter_com_win32.h"
#include "image_filter_api.h"
#include <stdatomic.h>
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static int empty(const void *p,size_t n) {const unsigned char *b=p;for(size_t i=0;i<n;i++)if(b[i])return 0;return 1;}
static void release_property(struct ifc_hold *h) {
    struct ifc_unknown *p=h->property;h->property=NULL;p->vt->release(p);
}
static int32_t begin(struct ifc_hold *h,void *item,uint32_t id) {
    if(!h || !item)return IMF_INVALIDARG;
    if(h->blocked || h->property || h->unknown || !empty(&h->value,sizeof(h->value)))return IMF_UNEXPECTED;
    struct ifc_unknown *u=item;void *p=NULL;int32_t hr=u->vt->query(item,&ifc_iid_properties,&p);
    if(hr!=0) {
        if(p) {h->unknown=p;h->blocked=1;return IMF_UNEXPECTED;}
        return hr<0?hr:IMF_UNEXPECTED;
    }
    if(!p) {h->blocked=1;return IMF_UNEXPECTED;}h->property=p;
    struct ifw_spec spec={1,{.id=id}};struct ifw_property *property=p;
    hr=property->vt->read(p,1,&spec,&h->value);
    if(hr!=0) {
        if(!empty(&h->value,sizeof(h->value))) {h->blocked=1;return IMF_UNEXPECTED;}
        release_property(h);return hr==1?IMF_INVALIDARG:hr<0?hr:IMF_UNEXPECTED;
    }
    return 0;
}
static int32_t clear(struct ifc_hold *h,int32_t hr) {
    if(PropVariantClear(&h->value)!=0) {h->blocked=1;return IMF_UNEXPECTED;}
    zero(&h->value,sizeof(h->value));release_property(h);return hr;
}
static int32_t read_long(void *context,struct ifc_hold *h,void *item,uint32_t id,int32_t *out) {
    (void)context;if(!out)return IMF_INVALIDARG;int32_t hr=begin(h,item,id);if(hr<0)return hr;
    int32_t value=h->value.value.integer;hr=clear(h,h->value.type==3?0:IMF_INVALIDARG);if(hr==0)*out=value;return hr;
}
static int32_t read_guid(void *context,struct ifc_hold *h,void *item,uint32_t id,struct ifc_guid *out) {
    (void)context;if(!out)return IMF_INVALIDARG;int32_t hr=begin(h,item,id);if(hr<0)return hr;
    struct ifc_guid value={0};if(h->value.type!=72 || !h->value.value.pointer)hr=IMF_INVALIDARG;
    else value=*(const struct ifc_guid *)h->value.value.pointer;
    hr=clear(h,hr);if(hr==0)*out=value;return hr;
}
static int32_t read_string(void *context,struct ifc_hold *h,void *item,uint32_t id,uint16_t **out) {
    (void)context;if(!out)return IMF_INVALIDARG;*out=NULL;int32_t hr=begin(h,item,id);if(hr<0)return hr;
    uint16_t *value=NULL;
    if(h->value.type!=8 || !h->value.value.pointer)hr=IMF_INVALIDARG;
    else {value=SysAllocString(h->value.value.pointer);if(!value)hr=IMF_NOMEM;}
    hr=clear(h,hr);if(hr<0) {if(value)SysFreeString(value);}else *out=value;return hr;
}
static void free_string(void *context,uint16_t *text) {(void)context;SysFreeString(text);}
static int32_t category(void *context,void *item,struct ifc_guid *out) {(void)context;struct ifw_item *p=item;return p->vt->category(item,out);}
static int32_t find(void *context,void *item,const uint16_t *name,void **out) {(void)context;struct ifw_item *p=item;return p->vt->find(item,0,name,out);}
static int32_t apply(void *context,void *storage) {
    (void)context;struct ifw_property *p=storage;struct ifw_spec spec={1,{.id=0x11803}};struct ifc_variant value={0};value.type=3;value.value.integer=1;
    return p->vt->write(storage,1,&spec,&value,0x1002);
}
static void *allocate(void *context,uint32_t n) {(void)context;void *heap=GetProcessHeap();return heap?HeapAlloc(heap,0,n):NULL;}
static int deallocate(void *context,void *p) {(void)context;void *heap=GetProcessHeap();return !heap || !HeapFree(heap,0,p);}
static int32_t new_stream(void *context,struct imf_stream **out) {(void)context;return CreateStreamOnHGlobal(NULL,1,out);}
static int32_t process(void *context,struct ifc_job *job,const struct imf_request *r,const struct ifc_guid *format,struct imf_stream *in,struct imf_stream *out) {
    return ifc_process_job(context?context:&ifc_default_services,job,r,format,in,out);
}
static int32_t process_preview(void *context,struct ifc_job *job,const struct imf_request *r,const struct ifc_guid *format,struct imf_stream *in,struct ifc_callback *app,const uint16_t *name,const uint16_t *full) {
    return ifc_process_preview(context?context:&ifc_default_services,job,r,format,in,app,name,full);
}
#define FILTER_SERVICES(context,scan_formats) {context,64u*1024*1024,allocate,deallocate,new_stream,category,find,read_long,read_guid,read_string,free_string,apply,process,process_preview,scan_formats}
const struct ifc_services ifc_default_services=FILTER_SERVICES(NULL,0);
static const struct ifc_services scan_services=FILTER_SERVICES((void *)&scan_services,1);
static struct ifc_factory factory,scan_factory;
static atomic_int initialized;
int32_t IMF_CALL DllGetClassObject(const struct ifc_guid *clsid,const struct ifc_guid *iid,void **out) {
    if(atomic_load_explicit(&initialized,memory_order_acquire)!=2) {
        int expected=0;
        if(!atomic_compare_exchange_strong_explicit(&initialized,&expected,1,memory_order_acq_rel,memory_order_acquire)) {
            if(expected!=2) {if(out)*out=NULL;return IMF_UNEXPECTED;}
        } else {
            ifc_factory_initialize(&factory,&ifc_default_services);
            ifc_factory_initialize(&scan_factory,&scan_services);
            atomic_store_explicit(&initialized,2,memory_order_release);
        }
    }
    return ifc_get_class_object(clsid && clsid->a==ifc_scan_clsid.a?&scan_factory:&factory,clsid,iid,out);
}
int32_t IMF_CALL DllCanUnloadNow(void) {return ifc_can_unload();}
/* Both acquired registration exports were no-ops returning S_OK. INF-based
 * device registration/install is separate; these functions do not install it.
 */
int32_t IMF_CALL DllRegisterServer(void) {return 0;}
int32_t IMF_CALL DllUnregisterServer(void) {return 0;}
