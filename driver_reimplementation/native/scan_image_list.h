/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCAN_IMAGE_LIST_H
#define M1136_SCAN_IMAGE_LIST_H
#include <stddef.h>
#include <stdint.h>
struct sil_list {void **items;uint32_t count,capacity;int32_t current;uint16_t uncertain;};
/* Independent scanned-image vector contract. Caller owns fresh list/storage
 * and serializes access. Capacity1..65535, or0 with NULL storage. NULL image
 * tokens are allowed. There is no allocator, OS access or retained global
 * state; only active entries are part of the contract, not SDK vector ABI. */
uint16_t sil_initialize(struct sil_list *,void **,uint32_t);
/* Append increments current, even when it did not point at the old tail.
 * An exhausted caller budget returns LOWMEMORY2 without mutation. */
uint16_t sil_add(struct sil_list *,void *);
/* UINT32_MAX lookup means current. Empty/no selection succeeds with NULL;
 * an explicit nonempty out-of-range lookup returns BADVALUE10 atomically
 * instead of reproducing the original C++ exception boundary. */
uint16_t sil_get(const struct sil_list *,uint32_t,void **);
uint16_t sil_first(const struct sil_list *,void **);
uint16_t sil_select(struct sil_list *,int32_t);
/* Pop transfers token ownership without disposing it, shifts active entries,
 * and makes current=-1 when old current<1, otherwise decrements it. */
uint16_t sil_pop(struct sil_list *,void **);
/* Reset disposes non-NULL entries in order. NULL callback disowns borrowed
 * tokens without freeing them. Callback0 means released ownership is known;
 * failure quarantines the list and returns OPERATIONERROR5. Already released
 * entries stay retired; failed/unvisited entries are not retried. Callback
 * must not reenter this list. No further operation on a quarantined list. */
uint16_t sil_reset(struct sil_list *,int (*)(void *,void *),void *);
#endif
