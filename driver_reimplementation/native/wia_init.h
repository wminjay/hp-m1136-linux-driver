/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WIA_INIT_H
#define M1136_WIA_INIT_H
#include "wia_tree.h"
#include "wia_services_win32.h"
struct wi_info {
    uint32_t flags;uint16_t type,reserved;
    union {
        double alignment[4];
        struct {int32_t min,nominal,max,step;} range;
        struct {int32_t count,nominal;void *values;} list;
        struct {int32_t count;struct wa_guid nominal;struct wa_guid *values;} guids;
        struct {int32_t nominal,bits;} flag;
    } valid;
};
struct wi_services {
    void *context;void *(*allocate)(void *,uint32_t);int (*release)(void *,void *);
    uint16_t *(*duplicate)(void *,const uint16_t *);void (*free_string)(void *,uint16_t *);
    int32_t (*read_long)(void *,void *,uint32_t,int32_t *);
    int32_t (*item_type)(void *,void *,int32_t *);
    int32_t (*private_context)(void *,void *,struct wt_item_context **);
    int32_t (*derived_context)(void *,void *,void **);
    int32_t (*read_guid)(void *,void *,uint32_t,struct wa_guid *);
    int32_t (*read_string)(void *,void *,uint32_t,uint16_t **);
    void (*uppercase)(void *,uint16_t *,uint32_t);
    int32_t (*names)(void *,void *,uint32_t,uint32_t *,const uint16_t **);
    int32_t (*values)(void *,void *,uint32_t,const struct wa_propspec *,const struct wa_variant *);
    int32_t (*attributes)(void *,void *,uint32_t,const struct wa_propspec *,const struct wi_info *);
};
struct wi_work;
/* Fresh zero storage, serialized non-reentrant calls. All publishing callbacks
 * borrow arrays synchronously. Successful release consumes the allocation;
 * failed release leaves it intact and blocks this state without retry. */
struct wi_state {struct wi_services services;struct wi_work *pending;uint32_t blocked;};
extern const struct wa_guid wi_category_root,wi_category_film;
int32_t wi_initialize(struct wi_state *,void *,int32_t,int32_t *,int);
int wi_close(struct wi_state *);
#endif
