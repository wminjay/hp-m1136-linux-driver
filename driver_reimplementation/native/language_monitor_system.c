/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_system.h"
static void zero(void *p,size_t n) {unsigned char *d=p;for(size_t i=0;i<n;i++)d[i]=0;}
static void copy(void *p,const void *q,size_t n) {unsigned char *d=p;const unsigned char *s=q;for(size_t i=0;i<n;i++)d[i]=s[i];}
static int block(struct lmn_state *s,uint32_t code) {s->blocked=1;s->last_error=code;if(s->end)s->end->blocked=1;SetLastError(code);return 0;}
static void *resolve_job(const char *name) {
    void *first=GetModuleHandleA("SPOOLSS");
    if(first) {void *p=GetProcAddress(first,name);if(p)return p;}
    void *second=GetModuleHandleA("WINSPOOL.DRV");
    if(second) {void *p=GetProcAddress(second,name);if(p)return p;}
    SetLastError(first||second?127:126);return NULL;
}
static void *resolve(const char *name) {
    void *first=GetModuleHandleA("WINSPOOL.DRV");
    if(first) {void *p=GetProcAddress(first,name);if(p)return p;}
    void *second=GetModuleHandleA("SPOOLSS");
    if(second) {void *p=GetProcAddress(second,name);if(p)return p;}
    SetLastError(first||second?127:126);return NULL;
}
static int enter(struct lmn_state *s,struct lme_state *end) {
    if(!s||s->magic!=LMN_MAGIC||!s->port||s->port->magic!=LMN_PORT_MAGIC||(end&&s->end!=end)) {SetLastError(87);return 0;}
    if(s->busy||s->blocked||s->port->blocked) {SetLastError(5023);return 0;}s->busy=1;return 1;
}
static int leave(struct lmn_state *s,int result) {s->busy=0;return s->blocked?0:result;}
static int open_aux(struct lmn_state *s,uint32_t access) {
    if(s->aux||s->aux_owned||s->buffer)return block(s,5023);
    typedef int (LM_CALL *fn)(const char *,void **,const struct lms_printer_defaults *);fn f=(fn)resolve("OpenPrinterA");if(!f)return 0;
    struct lms_printer_defaults d={NULL,NULL,access};int ok=f(s->port->printer_name,&s->aux,&d);
    if(!ok) {if(s->aux)block(s,GetLastError());return 0;}
    if(!s->aux)return block(s,6);
    s->aux_owned=1;return 1;
}
static int free_buffer(struct lmn_state *s) {
    if(s->cleanup_failed)return 0;
    if(s->buffer) {
        if(LocalFree(s->buffer)) {s->cleanup_failed=1;return block(s,GetLastError());}
        s->buffer=NULL;s->buffer_bytes=0;
    }
    return 1;
}
static int clean(struct lmn_state *s,uint32_t code) {
    if(!free_buffer(s))return 0;
    if(s->aux_owned) {
        typedef int (LM_CALL *fn)(void *);fn f=(fn)resolve("ClosePrinter");if(!f||!f(s->aux)) {s->cleanup_failed=1;return block(s,GetLastError());}
        s->aux=NULL;s->aux_owned=0;
    }
    s->last_error=code;if(code)SetLastError(code);return !s->blocked;
}
static int allocate(struct lmn_state *s,uint32_t size,uint32_t minimum) {
    if(size<minimum||size>s->port->query_budget) {block(s,13);return 0;}
    s->buffer=LocalAlloc(0x40,size);if(!s->buffer) {s->last_error=8;SetLastError(8);return 0;}s->buffer_bytes=size;return 1;
}
static int job_flag(struct lmn_state *s,struct lme_state *end,uint32_t mask) {
    if(!enter(s,end))return -1;
    struct lm_state *base=end->stream->base;
    if(!base->printer_owned||base->job!=s->job) {block(s,5023);return leave(s,0),-1;}
    typedef int (LM_CALL *fn)(void *,uint32_t,uint32_t,void *,uint32_t,uint32_t *);
    fn f=(fn)resolve_job(base->flags&LM_UNICODE?"GetJobW":"GetJobA");int result=0;uint32_t needed=0,code=0;
    if(!f) {code=GetLastError();goto out;}
    int ok=f(base->printer,s->job,1,NULL,0,&needed);
    if(!ok&&(code=GetLastError())!=122)goto out;
    if(!allocate(s,needed,sizeof(struct lmn_job1))) {code=s->blocked?13:8;goto out;}
    ok=f(base->printer,s->job,1,s->buffer,s->buffer_bytes,&needed);if(!ok) {code=GetLastError();goto out;}
    if(needed<sizeof(struct lmn_job1)||needed>s->buffer_bytes) {block(s,13);code=13;goto out;}
    result=!!(((struct lmn_job1 *)s->buffer)->status&mask);code=0;
out:
    (void)clean(s,code);int blocked=s->blocked;leave(s,result);return blocked?-1:result;
}
static int offline(void *ctx,struct lme_state *end) {return job_flag(ctx,end,32);}
static int deleting(void *ctx,struct lme_state *end) {return job_flag(ctx,end,4);}
static int pending(void *ctx,struct lme_state *end) {
    struct lmn_state *s=ctx;if(!enter(s,end))return -1;
    uint32_t needed=0,returned=0,code=0,jobs=0;int result=0;
    typedef int (LM_CALL *printer_fn)(void *,uint32_t,void *,uint32_t,uint32_t *);
    typedef int (LM_CALL *enum_fn)(void *,uint32_t,uint32_t,uint32_t,void *,uint32_t,uint32_t *,uint32_t *);
    if(!open_aux(s,8)) {code=GetLastError();goto out;}
    printer_fn get=(printer_fn)resolve("GetPrinterA");if(!get) {code=GetLastError();goto out;}
    enum_fn list=(enum_fn)resolve("EnumJobsA");if(!list) {code=GetLastError();goto out;}
    int ok=get(s->aux,2,NULL,0,&needed);if(!ok&&(code=GetLastError())!=122)goto out;
    if(!allocate(s,needed,sizeof(struct lmn_printer2))) {code=s->blocked?13:8;goto out;}
    ok=get(s->aux,2,s->buffer,s->buffer_bytes,&needed);if(!ok) {code=GetLastError();goto out;}
    if(needed<sizeof(struct lmn_printer2)||needed>s->buffer_bytes) {block(s,13);code=13;goto out;}
    jobs=((struct lmn_printer2 *)s->buffer)->jobs;code=0;if(!free_buffer(s))goto out;
    if(!jobs)goto out;
    needed=0;ok=list(s->aux,0,jobs,2,NULL,0,&needed,&returned);if(!ok&&(code=GetLastError())!=122)goto out;
    if(!needed&&ok&&!returned) {code=0;goto out;}
    if(!allocate(s,needed,sizeof(struct lmn_job2))) {code=s->blocked?13:8;goto out;}
    returned=0;ok=list(s->aux,0,jobs,2,s->buffer,s->buffer_bytes,&needed,&returned);if(!ok) {code=GetLastError();goto out;}
    if(needed>s->buffer_bytes||returned>jobs||returned>needed/sizeof(struct lmn_job2)) {block(s,13);code=13;goto out;}
    const struct lmn_job2 *items=s->buffer;for(uint32_t i=0;i<returned;i++)if(!items[i].status)result++;
    code=0;
out:
    (void)clean(s,code);int blocked=s->blocked;leave(s,result);return blocked?-1:result;
}
static int set_job(struct lmn_state *s,uint32_t command) {
    if(!open_aux(s,0xf000c))return 0;
    typedef int (LM_CALL *fn)(void *,uint32_t,uint32_t,const void *,uint32_t);fn f=(fn)resolve("SetJobA");
    int ok=f?f(s->aux,s->job,0,NULL,command):0;uint32_t code=ok?0:GetLastError();s->last_command_result=(uint32_t)ok;
    if(!clean(s,code))return 0;
    return ok;
}
static int command(void *ctx,struct lme_state *end,uint32_t code) {struct lmn_state *s=ctx;if(!enter(s,end))return 0;int ok=set_job(s,code);return leave(s,ok);}
static int write_setting(void *ctx,struct lme_state *end,const char *name,uint32_t value) {
    struct lmn_state *s=ctx;if(!enter(s,end))return 0;int ok=0;uint32_t code=0;
    if(!name) {SetLastError(87);return leave(s,0);}
    if(!open_aux(s,0xf000c)) {code=GetLastError();goto out;}
    typedef uint32_t (LM_CALL *fn)(void *,const char *,uint32_t,const void *,uint32_t);fn f=(fn)resolve("SetPrinterDataA");
    code=f?f(s->aux,name,4,&value,4):GetLastError();ok=code==0;
out:
    if(!clean(s,code))ok=0;
    return leave(s,ok);
}
static int broadcast(struct lmn_state *s,uint32_t event,uint32_t value) {
    struct lmn_port *p=s->port;if(!p->notifications)return 0;
    uint32_t packet[5]={0x534d4c5a,0,event,p->port_id,value};int n=p->callbacks.broadcast(p->callbacks.context,packet,20);
    if(n<0)block(s,5023);
    return n;
}
int LM_CALL lmn_complete(struct lmn_state *s,uint32_t code) {
    if(!enter(s,NULL))return 0;
    struct lmn_port *p=s->port;EnterCriticalSection(&p->cs);
    if(p->busy) {LeaveCriticalSection(&p->cs);SetLastError(5023);return leave(s,0);}p->busy=1;s->completion_step=0;
    int debit=p->completion_policy!=LMN_COUNT_ONCE||!s->counter_consumed;
    if(debit&&p->completion_policy==LMN_COUNT_ONCE&&!atomic_load_explicit(&p->outstanding,memory_order_acquire)) {block(s,5023);goto out;}
    if(code)(void)set_job(s,code);
    if(s->blocked)goto out;
    uint32_t remaining=debit?atomic_fetch_sub_explicit(&p->outstanding,1,memory_order_acq_rel)-1u:atomic_load_explicit(&p->outstanding,memory_order_acquire);
    if(debit)s->counter_consumed=1;
    s->completion_step=1;s->completion_count++;
    if(debit&&!remaining) {
        if(!SetEvent(p->all_done)) {block(s,GetLastError());goto out;}
        if(p->listener) {if(!p->callbacks.listener_close(p->callbacks.context,p->listener)) {block(s,5023);goto out;}p->listener=NULL;}
        (void)broadcast(s,10,0);if(s->blocked)goto out;
    }
    if(p->notifications&&((!remaining&&p->named_job==1)||!p->named_job)) {
        int sent=broadcast(s,4,4);if(s->blocked)goto out;
        if(sent>0&&p->callbacks.job_signal(p->callbacks.context,p->current_job)<0) {block(s,5023);goto out;}
    }
    if(p->callbacks.ui_notify)p->callbacks.ui_notify(p->callbacks.context,p->ui_target,3);
    s->completion_step=2;
    if(open_aux(s,0xf000c)) {
        typedef int (LM_CALL *fn)(void *,uint32_t,const void *,uint32_t);fn f=(fn)resolve("SetPrinterA");int ok=f?f(s->aux,0,NULL,4):0;
        uint32_t error=ok?0:GetLastError();(void)clean(s,error);
    }
    if(s->blocked)goto out;
    s->completion_step=3;
    if(code==7) {
        if(p->os_major<6)(void)set_job(s,5);
        else if(!set_job(s,9)&&!s->blocked)(void)set_job(s,5);
    }
    if(!s->blocked)s->completion_step=4;
out:
    p->busy=0;LeaveCriticalSection(&p->cs);return leave(s,!s->blocked);
}
static int complete(void *ctx,struct lme_state *end,uint32_t code) {struct lmn_state *s=ctx;if(s->end!=end) {SetLastError(87);return 0;}return lmn_complete(s,code);}
static uint16_t language_id(void *ctx,struct lme_state *end) {struct lmn_state *s=ctx;if(s->end!=end) {SetLastError(87);return 0;}return GetSystemDefaultLangID();}
#define FORWARD0(name) static int name(void *ctx,struct lme_state *e) {struct lmn_state *s=ctx;return s->delegate.name(s->delegate.context,e);}
FORWARD0(start_reader)
FORWARD0(reset)
FORWARD0(release_buffers)
static int readback(void *ctx,struct lme_state *e) {struct lmn_state *s=ctx;return s->delegate.readback?s->delegate.readback(s->delegate.context,e):1;}
static int notify_deleting(void *ctx,struct lme_state *e,uint32_t job) {struct lmn_state *s=ctx;return s->delegate.notify_deleting(s->delegate.context,e,job);}
static uint32_t wait_for(void *ctx,struct lme_state *e,uint32_t target,uint32_t ms) {struct lmn_state *s=ctx;return s->delegate.wait(s->delegate.context,e,target,ms);}
static int stop_reader(void *ctx,struct lme_state *e,int cancel) {struct lmn_state *s=ctx;return s->delegate.stop_reader(s->delegate.context,e,cancel);}
static int defer(void *ctx,struct lme_state *e,uint32_t job) {struct lmn_state *s=ctx;return s->delegate.defer(s->delegate.context,e,job);}
static uint32_t random_value(void *ctx,struct lme_state *e) {struct lmn_state *s=ctx;return s->delegate.random(s->delegate.context,e);}
static int shared_end(void *ctx,struct lme_state *e) {struct lmn_state *s=ctx;if(!s->delegate.shared_end) {SetLastError(50);return 0;}return s->delegate.shared_end(s->delegate.context,e);}
static int end_hook(void *ctx,struct lme_state *e) {struct lmn_state *s=ctx;return s->delegate.end_hook?s->delegate.end_hook(s->delegate.context,e):0;}
static const struct lme_services services={NULL,offline,deleting,pending,notify_deleting,readback,wait_for,reset,stop_reader,start_reader,defer,write_setting,language_id,random_value,command,complete,release_buffers,shared_end,end_hook};
int LM_CALL lmn_port_initialize(struct lmn_port *p,const char *name,const struct lmn_config *c) {
    if(!p||!name||!c||!c->all_done||!name[0]||c->completion_policy>LMN_COUNT_ONCE||(c->listener&&!c->callbacks.listener_close)||(c->notifications&&(!c->callbacks.broadcast||!c->callbacks.job_signal))) {SetLastError(87);return 0;}
    if(p->magic||p->blocked||p->cs_owned||p->active) {SetLastError(5023);return 0;}
    uint32_t n=0;while(n<260&&name[n])n++;if(n==260) {SetLastError(87);return 0;}
    zero(p,sizeof(*p));copy(p->printer_name,name,n+1);p->os_major=c->os_major;p->notifications=c->notifications;p->port_id=c->port_id;p->query_budget=c->query_budget?c->query_budget:LMN_QUERY_LIMIT;p->all_done=c->all_done;p->listener=c->listener;p->ui_target=c->ui_target;p->completion_policy=c->completion_policy;copy(&p->callbacks,&c->callbacks,sizeof(c->callbacks));atomic_init(&p->outstanding,c->outstanding);
    if(!InitializeCriticalSectionAndSpinCount(&p->cs,0)) {p->blocked=1;return 0;}p->cs_owned=1;p->magic=LMN_PORT_MAGIC;return 1;
}
int LM_CALL lmn_port_close(struct lmn_port *p) {
    if(!p||p->magic!=LMN_PORT_MAGIC) {SetLastError(87);return 0;}EnterCriticalSection(&p->cs);
    if(p->blocked||p->busy||p->active||p->listener||atomic_load_explicit(&p->outstanding,memory_order_acquire)) {LeaveCriticalSection(&p->cs);SetLastError(170);return 0;}
    p->magic=0;LeaveCriticalSection(&p->cs);DeleteCriticalSection(&p->cs);p->cs_owned=0;return 1;
}
int LM_CALL lmn_configure(struct lmn_state *s,struct lme_state *end,struct lms_state *stream,struct lmn_port *p,const struct lme_services *d,const char *suffix) {
    if(!s||!end||!stream||stream->magic!=LMS_MAGIC||!p||p->magic!=LMN_PORT_MAGIC||p->blocked||!d||!d->notify_deleting||!d->wait||!d->reset||!d->stop_reader||!d->start_reader||!d->defer||!d->random||!d->release_buffers) {SetLastError(87);return 0;}
    if(s->magic||s->busy||s->blocked||s->aux||s->buffer) {SetLastError(5023);return 0;}
    zero(s,sizeof(*s));s->port=p;s->end=end;s->job=stream->job.job_id;copy(&s->delegate,d,sizeof(*d));copy(&s->services,&services,sizeof(services));s->services.context=s;
    if(!d->readback)s->services.readback=NULL;
    if(!d->shared_end)s->services.shared_end=NULL;
    if(!d->end_hook)s->services.end_hook=NULL;
    if(!lme_initialize(end,stream,&s->services,suffix))return 0;
    EnterCriticalSection(&p->cs);p->active++;p->current_job=s->job;p->named_job=stream->job.named_job;LeaveCriticalSection(&p->cs);s->magic=LMN_MAGIC;return 1;
}
int LM_CALL lmn_detach(struct lmn_state *s) {
    if(!enter(s,NULL))return 0;
    if(!s->end->finished||s->end->reader_present||s->end->deferred||s->aux||s->buffer) {SetLastError(170);return leave(s,0);}
    struct lmn_port *p=s->port;EnterCriticalSection(&p->cs);if(!p->active) {LeaveCriticalSection(&p->cs);block(s,5023);return leave(s,0);}p->active--;LeaveCriticalSection(&p->cs);s->magic=0;s->end=NULL;return leave(s,1);
}
