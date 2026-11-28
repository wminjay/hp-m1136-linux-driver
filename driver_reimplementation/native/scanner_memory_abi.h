#ifndef M1136_MEMORY_ABI_H
#define M1136_MEMORY_ABI_H
/* Device-free C ABI. Fixed-width scalars; no pthread structs or Python callbacks.
 * Resource and I/O providers are SYNTHETIC. Not a USB/Windows driver ABI. */
#include <stdint.h>
#define NB_ABI 0x4e420001u
#define NB_WORDS 10u
uint32_t nb_abi(void);
int nb_create(uint64_t *id);
int nb_claim(uint64_t id,uint32_t timeout_ms);
int nb_lease(uint64_t id); /* 0 absent, 1 complete held path, 2 partial/unknown. */
int nb_bind(uint64_t id,uint64_t seq,uint32_t direction,uint32_t limit);
int nb_start(uint64_t id,uint64_t seq,const void *data,uint32_t length,
             uint32_t known,uint64_t count,uint32_t status,uint32_t hold,uint32_t honor_cancel);
/* words: submitted,joined,callback_returned,join_error,expired,cancel_requested,
          count_known,count,count_valid,status. Status sign-extended to uint64. */
int nb_observe(uint64_t id,uint64_t seq,uint32_t timeout_ms,uint64_t *words,uint32_t nwords);
int nb_copy(uint64_t id,uint64_t seq,void *dest,uint32_t capacity,uint64_t *copied);
int nb_cancel(uint64_t id,uint64_t seq);
int nb_unblock(uint64_t id,uint64_t seq); /* Explicit test gate, NOT device recovery. */
int nb_finish(uint64_t id,uint64_t seq); /* Only after caller preserved the result. */
int nb_stats(uint64_t id,uint64_t *words,uint32_t nwords); /* submits, reads, writes, cancels */
int nb_close(uint64_t id,uint32_t timeout_ms); /* Retains a closed metadata record. */
int nb_forget(uint64_t id); /* Frees closed metadata only; idempotent. */
uint64_t nb_registry_count(void);
int nb_wait_empty(uint32_t timeout_ms); /* Native transfer allocations, not registry/library pin. */
#endif
