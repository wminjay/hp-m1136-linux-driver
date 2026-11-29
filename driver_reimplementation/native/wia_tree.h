/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WIA_TREE_H
#define M1136_WIA_TREE_H
#include "wia_properties.h"
#include <stdatomic.h>
struct wt_item_context {struct wa_guid category;uint32_t reserved;uint16_t *filename;int32_t initialized;};
struct wt_services {
    void *context;
    uint16_t *(*duplicate)(void *,const uint16_t *);
    uint16_t *(*string)(void *,uint32_t);
    void (*free_string)(void *,uint16_t *);
    int32_t (*create)(void *,uint32_t,const uint16_t *,const uint16_t *,void *,uint32_t,struct wt_item_context **,void **);
    int32_t (*full_name)(void *,void *,uint16_t **);
    int32_t (*add)(void *,void *,void *);
    int32_t (*unlink)(void *,void *,uint32_t);
    /* Zero consumes this owned COM reference; nonzero keeps it unresolved. */
    int (*release)(void *,void *);
    int32_t (*notify)(void *,void *,const struct wa_guid *);
    int32_t (*lock)(void *,void *,uint32_t);
    int32_t (*unlock)(void *,void *);
};
/* Fresh state, serialized calls, no recursive tree operations. Borrowed STI
 * and driver identities must remain live until the tree is discarded. Root outputs are borrowed;
 * no AddRef is performed, matching the studied minidriver. */
struct wt_state {
    struct wt_services services;atomic_uint_least32_t clients;
    void *root,*child,*sti;struct wt_item_context *pending_context;
    uint16_t *device_id,*root_name,*temporary[4];uint32_t feeder,blocked;
};
void wt_configure(struct wt_state *,const struct wt_services *);
int32_t wt_initialize(struct wt_state *,void *,void *,const uint16_t *,const uint16_t *,void *,void **,void **,int32_t *);
int32_t wt_command(struct wt_state *,void *,void *,const struct wa_guid *);
int32_t wt_uninitialize(struct wt_state *,void *);
int32_t wt_lock(struct wt_state *,void *,int32_t *,int);
int32_t wt_free_context(struct wt_state *,struct wt_item_context *);
/* Known complete cleanup only; blocked state keeps all remaining roots. */
int wt_close(struct wt_state *);
#endif
