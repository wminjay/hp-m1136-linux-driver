/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WIA_CAPABILITIES_H
#define M1136_WIA_CAPABILITIES_H
#include "wia_properties.h"
struct wcap_info {struct wa_guid *guid;uint32_t flags;uint16_t *name,*description,*icon;};
struct wcap_services {
    void *context;
    void *(*allocate)(void *,uint32_t);
    /* Nonzero preserves allocation; the caller blocks instead of retrying. */
    int (*release)(void *,void *);
    /* LoadStringW semantics: UTF-16, capacity in code units incl terminator,
     * nonnegative returned character count, zero for missing resource. */
    int32_t (*load_string)(void *,uint32_t,uint16_t *,int32_t);
};
/* Fresh zero-initialized state, serialized non-reentrant calls. All returned
 * records/pointees are driver-owned, borrowed until close. Once any record is
 * cached, subsequent get calls do not retry incomplete initialization.
 */
struct wcap_state {
    struct wcap_services services;struct wcap_info *entries,*pending;
    uint16_t *scratch,*replacement;uint32_t scratch_capacity,count,blocked;
};
extern const struct wa_guid wcap_connected,wcap_disconnected,wcap_tree_updated,wcap_synchronize;
/* flags bit0 commands, bit1 events; both means events followed by commands.
 * Original leaves *device_error untouched even on success. flags0 still
 * populates an empty cache but leaves output count/pointer untouched.
 */
int32_t wcap_get(struct wcap_state *,void *,int32_t,int32_t *,void **,int32_t *);
int wcap_close(struct wcap_state *);
#endif
