/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WIA_ITEM_ACTIONS_H
#define M1136_WIA_ITEM_ACTIONS_H
#include "wia_tree.h"
struct wm_services {
    void *context;
    int32_t (*read_category)(void *,void *,struct wa_guid *);
    /* Success supplies one explicitly owned reference. The Win32 adapter
       obtains it with AddRef, without guessing WIASERVC output ownership. */
    int32_t (*get_item)(void *,void *,void **);
    int32_t (*private_context)(void *,void *,struct wt_item_context **);
    /* Zero consumes one owned reference, independently of remaining refs. */
    int (*release_item)(void *,void *);
    int (*delete_file)(void *,const uint16_t *);
    int32_t (*notify)(void *,void *,const struct wa_guid *);
};
/* Serialized, non-reentrant calls. The service owns private item contexts and
 * filename BSTRs. A failed get with a nonnull output has unknown ownership;
 * retain it and block, rather than Release an unproven reference. */
struct wm_state {struct wm_services services;void *held;uint32_t owned,busy,blocked;};
extern const struct wa_guid wm_item_deleted;
int32_t wm_write(struct wm_state *,void *,int32_t,void *,int32_t *);
int32_t wm_delete(struct wm_state *,void *,int32_t,int32_t *);
int wm_close(struct wm_state *);
#endif
