/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WIA_FORMATS_H
#define M1136_WIA_FORMATS_H
#include "wia_properties.h"
struct wf_info {struct wa_guid format;int32_t tymed;};
struct wf_services {
    void *context;
    void *(*allocate)(void *,uint32_t);
    /* Nonzero means allocation is still retained; no retry is permitted. */
    int (*release)(void *,void *);
    int32_t (*item_type)(void *,void *,int32_t *);
    int32_t (*category)(void *,void *,struct wa_guid *);
};
/* Fresh zero-initialized storage. Serialized calls. Callbacks cannot reenter
 * this state. Returned arrays are borrowed until the next valid get or close;
 * callers never free them. A zero-count result may have a non-NULL pointer.
 */
struct wf_state {struct wf_services services;struct wf_info *formats;struct wa_guid *temporary;uint32_t count,blocked;};
extern const struct wa_guid wf_format_undefined;
int32_t wf_get(struct wf_state *,void *,int32_t,int32_t *,void **,int32_t *);
/* Zero only for known complete release; blocked states remain retained. */
int wf_close(struct wf_state *);
#endif
