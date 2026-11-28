/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_item_actions_win32.h"
WA_IMPORT int WA_CALL DeleteFileW(const uint16_t *);
static int32_t read_category(void *c,void *item,struct wa_guid *out) {(void)c;return wiasReadPropGuid(item,0x101d,out,NULL,1);}
static int32_t get_item(void *c,void *item,void **out) {
    (void)c;struct wt_item *p=NULL;int32_t hr=wiasGetDrvItem(item,&p);
    if(hr>=0 && p)(void)p->vt->add_ref(p);
    *out=p;return hr;
}
static int32_t private_context(void *c,void *item,struct wt_item_context **out) {
    (void)c;struct wt_item *p=item;void *value=NULL;int32_t hr=p->vt->context(p,&value);*out=value;return hr;
}
static int release_item(void *c,void *item) {(void)c;struct wt_item *p=item;(void)p->vt->release(p);return 0;}
static int delete_file(void *c,const uint16_t *name) {(void)c;return DeleteFileW(name);}
void wm_win32_configure(struct wm_state *s) {s->services=(struct wm_services){NULL,read_category,get_item,private_context,release_item,delete_file,wt_win32_notify};}
