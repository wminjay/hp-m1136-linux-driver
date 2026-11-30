/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_LANGUAGE_MONITOR_BASE_H
#define M1136_LANGUAGE_MONITOR_BASE_H
#include <stdint.h>
#include <stddef.h>
#if defined(LM_TEST_API)
#define LM_CALL
#define LM_IMPORT
#elif defined(_WIN32) && (defined(_M_IX86) || defined(_M_X64))
#define LM_CALL __stdcall
#define LM_IMPORT __declspec(dllimport)
#else
#error "Windows x86/x64 or synthetic tests required"
#endif
struct lm_monitor;
struct lm_port_opener {
    int (LM_CALL *open)(void *,const uint16_t *,void **);
    void *monitor;
};
struct lm_timeouts {uint32_t read_interval,read_multiplier,read_constant,write_multiplier,write_constant;};
struct lm_monitor {
    int (LM_CALL *enum_ports)(const uint16_t *,uint32_t,void *,uint32_t,uint32_t *,uint32_t *);
    int (LM_CALL *open)(const uint16_t *,void **);
    int (LM_CALL *open_ex)(const uint16_t *,const uint16_t *,void **,const struct lm_monitor *);
    int (LM_CALL *start)(void *,const uint16_t *,uint32_t,uint32_t,const void *);
    int (LM_CALL *write)(void *,const void *,uint32_t,uint32_t *);
    int (LM_CALL *read)(void *,void *,uint32_t,uint32_t *);
    int (LM_CALL *end)(void *);
    int (LM_CALL *close)(void *);
    int (LM_CALL *add)(const uint16_t *,void *,const uint16_t *);
    int (LM_CALL *add_ex)(const uint16_t *,uint32_t,void *,const uint16_t *);
    int (LM_CALL *configure)(const uint16_t *,void *,const uint16_t *);
    int (LM_CALL *remove)(const uint16_t *,void *,const uint16_t *);
    int (LM_CALL *data)(void *,uint32_t,const uint16_t *,const void *,uint32_t,void *,uint32_t,uint32_t *);
    int (LM_CALL *timeouts)(void *,const struct lm_timeouts *,uint32_t);
};
/* The acquired common base keeps the older 13-slot table internally; NT
 * providers insert AddPortEx at slot 9 and move data/timeouts by one slot.
 * Modern headers additionally append Xcv callbacks, beyond this package's
 * 14-slot advertised prefix. They are not consumed here.
 */
struct lm_monitor_legacy {
    int (LM_CALL *enum_ports)(const uint16_t *,uint32_t,void *,uint32_t,uint32_t *,uint32_t *);
    int (LM_CALL *open)(const uint16_t *,void **);
    int (LM_CALL *open_ex)(const uint16_t *,const uint16_t *,void **,const struct lm_monitor *);
    int (LM_CALL *start)(void *,const uint16_t *,uint32_t,uint32_t,const void *);
    int (LM_CALL *write)(void *,const void *,uint32_t,uint32_t *);
    int (LM_CALL *read)(void *,void *,uint32_t,uint32_t *);
    int (LM_CALL *end)(void *);
    int (LM_CALL *close)(void *);
    int (LM_CALL *add)(const uint16_t *,void *,const uint16_t *);
    int (LM_CALL *configure)(const uint16_t *,void *,const uint16_t *);
    int (LM_CALL *remove)(const uint16_t *,void *,const uint16_t *);
    int (LM_CALL *data)(void *,uint32_t,const uint16_t *,const void *,uint32_t,void *,uint32_t,uint32_t *);
    int (LM_CALL *timeouts)(void *,const struct lm_timeouts *,uint32_t);
};
struct lm_monitor_ex {uint32_t bytes;struct lm_monitor monitor;};
struct lm_doc1 {const uint16_t *name,*output,*type;};
struct lm_doc2 {struct lm_doc1 info;uint32_t mode,job;};
enum {LM_UNICODE=1,LM_NT=2,LM_LEGACY_STATUS=4,LM_MAGIC=0x5a4c4d};
struct lm_backend {
    void *context;
    void (*set_error)(void *,uint32_t);
    uint32_t (*thread)(void *);
    int (*open_printer)(void *,const uint16_t *,int,void **);
    int (*close_printer)(void *,void *);
    int (*set_job)(void *,void *,uint32_t,uint32_t,int);
    int (*copy_name)(void *,const uint16_t *,int,char *,uint32_t);
};
/* Caller-owned, fresh zeroed state; keep backend/context and this state alive
 * on blocked results. This is the acquired monitor's BASE port layer, before
 * its PJL/status/thread overrides. It is not a registered language monitor.
 * Calls must be serialized. Failed writes are not retried; lower error returns
 * with an unknown output handle or failed owned-handle cleanup block the state.
 */
struct lm_state {
    uint32_t magic,flags,busy,blocked,output_uncertain,job,owner_thread,channel_thread,suppress_sent;
    struct lm_backend backend;struct lm_monitor lower;void *port,*printer,*status_printer;
    uint32_t port_owned,printer_owned,status_owned;int last_end_result,last_set_job_result;
    char printer_name[260];
};
/* lower is lm_monitor for LM_NT, otherwise lm_monitor_legacy. */
int LM_CALL lm_base_open(struct lm_state *,const struct lm_backend *,const void *,const uint16_t *,const uint16_t *,uint32_t);
int LM_CALL lm_base_open_monitor2(struct lm_state *,const struct lm_backend *,const struct lm_monitor *,const uint16_t *,const uint16_t *,const struct lm_port_opener *);
int LM_CALL lm_base_start(struct lm_state *,const uint16_t *,uint32_t,uint32_t,const void *);
int LM_CALL lm_base_write(struct lm_state *,const void *,uint32_t,uint32_t *);
int LM_CALL lm_base_read(struct lm_state *,void *,uint32_t,uint32_t *);
int LM_CALL lm_base_end(struct lm_state *);
int LM_CALL lm_base_close(struct lm_state *);
int LM_CALL lm_base_data(struct lm_state *,uint32_t,const uint16_t *,const void *,uint32_t,void *,uint32_t,uint32_t *);
_Static_assert(sizeof(struct lm_monitor)==14*sizeof(void *) && offsetof(struct lm_monitor,open_ex)==2*sizeof(void *) && offsetof(struct lm_monitor,data)==12*sizeof(void *),"Acquired NT MONITOR prefix ABI");
_Static_assert(sizeof(struct lm_monitor_legacy)==13*sizeof(void *) && offsetof(struct lm_monitor_legacy,data)==11*sizeof(void *),"Common legacy monitor ABI");
_Static_assert(sizeof(struct lm_monitor_ex)==(sizeof(void *)==4?60:120) && offsetof(struct lm_monitor_ex,monitor)==sizeof(void *),"MONITOREX ABI");
_Static_assert(sizeof(struct lm_doc1)==3*sizeof(void *) && sizeof(struct lm_doc2)==3*sizeof(void *)+8 && offsetof(struct lm_doc2,mode)==3*sizeof(void *),"DOC_INFO_1/2 ABI");
#endif
