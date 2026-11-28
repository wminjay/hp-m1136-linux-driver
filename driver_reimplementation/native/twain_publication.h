/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_PUBLICATION_H
#define M1136_TWAIN_PUBLICATION_H
#include "twain_core.h"
struct tp_guard {void *context;int (*enter)(void *);void (*leave)(void *);};
struct tp_slot {struct tw_page_slot image;uint32_t sequence;};
struct tp_channel {
    struct tp_slot *slots;struct tp_guard guard;
    void *release_context;int (*release)(void *,const struct tw_page *);
    uint32_t capacity,head,count,bytes,owner,session,generation,revision,sequence;
    uint16_t more,ended,uncertain;
};
/* Fresh channel and non-overlapping caller slots1..65535. Guards serialize all
 * producer/consumer accesses and return normally; a failed enter yields
 * UNCERTAIN without touching unlocked shared state. Successful publish hands
 * one lease to the channel; rejection leaves it with the producer. Pixels are
 * immutable until release, and accepted leases must not be republished while
 * another owner holds them. Ready pixels share64MiB of channel storage.
 * receive transfers a fitting FIFO page plus a coherent metadata snapshot.
 * discard requires a settled producer and invokes release under the guard;
 * release cannot reenter it. Unknown release retains failed/unvisited entries.
 * The channel owns only ready leases; received leases belong to Source.
 * All callback code/contexts and slots remain alive through retirement. */
uint16_t tp_initialize(struct tp_channel *,struct tp_slot *,uint32_t,const struct tp_guard *,
    uint32_t owner,uint32_t session,uint32_t generation,int (*release)(void *,const struct tw_page *),void *);
uint16_t tp_publish(struct tp_channel *,const struct tw_page *,const struct tw_palette *);
uint16_t tp_state(struct tp_channel *,uint16_t more,uint16_t ended);
uint16_t tp_receive(struct tp_channel *,uint32_t byte_room,struct tw_stream_update *);
uint16_t tp_discard(struct tp_channel *);
uint16_t tp_idle(struct tp_channel *,int *);
#endif
