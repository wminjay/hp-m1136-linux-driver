/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_init_win32.h"
WA_IMPORT void *WA_CALL GetProcessHeap(void);
WA_IMPORT void *WA_CALL HeapAlloc(void *,uint32_t,size_t);
WA_IMPORT int WA_CALL HeapFree(void *,uint32_t,void *);
static void *allocate(void *c,uint32_t n) {(void)c;void *h=GetProcessHeap();return h?HeapAlloc(h,0,n):NULL;}
static int release(void *c,void *p) {(void)c;return HeapFree(GetProcessHeap(),0,p)?0:1;}
static uint16_t *duplicate(void *c,const uint16_t *text) {(void)c;return SysAllocString(text);}
static void free_string(void *c,uint16_t *p) {(void)c;SysFreeString(p);}
static int32_t read_long(void *c,void *item,uint32_t id,int32_t *out) {(void)c;return wiasReadPropLong(item,id,out,NULL,1);}
static int32_t item_type(void *c,void *item,int32_t *out) {(void)c;return wiasGetItemType(item,out);}
static int32_t private_context(void *c,void *item,struct wt_item_context **out) {
    (void)c;struct wt_item *driver_item=NULL;void *context=NULL;int32_t hr=wiasGetDrvItem(item,&driver_item);
    if(hr>=0) {
        if(driver_item) {(void)driver_item->vt->add_ref(driver_item);hr=driver_item->vt->context(driver_item,&context);(void)driver_item->vt->release(driver_item);}
        else hr=WA_UNEXPECTED;
    }
    *out=context;return hr;
}
static int32_t derived_context(void *c,void *item,void **out) {
    (void)c;struct wt_item *driver_item=NULL;uint16_t *name=NULL;int32_t hr=wiasGetDrvItem(item,&driver_item);
    int owned=hr>=0 && driver_item;
    if(owned)(void)driver_item->vt->add_ref(driver_item);
    if(hr>=0)hr=driver_item?driver_item->vt->full_name(driver_item,&name):WA_UNEXPECTED;
    if(hr>=0)hr=wiasGetContextFromName(item,0,name,out);
    if(name)SysFreeString(name);
    if(owned)(void)driver_item->vt->release(driver_item);
    return hr;
}
static int32_t read_guid(void *c,void *item,uint32_t id,struct wa_guid *out) {(void)c;return wiasReadPropGuid(item,id,out,NULL,1);}
static int32_t read_string(void *c,void *item,uint32_t id,uint16_t **out) {(void)c;return wiasReadPropStr(item,id,out,NULL,1);}
static void uppercase(void *c,uint16_t *text,uint32_t n) {(void)c;(void)CharUpperBuffW(text,n);}
static int32_t names(void *c,void *item,uint32_t n,uint32_t *ids,const uint16_t **text) {(void)c;return wiasSetItemPropNames(item,(int32_t)n,ids,text);}
static int32_t values(void *c,void *item,uint32_t n,const struct wa_propspec *specs,const struct wa_variant *v) {(void)c;return wiasWriteMultiple(item,n,specs,v);}
static int32_t attributes(void *c,void *item,uint32_t n,const struct wa_propspec *specs,const struct wi_info *info) {(void)c;return wiasSetItemPropAttribs(item,(int32_t)n,specs,info);}
void wi_win32_configure(struct wi_state *s) {s->services=(struct wi_services){NULL,allocate,release,duplicate,free_string,read_long,item_type,private_context,derived_context,read_guid,read_string,uppercase,names,values,attributes};}
