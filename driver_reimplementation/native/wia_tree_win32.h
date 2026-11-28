/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WIA_TREE_WIN32_H
#define M1136_WIA_TREE_WIN32_H
#include "wia_com.h"
#include "wia_tree.h"
struct wt_item;
struct wt_item_vtable {
    int32_t (WA_CALL *query)(void *,const struct wa_guid *,void **);
    uint32_t (WA_CALL *add_ref)(void *);
    uint32_t (WA_CALL *release)(void *);
    int32_t (WA_CALL *flags)(void *,int32_t *);
    int32_t (WA_CALL *context)(void *,void **);
    int32_t (WA_CALL *full_name)(void *,uint16_t **);
    int32_t (WA_CALL *name)(void *,uint16_t **);
    int32_t (WA_CALL *add)(void *,struct wt_item *);
    int32_t (WA_CALL *unlink)(void *,int32_t);
    int32_t (WA_CALL *remove)(void *,int32_t);
    int32_t (WA_CALL *find)(void *,int32_t,const uint16_t *,struct wt_item **);
    int32_t (WA_CALL *find_child)(void *,const uint16_t *,struct wt_item **);
    int32_t (WA_CALL *parent)(void *,struct wt_item **);
    int32_t (WA_CALL *first_child)(void *,struct wt_item **);
    int32_t (WA_CALL *next_sibling)(void *,struct wt_item **);
    int32_t (WA_CALL *dump)(void *,uint16_t **);
};
struct wt_item {const struct wt_item_vtable *vt;};
/* Used IStiDevice prefix only. Reserved entries are never invoked. */
struct wt_device_vtable {struct wc_unknown_vtable unknown;void (WA_CALL *reserved[7])(void);int32_t (WA_CALL *lock)(void *,uint32_t);int32_t (WA_CALL *unlock)(void *);};
struct wt_device {const struct wt_device_vtable *vt;};
WA_IMPORT uint16_t *WA_CALL SysAllocStringLen(const uint16_t *,uint32_t);
WA_IMPORT int32_t WA_CALL wiasCreateDrvItem(int32_t,const uint16_t *,const uint16_t *,struct wc_wia *,int32_t,void **,struct wt_item **);
WA_IMPORT int32_t WA_CALL wiasGetRootItem(void *,void **);
WA_IMPORT int32_t WA_CALL wiasQueueEvent(const uint16_t *,const struct wa_guid *,const uint16_t *);
void wt_win32_configure(struct wt_state *);
int32_t wt_win32_notify(void *,void *,const struct wa_guid *);
#endif
