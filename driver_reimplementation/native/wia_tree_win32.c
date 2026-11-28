/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_tree_win32.h"
_Static_assert(sizeof(struct wt_item_vtable)==16*sizeof(void *) && offsetof(struct wt_item_vtable,full_name)==5*sizeof(void *) && offsetof(struct wt_item_vtable,add)==7*sizeof(void *) && offsetof(struct wt_item_vtable,unlink)==8*sizeof(void *),"IWiaDrvItem ABI");
_Static_assert(offsetof(struct wt_device_vtable,lock)==10*sizeof(void *) && offsetof(struct wt_device_vtable,unlock)==11*sizeof(void *),"IStiDevice used ABI prefix");
_Static_assert(sizeof(struct wt_item_context)==(sizeof(void *)==4?28:40) && offsetof(struct wt_item_context,filename)==(sizeof(void *)==4?20:24) && offsetof(struct wt_item_context,initialized)==(sizeof(void *)==4?24:32),"private item context ABI");
static uint16_t *duplicate(void *c,const uint16_t *text) {(void)c;return SysAllocString(text);}
static uint16_t *string(void *c,uint32_t n) {(void)c;return SysAllocStringLen(NULL,n);}
static void free_string(void *c,uint16_t *p) {(void)c;SysFreeString(p);}
static int32_t create(void *c,uint32_t flags,const uint16_t *name,const uint16_t *full,void *driver,uint32_t bytes,struct wt_item_context **context,void **out) {
    (void)c;struct wt_item *item=NULL;void *ctx=NULL;
    int32_t hr=wiasCreateDrvItem((int32_t)flags,name,full,driver,(int32_t)bytes,context?&ctx:NULL,&item);
    if(context)*context=ctx;
    *out=item;return hr;
}
static int32_t full_name(void *c,void *item,uint16_t **out) {(void)c;struct wt_item *p=item;return p->vt->full_name(p,out);}
static int32_t add(void *c,void *item,void *parent) {(void)c;struct wt_item *p=item;return p->vt->add(p,parent);}
static int32_t unlink(void *c,void *item,uint32_t flags) {(void)c;struct wt_item *p=item;return p->vt->unlink(p,(int32_t)flags);}
static int release(void *c,void *item) {(void)c;struct wt_item *p=item;(void)p->vt->release(p);return 0;}
int32_t wt_win32_notify(void *c,void *item,const struct wa_guid *event) {
    (void)c;uint16_t *full=NULL,*id=NULL;void *root=NULL;
    int32_t hr=wiasReadPropStr(item,0x1003,&full,NULL,1);
    if(hr>=0)hr=wiasGetRootItem(item,&root);
    if(hr>=0)hr=wiasReadPropStr(root,2,&id,NULL,1);
    if(hr>=0)hr=wiasQueueEvent(id,event,full);
    if(full)SysFreeString(full);
    if(id)SysFreeString(id);
    return hr;
}
static int32_t lock(void *c,void *device,uint32_t timeout) {(void)c;struct wt_device *d=device;return d->vt->lock(d,timeout);}
static int32_t unlock(void *c,void *device) {(void)c;struct wt_device *d=device;return d->vt->unlock(d);}
void wt_win32_configure(struct wt_state *s) {
    const struct wt_services services={NULL,duplicate,string,free_string,create,full_name,add,unlink,release,wt_win32_notify,lock,unlock};wt_configure(s,&services);
}
