/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_LANGUAGE_MONITOR_STREAM_H
#define M1136_LANGUAGE_MONITOR_STREAM_H
#include "language_monitor_base.h"
struct lms_time {uint16_t year,month,weekday,day,hour,minute,second,milliseconds;};
struct lms_settings {
    uint32_t density,jam_recovery,recent_change,duplex_offset,quiet_mode,auto_off_check,auto_off,tsunami41,power_down;
};
struct lms_job {uint32_t kind,reader_active,named_job,job_id,read_seconds,write_seconds;};
struct lms_plan {uint32_t bytes,named_job,offset[4],length[4];};
/* Exact default-class framing: UEL+LF, JOB/status header, settings, empty
 * optional suffix. Bounds failure leaves output untouched and reports size.
 * kind1 selects status/query commands; kind3 omits manufacturer settings.
 */
int LM_CALL lms_prefix(const struct lms_job *,const struct lms_settings *,const struct lms_time *,char *,uint32_t,struct lms_plan *);
struct lms_state;
struct lms_backend {
    void *context;
    uint32_t (*error)(void *);
    void (*set_error)(void *,uint32_t);
    uint32_t (*tick)(void *);
    int (*read_setting)(void *,struct lms_state *,const char *,uint32_t *);
    void (*local_time)(void *,struct lms_time *);
    /* Optional original-style startup hook: 0 advances, 1 returns success
     * with zero user bytes, other nonzero returns failure with zero bytes.
     * Callback may change phase, and owns any writes it performs.
     */
    int (*startup)(void *,struct lms_state *);
    int (*pump_shared)(void *,struct lms_state *);
    int (*cancel_job)(void *,struct lms_state *);
};
enum {LMS_MAGIC=0x4c4d5331};
/* Caller-owned single-job state, serialized and non-reentrant. Keep it, its
 * base and all code/backends resident after a blocked result. No auto replay.
 * reported, confirmed-port, discarded and shared-trigger counts are distinct.
 */
struct lms_state {
    uint32_t magic,phase,busy,blocked,output_uncertain,shared_active,cancel_requested;
    uint32_t prefix_ready,segment,segment_sent,last_io_error,cancel_calls;
    int last_shared_result;
    uint64_t confirmed_user,reported_user,confirmed_control,discarded_user,shared_user,confirmed_shared;
    struct lm_state *base;struct lms_backend backend;struct lms_job job;struct lms_plan plan;
    struct lms_settings settings;struct lms_time time;
    void *aux_handle;uint32_t aux_owned;
    char prefix[2048];
};
int LM_CALL lms_initialize(struct lms_state *,struct lm_state *,const struct lms_backend *,uint32_t,uint32_t,uint32_t);
int LM_CALL lms_write(struct lms_state *,const void *,uint32_t,uint32_t *);
int LM_CALL lms_read(struct lms_state *,void *,uint32_t,uint32_t *);
/* Shared pump's serialized write callback: caller already owns stream busy.
 * Uses the normal 4 KiB write/cancellation helper without PJL startup. */
int lms_shared_write_locked(struct lms_state *,const void *,uint32_t,uint32_t *);
/* Default startup implements the acquired class's registry/settings prefix. */
int lms_default_startup(void *,struct lms_state *);
_Static_assert(sizeof(struct lms_time)==16 && offsetof(struct lms_time,day)==6,"SYSTEMTIME ABI");
_Static_assert(sizeof(struct lms_settings)==36 && sizeof(struct lms_job)==24 && sizeof(struct lms_plan)==40,"Fixed PJL plan ABI");
#endif
