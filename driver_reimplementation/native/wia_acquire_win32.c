/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_acquire_win32.h"
WA_IMPORT void *WA_CALL GetProcessHeap(void);
WA_IMPORT void *WA_CALL HeapAlloc(void *,uint32_t,size_t);
WA_IMPORT int WA_CALL HeapFree(void *,uint32_t,void *);
WA_IMPORT int32_t WA_CALL wiasReadMultiple(void *,uint32_t,const struct wa_propspec *,struct wa_variant *,struct wa_variant *);
WA_IMPORT int32_t WA_CALL PropVariantClear(struct wa_variant *);
const struct wa_guid wq_callback_iid={0xa9d2ee89,0x2ce5,0x4ff0,{0x8a,0xdb,0xc9,0x61,0xd1,0xd7,0x74,0xca}};
static void *allocate(void *c,uint32_t n) {(void)c;void *h=GetProcessHeap();return h?HeapAlloc(h,0,n):NULL;}
static int release(void *c,void *p) {(void)c;return HeapFree(GetProcessHeap(),0,p)?0:1;}
static int32_t category(void *c,void *item,struct wa_guid *g) {(void)c;return wiasReadPropGuid(item,0x101d,g,NULL,1);}
static int32_t multiple(void *c,void *item,uint32_t n,const struct wa_propspec *p,struct wa_variant *v) {(void)c;return wiasReadMultiple(item,n,p,v,NULL);}
static int32_t clear(void *c,struct wa_variant *v) {(void)c;return PropVariantClear(v);}
static int32_t read_long(void *c,void *item,uint32_t id,int32_t *out) {(void)c;return wiasReadPropLong(item,id,out,NULL,1);}
static int32_t write_long(void *c,void *item,uint32_t id,int32_t value) {(void)c;return wiasWritePropLong(item,id,value);}
static int32_t read_string(void *c,void *item,uint32_t id,uint16_t **out) {(void)c;return wiasReadPropStr(item,id,out,NULL,1);}
static void free_string(void *c,uint16_t *p) {(void)c;SysFreeString(p);}
static int32_t query(void *c,void *identity,void **out) {(void)c;struct wq_unknown *u=identity;return u->vt->query(identity,&wq_callback_iid,out);}
static int32_t next(void *c,void *callback,const uint16_t *name,const uint16_t *full,void **out) {(void)c;struct wq_callback *p=callback;return p->vt->next(p,0,name,full,out);}
static int32_t message(void *c,void *callback,const struct wq_params *info) {(void)c;struct wq_callback *p=callback;return p->vt->message(p,0,info);}
static int32_t write(void *c,void *stream,const void *data,uint32_t n,uint32_t *actual) {(void)c;struct wq_stream *p=stream;return p->vt->write(p,data,n,actual);}
static int release_interface(void *c,void *identity) {(void)c;struct wq_unknown *p=identity;(void)p->vt->release(p);return 0;}
void wq_win32_configure(struct wq_state *s) {s->services=(struct wq_services){NULL,allocate,release,category,multiple,clear,read_long,write_long,read_string,free_string,query,next,message,write,release_interface,cp_acquire,cp_release};}
