/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_com_win32.h"
#include "wia_formats.h"
#include "wia_capabilities.h"
#include "wia_tree_win32.h"
#include "wia_init_win32.h"
#include "wia_hardware_win32.h"
#include "wia_acquire_win32.h"
#include "wia_item_actions_win32.h"
WA_IMPORT void *WA_CALL GetProcessHeap(void);
WA_IMPORT void *WA_CALL HeapAlloc(void *,uint32_t,size_t);
WA_IMPORT int WA_CALL HeapFree(void *,uint32_t,void *);
WA_IMPORT int WA_CALL DisableThreadLibraryCalls(void *);
WA_IMPORT void *WA_CALL GetModuleHandleW(const uint16_t *);
WA_IMPORT int WA_CALL LoadStringW(void *,uint32_t,uint16_t *,int);
WA_IMPORT uint32_t WA_CALL GetCurrentThreadId(void);
static void *module_handle;
struct provider {struct wf_state formats;struct wcap_state capabilities;struct wt_state tree;struct wi_state item_properties;struct wh_state hardware;struct wq_state acquisition;struct wm_state item_actions;};
static void *allocate(void *c,uint32_t n) {(void)c;void *h=GetProcessHeap();return h?HeapAlloc(h,0,n):NULL;}
static int deallocate(void *c,void *p) {(void)c;return HeapFree(GetProcessHeap(),0,p)?0:1;}
static uint32_t thread_id(void *c) {(void)c;return GetCurrentThreadId();}
static void zero(void *p,size_t n) {unsigned char *d=p;for(size_t i=0;i<n;i++)d[i]=0;}
static int32_t item_type(void *c,void *p,int32_t *type) {(void)c;return wiasGetItemType(p,type);}
static int32_t item_category(void *c,void *p,struct wa_guid *type) {(void)c;return wiasReadPropGuid(p,0x101d,type,NULL,1);}
static int32_t load_string(void *c,uint32_t id,uint16_t *text,int32_t capacity) {
    (void)c;void *module=module_handle?module_handle:GetModuleHandleW(NULL);
    return LoadStringW(module,id,text,capacity);
}
static int32_t initialize(void *c,void **p) {
    struct provider *s=allocate(c,sizeof(*s));if(!s)return WA_OUTOFMEMORY;
    zero(s,sizeof(*s));s->formats.services=(struct wf_services){c,allocate,deallocate,item_type,item_category};
    s->capabilities.services=(struct wcap_services){c,allocate,deallocate,load_string};wt_win32_configure(&s->tree);wi_win32_configure(&s->item_properties);wh_win32_configure(&s->hardware);wq_win32_configure(&s->acquisition);wm_win32_configure(&s->item_actions);*p=s;return 0;
}
static int dispose(void *c,void *p) {
    if(!p)return 0;
    struct provider *s=p;if(wm_close(&s->item_actions) || wq_close(&s->acquisition) || wi_close(&s->item_properties) || wt_close(&s->tree) || wh_close(&s->hardware) || wcap_close(&s->capabilities) || wf_close(&s->formats))return 1;
    return deallocate(c,p);
}
static int32_t dispatch(void *c,void *provider,struct wa_state *state,struct wc_wia *wia,uint32_t op,uint32_t count,const uintptr_t *a) {
    (void)c;(void)count;
    switch(op) {
    case WC_WIA_WRITE_PROPERTIES:case WC_WIA_DELETE: {
        struct provider *p=provider;if(!p)return WA_UNEXPECTED;
        int32_t hr=op==WC_WIA_WRITE_PROPERTIES?wm_write(&p->item_actions,(void *)a[0],(int32_t)(uint32_t)a[1],(void *)a[2],(int32_t *)a[3]):wm_delete(&p->item_actions,(void *)a[0],(int32_t)(uint32_t)a[1],(int32_t *)a[2]);
        if(p->item_actions.blocked)state->blocked=1;
        return hr;
    }
    case WC_WIA_ACQUIRE: {
        struct provider *p=provider;if(!p)return WA_UNEXPECTED;
        int32_t hr=wq_acquire(&p->acquisition,&p->hardware,(void *)a[0],(int32_t)(uint32_t)a[1],(struct wq_transfer *)a[2],(int32_t *)a[3]);
        if(p->acquisition.blocked || p->hardware.blocked)state->blocked=1;
        return hr;
    }
    case WC_STI_INITIALIZE: {
        struct provider *p=provider;if(!p)return WA_UNEXPECTED;
        int32_t hr=wh_initialize(&p->hardware,(void *)a[0],(uint32_t)a[1],(void *)a[2],module_handle);
        if(p->hardware.ready)p->tree.feeder=p->hardware.adf;
        if(p->hardware.blocked)state->blocked=1;
        return hr;
    }
    case WC_STI_CAPABILITIES:
        if(!a[0])return WA_INVALIDARG;
        ((uint32_t *)a[0])[0]=0x1000003;((uint32_t *)a[0])[1]=0x13;return 0;
    case WC_STI_STATUS: {
        if(!a[0])return WA_INVALIDARG;
        uint32_t *p=(void *)a[0];if(p[1]&1)p[2]=1;
        if(p[1]&2) {p[4]&=~4u;return 1;}
        return 0;
    }
    case WC_STI_RESET:case WC_STI_LOCK:case WC_STI_UNLOCK:return 0;
    case WC_STI_DIAGNOSTIC:
        if(!a[0])return WA_INVALIDARG;
        zero((void *)a[0],0x21c);return 0;
    case WC_STI_LAST_ERROR:
        if(!a[0])return WA_INVALIDARG;
        *(uint32_t *)a[0]=0;return 0;
    case WC_STI_LAST_ERROR_INFO:
        if(!a[0])return WA_INVALIDARG;
        zero((void *)a[0],0x20c);return 0;
    case WC_WIA_VALIDATE:
        return M1136WiaValidate(state,wia,(void *)a[0],(int32_t)(uint32_t)a[1],(uint32_t)a[2],(const struct wa_propspec *)a[3],(int32_t *)a[4]);
    case WC_WIA_INIT_PROPERTIES: {
        struct provider *p=provider;if(!p)return WA_UNEXPECTED;
        int32_t hr=wi_initialize(&p->item_properties,(void *)a[0],(int32_t)(uint32_t)a[1],(int32_t *)a[2],module_handle!=NULL);
        if(p->item_properties.blocked)state->blocked=1;
        return hr;
    }
    case WC_WIA_INITIALIZE:case WC_WIA_COMMAND:case WC_WIA_UNINITIALIZE:case WC_WIA_FREE_CONTEXT:case WC_WIA_LOCK:case WC_WIA_UNLOCK: {
        struct provider *p=provider;if(!p)return WA_UNEXPECTED;struct wt_state *s=&p->tree;int32_t hr;
        if(op==WC_WIA_INITIALIZE)hr=wt_initialize(s,wia,(void *)a[0],(const uint16_t *)a[2],(const uint16_t *)a[3],(void *)a[4],(void **)a[6],(void **)a[7],(int32_t *)a[8]);
        else if(op==WC_WIA_COMMAND)hr=wt_command(s,wia,(void *)a[0],(const struct wa_guid *)a[2]);
        else if(op==WC_WIA_UNINITIALIZE)hr=wt_uninitialize(s,(void *)a[0]);
        else if(op==WC_WIA_FREE_CONTEXT)hr=wt_free_context(s,(struct wt_item_context *)a[1]);
        else hr=wt_lock(s,(void *)a[0],(int32_t *)a[2],op==WC_WIA_LOCK);
        if(s->blocked)state->blocked=1;
        return hr;
    }
    case WC_WIA_FORMATS: {
        struct provider *p=provider;struct wf_state *s=p?&p->formats:NULL;
        int32_t hr=wf_get(s,(void *)a[0],(int32_t)(uint32_t)a[1],(int32_t *)a[2],(void **)a[3],(int32_t *)a[4]);
        if(s && s->blocked)state->blocked=1;
        return hr;
    }
    case WC_WIA_CAPABILITIES: {
        struct provider *p=provider;struct wcap_state *s=p?&p->capabilities:NULL;
        int32_t hr=wcap_get(s,(void *)a[0],(int32_t)(uint32_t)a[1],(int32_t *)a[2],(void **)a[3],(int32_t *)a[4]);
        if(s && s->blocked)state->blocked=1;
        return hr;
    }
    case WC_WIA_READ_PROPERTIES:
        return !a[0] || !a[3] || !a[4]?WA_INVALIDARG:0;
    case WC_WIA_PNP:return a[0]?0:WA_INVALIDARG;
    /* Original unsupported methods and unresolved integration both return
     * E_NOTIMPL, rather than reporting an initialized tree or acquired image.
     * Other acquisition profiles and unported operations still need ports.
     * Software item properties do not prove hardware initialization or image
     * acquisition, and have not been executed on Windows.
     */
    default:return WC_NOTIMPL;
    }
}
int32_t WA_CALL DllGetClassObject(const struct wa_guid *clsid,const struct wa_guid *iid,void **out) {
    static const struct wc_backend backend={NULL,allocate,deallocate,initialize,dispose,dispatch,thread_id};
    return wc_get_class_object(&backend,clsid,iid,out);
}
int32_t WA_CALL DllCanUnloadNow(void) {return wc_can_unload();}
int32_t WA_CALL DllRegisterServer(void) {return 0;}
int32_t WA_CALL DllUnregisterServer(void) {return 0;}
int WA_CALL wc_dll_entry(void *module,uint32_t reason,void *reserved) {
    (void)reserved;if(reason==1) {module_handle=module;(void)DisableThreadLibraryCalls(module);}return 1;
}
