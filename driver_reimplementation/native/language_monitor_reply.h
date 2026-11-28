/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_LANGUAGE_MONITOR_REPLY_H
#define M1136_LANGUAGE_MONITOR_REPLY_H
#include "language_monitor_base.h"
enum {LMP_MAGIC=0x4c4d5231,LMP_CAPACITY=4096,LMP_DONE=1,LMP_SYNC=2};
struct lmp_map {uint32_t code,mask,reserved[2];};
struct lmp_status {uint32_t code,severity,mask;};
/* Effects return >0 success, 0 ordinary failure/no recipient, <0 uncertain
 * ownership or fatal backend error. Uncertainty blocks reuse. Payloads are
 * borrowed for the callback; an asynchronous owner must copy them now.
 */
struct lmp_effects {
    void *context;
    int (*read_setting)(void *,const char *,uint32_t *);
    int (*write_setting)(void *,const char *,uint32_t);
    int (*notify)(void *,uint32_t,uint32_t,const void *,uint32_t);
    int (*online)(void *,int);
    int (*pending_job)(void *,uint32_t,uint32_t);
    int (*deleting)(void *);
    int (*events)(void *,uint32_t);
    int (*status)(void *,uint32_t,uint32_t);
    int (*store_report)(void *,const char *,const void *,uint32_t);
    int (*class_hook)(void *,const char *,uint32_t);
    int (*status_gate)(void *);
};
/* One reader owns this state. Publish snapshots through the reader owner;
 * do not mutate it from EndDoc concurrently. A batch is one original ReadPort
 * result: embedded NUL becomes '!', FF terminates frames, an unterminated tail
 * is discarded as in the acquired worker. All complete frames in a batch run
 * even after one asks the reader to exit. No original unsafe overlap memcpy.
 */
struct lmp_state {
    uint32_t magic,busy,blocked,default_hook,current_job,named_job,wait_job,stop_after_end;
    uint32_t offline,cancel_requested,exit_requested,frames,batches,replaced_nul,dropped_tail;
    uint32_t ordinary_failures,rejected_tokens,last_kind,run_reason,last_error,unprocessed_offset,unprocessed_bytes;
    struct lmp_status last_status;
    const struct lmp_map *custom;uint32_t custom_count;struct lmp_effects effects;
    char service_id[16],language[64],duplex[64],quiet[64],power_save[64],power_down[64];
    char sync_end[32],sync_wait[32],frame[LMP_CAPACITY],raw[LMP_CAPACITY];
};
int LM_CALL lmp_initialize(struct lmp_state *,const struct lmp_effects *,const struct lmp_map *,uint32_t);
int LM_CALL lmp_frame(struct lmp_state *,const void *,uint32_t);
int LM_CALL lmp_batch(struct lmp_state *,const void *,uint32_t);
/* Internal read-pump entry; caller already holds busy. */
int lmp_batch_locked(struct lmp_state *,const void *,uint32_t);
int LM_CALL lmp_status_map(uint32_t,const struct lmp_map *,uint32_t,struct lmp_status *);
uint32_t LM_CALL lmp_duplex(const char *);
typedef int (*lmp_property_visitor)(void *,const char *,const char *,uint32_t,const char *,uint32_t);
/* The original profile parser's whitespace, literal ' = ', CRLF and
 * MARSLOGEND rules, with borrowed spans rather than buffer mutation. Storage
 * versions/encryption and Windows profile I/O remain a separate owner.
 */
int LM_CALL lmp_properties(const void *,uint32_t,const char *,lmp_property_visitor,void *);
enum {LMP_MESSAGE_EXIT=1,LMP_STOP_REQUESTED=2,LMP_READ_FAILURE=3,LMP_READ_TIMEOUT=4,LMP_CALLBACK_FAILURE=5,LMP_OVERCOUNT=6};
struct lmp_input {
    void *context;
    int (*read)(void *,void *,uint32_t,uint32_t *);
    uint32_t (*error)(void *);
    uint32_t (*tick)(void *);
    void (*sleep)(void *,uint32_t);
    int (*stopping)(void *);
};
/* Portable core of the original reader loop. First read waits without timeout;
 * later zero-byte reads use read_seconds, uint32 strict elapsed comparison.
 * 995 becomes successful zero progress. poll_ms=0 means the original 50 ms.
 * Thread creation, cancellation/join, callbacks and queue ownership are not
 * implemented by this function. The owner must supply them and finite I/O.
 */
int LM_CALL lmp_run(struct lmp_state *,const struct lmp_input *,uint32_t,uint32_t,uint32_t *);
_Static_assert(sizeof(struct lmp_map)==16&&sizeof(struct lmp_status)==12,"Reply mapping ABI");
#endif
