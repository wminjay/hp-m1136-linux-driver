/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_LANGUAGE_MONITOR_END_H
#define M1136_LANGUAGE_MONITOR_END_H
#include "language_monitor_stream.h"
struct lme_state;
enum {LME_MAGIC=0x4c4d4531,LME_EVENT=0,LME_THREAD=1,LME_TIMEOUT=258};
/* Lifecycle services still need the native reader/queue owner. Queries return
 * 0/positive for false/true and negative on uncertainty. Other callbacks return
 * nonzero only on confirmed success. stop_reader must join before returning,
 * and retain live/unknown resources on failure; no TerminateThread contract.
 * wait follows Win32 result codes. A timeout is not thread termination.
 * defer owns a COPY of job metadata; stream/base may end while it is pending.
 */
struct lme_services {
    void *context;
    int (*offline)(void *,struct lme_state *); /* GetJob status bit 5; Win9x only */
    int (*deleting)(void *,struct lme_state *);
    int (*pending)(void *,struct lme_state *);
    int (*notify_deleting)(void *,struct lme_state *,uint32_t);
    int (*readback)(void *,struct lme_state *); /* optional original read hook */
    uint32_t (*wait)(void *,struct lme_state *,uint32_t,uint32_t);
    int (*reset)(void *,struct lme_state *);
    int (*stop_reader)(void *,struct lme_state *,int);
    int (*start_reader)(void *,struct lme_state *);
    int (*defer)(void *,struct lme_state *,uint32_t);
    int (*write_setting)(void *,struct lme_state *,const char *,uint32_t);
    uint16_t (*language_id)(void *,struct lme_state *);
    uint32_t (*random)(void *,struct lme_state *);
    int (*command)(void *,struct lme_state *,uint32_t);
    int (*complete)(void *,struct lme_state *,uint32_t);
    int (*release_buffers)(void *,struct lme_state *);
    int (*shared_end)(void *,struct lme_state *); /* required if shared active */
    int (*end_hook)(void *,struct lme_state *); /* override when use_default=0 */
};
struct lme_frame {uint32_t bytes,offset[3],length[3];};
/* Full EOJ wire frame: UEL+LF, EOJ or signed NAME, UEL without LF.
 * On small capacity, reports plan and leaves output untouched; no NUL written.
 */
int LM_CALL lme_eoj(const struct lms_job *,char *,uint32_t,struct lme_frame *);
/* Borrowed suffix must live through finish; NULL and empty are distinct in
 * original worker shutdown. Caller owns serialized port lifetime. Services
 * must synchronize reader updates to language with waits/joins. Keep state,
 * stream, base, code and services resident while blocked or reader_present.
 * Worker I/O must use its own lower-port owner, not serialized lms_read while
 * finish holds stream busy. Callbacks may publish private reader snapshots
 * into this state synchronously; workers must not mutate it concurrently.
 * legacy_platform defaults to zero; the original factory's Win9x test must
 * set it explicitly. Reader/queue/system lifecycle services are still external.
 */
struct lme_state {
    uint32_t magic,busy,blocked,finished,use_default,reader_present,engine_exit,wait_job;
    uint32_t deferred,hook_result,upper_result,base_result,completed_calls,command_calls;
    uint32_t initial_error,sync_active,control_sent,cleanup_failed,legacy_platform;
    struct lms_state *stream;struct lme_services services;
    const char *suffix;char language[64],sync_token[32];
    /* Optional synchronized reader-owner bridge. Called on the EndDoc caller
     * before control writes; workers must never read this state directly. */
    void *publish_context;int (*publish)(void *,struct lme_state *);
};
int LM_CALL lme_initialize(struct lme_state *,struct lms_state *,const struct lme_services *,const char *);
int LM_CALL lme_finish(struct lme_state *);
/* Called only inside serialized finish, as an injected EndDoc hook. */
int lme_default_end(void *,struct lme_state *);
/* Shared internal writer; requires stream->busy, counts control bytes. */
int lms_control_locked(struct lms_state *,const void *,uint32_t,uint32_t *);
_Static_assert(sizeof(struct lme_frame)==28,"EOJ frame ABI");
#endif
