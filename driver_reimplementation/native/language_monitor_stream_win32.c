/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_stream_win32.h"
static void *resolve(const char *name) {
    void *first=GetModuleHandleA("WINSPOOL.DRV");
    if(first) {void *p=GetProcAddress(first,name);if(p)return p;}
    void *second=GetModuleHandleA("SPOOLSS");
    if(second) {void *p=GetProcAddress(second,name);if(p)return p;}
    SetLastError(first||second?127:126);return NULL;
}
static uint32_t get_error(void *ctx) {(void)ctx;return GetLastError();}
static void set_error(void *ctx,uint32_t code) {(void)ctx;SetLastError(code);}
static uint32_t tick(void *ctx) {(void)ctx;return GetTickCount();}
static void local_time(void *ctx,struct lms_time *out) {(void)ctx;GetLocalTime(out);}
static int open_aux(struct lms_state *s,uint32_t access) {
    if(s->aux_handle || s->aux_owned || s->blocked) {SetLastError(5023);return 0;}
    typedef int (LM_CALL *entry)(const char *,void **,const struct lms_printer_defaults *);
    entry fn=(entry)resolve("OpenPrinterA");if(!fn)return 0;
    struct lms_printer_defaults defaults={NULL,NULL,access};
    int ok=fn(s->base->printer_name,&s->aux_handle,&defaults);
    if(!ok) {if(s->aux_handle)s->blocked=1;return 0;}
    if(!s->aux_handle) {s->blocked=1;SetLastError(6);return 0;}
    s->aux_owned=1;return 1;
}
static int close_aux(struct lms_state *s) {
    typedef int (LM_CALL *entry)(void *);entry fn=(entry)resolve("ClosePrinter");
    if(!fn || !fn(s->aux_handle)) {s->blocked=1;return 0;}
    s->aux_handle=NULL;s->aux_owned=0;return 1;
}
static int read_setting(void *ctx,struct lms_state *s,const char *name,uint32_t *out) {
    (void)ctx;if(!open_aux(s,8))return 0;
    typedef uint32_t (LM_CALL *entry)(void *,const char *,uint32_t *,void *,uint32_t,uint32_t *);
    entry fn=(entry)resolve("GetPrinterDataA");uint32_t type=0,needed=0,value=0;
    uint32_t code=fn?fn(s->aux_handle,name,&type,&value,4,&needed):127;
    if(!code && (type!=4 || needed!=4))code=13;
    if(!close_aux(s))return 0;
    if(code) {SetLastError(code);return 0;}*out=value;return 1;
}
static int cancel_job(void *ctx,struct lms_state *s) {
    (void)ctx;if(!open_aux(s,0xf000c))return 0;
    typedef int (LM_CALL *entry)(void *,uint32_t,uint32_t,const void *,uint32_t);
    entry fn=(entry)resolve("SetJobA");int ok=fn?fn(s->aux_handle,s->job.job_id,0,NULL,3):0;
    uint32_t code=GetLastError();if(!close_aux(s))return 0;
    if(!ok)SetLastError(code);
    return ok;
}
static const struct lms_backend backend={NULL,get_error,set_error,tick,read_setting,local_time,lms_default_startup,NULL,cancel_job};
static int valid(struct lms_state *s) {if(s && s->magic==LMS_MAGIC)return 1;SetLastError(87);return 0;}
int LM_CALL lms_begin_win32(struct lms_state *s,struct lm_state *b,uint32_t kind,uint32_t reader,uint32_t named) {
    if(!s||!b||b->magic!=LM_MAGIC||!b->port_owned||!b->printer_owned) {SetLastError(87);return 0;}
    return lms_initialize(s,b,&backend,kind,reader,named);
}
int LM_CALL lms_write_win32(struct lms_state *s,const void *p,uint32_t n,uint32_t *done) {return valid(s)?lms_write(s,p,n,done):0;}
int LM_CALL lms_read_win32(struct lms_state *s,void *p,uint32_t n,uint32_t *done) {return valid(s)?lms_read(s,p,n,done):0;}
