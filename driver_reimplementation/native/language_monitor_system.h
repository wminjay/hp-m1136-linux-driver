/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_LANGUAGE_MONITOR_SYSTEM_H
#define M1136_LANGUAGE_MONITOR_SYSTEM_H
#include "language_monitor_end.h"
#include "language_monitor_stream_win32.h"
#include <stdatomic.h>
struct lmn_cs {void *debug;int32_t lock_count,recursion;void *thread,*semaphore;uintptr_t spin;};
struct lmn_job1 {uint32_t job;void *printer,*machine,*user,*document,*type,*text;uint32_t status,priority,position,pages,printed;struct lms_time submitted;};
struct lmn_job2 {uint32_t job;void *printer,*machine,*user,*document,*notify,*type,*processor,*parameters,*driver,*devmode,*text,*security;uint32_t status,priority,position,start,until,pages,bytes;struct lms_time submitted;uint32_t time,printed;};
struct lmn_printer2 {void *server,*printer,*share,*port,*driver,*comment,*location,*devmode,*separator,*processor,*type,*parameters,*security;uint32_t attributes,priority,default_priority,start,until,status,jobs,ppm;};
LM_IMPORT void *LM_CALL LocalAlloc(uint32_t,size_t);
LM_IMPORT void *LM_CALL LocalFree(void *);
LM_IMPORT uint16_t LM_CALL GetSystemDefaultLangID(void);
LM_IMPORT int LM_CALL SetEvent(void *);
LM_IMPORT int LM_CALL InitializeCriticalSectionAndSpinCount(struct lmn_cs *,uint32_t);
LM_IMPORT void LM_CALL EnterCriticalSection(struct lmn_cs *);
LM_IMPORT void LM_CALL LeaveCriticalSection(struct lmn_cs *);
LM_IMPORT void LM_CALL DeleteCriticalSection(struct lmn_cs *);
/* Actual IPC/UI ownership remains with the native broker to be connected.
 * broadcast: positive=at least one delivery, zero=no delivery, negative=unknown
 * cleanup. job_signal has the same convention. No silent success callbacks.
 */
struct lmn_callbacks {
    void *context;
    int (*listener_close)(void *,void *);
    int (*broadcast)(void *,const uint32_t *,uint32_t);
    int (*job_signal)(void *,uint32_t);
    void (*ui_notify)(void *,void *,uint32_t);
};
struct lmn_config {
    uint32_t outstanding,os_major,notifications,port_id,query_budget;
    void *all_done,*listener,*ui_target;
    struct lmn_callbacks callbacks;
    uint32_t completion_policy;
};
enum {LMN_PORT_MAGIC=0x4c4d4e50,LMN_MAGIC=0x4c4d4e31,LMN_QUERY_LIMIT=16*1024*1024,
      LMN_COUNT_EACH=0,LMN_COUNT_ONCE=1};
/* Owns CS only; other handles/callbacks are borrowed. Outstanding arithmetic
 * follows original uint32 wrap in COUNT_EACH. COUNT_ONCE consumes one admitted
 * count per lmn_state; duplicate completion calls keep their control effects
 * but do not debit or signal/close the count-zero lifecycle twice. The policy
 * is immutable after initialization. Only a debit reaching zero signals all_done.
 * Keep port/code/broker resident until all bindings and pending jobs settle.
 */
struct lmn_port {
    uint32_t magic,blocked,cs_owned,busy,active,os_major,notifications,port_id,current_job,named_job,query_budget;
    _Atomic(uint32_t) outstanding;
    struct lmn_cs cs;void *all_done,*listener,*ui_target;struct lmn_callbacks callbacks;
    char printer_name[260];
    uint32_t completion_policy;
};
/* Serialized single EndDoc binding. Failed owned handle/free is retained and
 * blocks use; do not replay completion after any partial side effects. Job id
 * is snapshotted; status notifications intentionally use port's current job.
 * Native worker/queue/IPC and StartDoc accounting are not supplied here.
 */
struct lmn_state {
    uint32_t magic,busy,blocked,job,aux_owned,buffer_bytes,last_error,last_command_result,completion_step,completion_count,cleanup_failed;
    struct lmn_port *port;struct lme_state *end;
    void *aux,*buffer;
    struct lme_services delegate,services;
    uint32_t counter_consumed;
};
int LM_CALL lmn_port_initialize(struct lmn_port *,const char *,const struct lmn_config *);
int LM_CALL lmn_port_close(struct lmn_port *);
int LM_CALL lmn_configure(struct lmn_state *,struct lme_state *,struct lms_state *,struct lmn_port *,const struct lme_services *,const char *);
int LM_CALL lmn_detach(struct lmn_state *);
int LM_CALL lmn_complete(struct lmn_state *,uint32_t);
_Static_assert(sizeof(struct lmn_cs)==(sizeof(void *)==4?24:40),"CRITICAL_SECTION ABI");
_Static_assert(sizeof(struct lmn_job1)==(sizeof(void *)==4?64:96)&&offsetof(struct lmn_job1,status)==(sizeof(void *)==4?28:56),"JOB_INFO_1 ABI");
_Static_assert(sizeof(struct lmn_job2)==(sizeof(void *)==4?104:160)&&offsetof(struct lmn_job2,status)==(sizeof(void *)==4?52:104),"JOB_INFO_2 ABI");
_Static_assert(sizeof(struct lmn_printer2)==(sizeof(void *)==4?84:136)&&offsetof(struct lmn_printer2,jobs)==(sizeof(void *)==4?76:128),"PRINTER_INFO_2 ABI");
_Static_assert(sizeof(_Atomic(uint32_t))==4,"Completion counter ABI");
#endif
