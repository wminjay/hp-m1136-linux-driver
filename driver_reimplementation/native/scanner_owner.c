#if defined(__APPLE__) && !defined(_DARWIN_C_SOURCE)
#define _DARWIN_C_SOURCE
#endif
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#include "scanner_owner.h"
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define NS_MAGIC UINT64_C(0x4e534f574e455231)
struct ns_receipt {
    pthread_mutex_t mutex;
    pthread_cond_t cond;
    unsigned refs;
    int bootstrap,joined,join_error;
    pthread_t worker;
    /* No owner/transfer/provider pointer: the detached joiner cannot touch
       the resource tree after publishing that the actual worker was joined. */
};
struct ns_transfer {
    uint64_t id;
    pthread_mutex_t mutex;
    int cancel,callback_returned;
    enum ns_direction direction;
    size_t capacity;
    unsigned char *buffer;
    ns_work work;
    void *user;
    struct ns_work_result result;
    struct ns_receipt *receipt;
};
static pthread_mutex_t global_mutex=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t global_cond;
static pthread_once_t global_once=PTHREAD_ONCE_INIT;
static int global_error;
static uint64_t owner_tags;
static struct ns_live live;

uint64_t ns_now_ms(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)!=0 || t.tv_sec<0) return UINT64_MAX;
    if ((uint64_t)t.tv_sec>(UINT64_MAX-999)/1000) return UINT64_MAX;
    return (uint64_t)t.tv_sec*1000+(uint64_t)t.tv_nsec/1000000;
}
static int cond_init(pthread_cond_t *cond) {
#if defined(__APPLE__)
    return pthread_cond_init(cond,NULL);
#else
    pthread_condattr_t attr;
    int error=pthread_condattr_init(&attr);
    if (error) return error;
    error=pthread_condattr_setclock(&attr,CLOCK_MONOTONIC);
    if (!error) error=pthread_cond_init(cond,&attr);
    pthread_condattr_destroy(&attr);
    return error;
#endif
}
static void global_init(void) { global_error=cond_init(&global_cond); }
static int wait_until(pthread_cond_t *cond,pthread_mutex_t *mutex,uint64_t deadline) {
    uint64_t now=ns_now_ms();
    if (now==UINT64_MAX || now>=deadline) return ETIMEDOUT;
    uint64_t remaining=deadline-now;
    if (remaining>NS_MAX_CALL_MS) remaining=NS_MAX_CALL_MS;
    struct timespec t;
#if defined(__APPLE__)
    t.tv_sec=(time_t)(remaining/1000); t.tv_nsec=(long)(remaining%1000)*1000000;
    return pthread_cond_timedwait_relative_np(cond,mutex,&t);
#else
    uint64_t end=now+remaining;
    t.tv_sec=(time_t)(end/1000); t.tv_nsec=(long)(end%1000)*1000000;
    return pthread_cond_timedwait(cond,mutex,&t);
#endif
}
static void account(int type,int add) {
    pthread_mutex_lock(&global_mutex);
    size_t *value=type==0?&live.transfers:type==1?&live.buffers:&live.receipts;
    if (add) ++*value; else --*value;
    pthread_cond_broadcast(&global_cond);
    pthread_mutex_unlock(&global_mutex);
}
struct ns_live ns_debug_live(void) {
    pthread_once(&global_once,global_init);
    pthread_mutex_lock(&global_mutex);
    struct ns_live result=live;
    pthread_mutex_unlock(&global_mutex);
    return result;
}
int ns_debug_wait_empty(uint64_t deadline) {
    pthread_once(&global_once,global_init);
    if (global_error) return NS_THREAD;
    pthread_mutex_lock(&global_mutex);
    while (live.transfers || live.buffers || live.receipts) {
        int error=wait_until(&global_cond,&global_mutex,deadline);
        if (error && error!=ETIMEDOUT) { pthread_mutex_unlock(&global_mutex); return NS_THREAD; }
        if (error==ETIMEDOUT && ns_now_ms()>=deadline) { pthread_mutex_unlock(&global_mutex); return NS_TIMEOUT; }
    }
    pthread_mutex_unlock(&global_mutex);
    return NS_OK;
}
static int valid(const struct ns_owner *o) {
    return o && o->magic==NS_MAGIC && pthread_equal(o->controller,pthread_self());
}
static int kind_ok(enum ns_kind k) { return k>=NS_CONTEXT && k<NS_RESOURCE_COUNT; }
static int budget(uint64_t deadline,uint32_t *timeout) {
    uint64_t now=ns_now_ms();
    if (now==UINT64_MAX || now>=deadline) return NS_TIMEOUT;
    uint64_t remaining=deadline-now;
    *timeout=(uint32_t)(remaining>NS_MAX_CALL_MS?NS_MAX_CALL_MS:remaining);
    return NS_OK;
}
static int next_id(struct ns_owner *o,uint64_t *id) {
    if (o->next_id==UINT64_MAX) { o->stopped=1; return NS_LIMIT; }
    *id=++o->next_id;
    return NS_OK;
}
int ns_owner_init(struct ns_owner *o,const struct ns_ops *ops,void *provider) {
    if (!o || !ops || !ops->acquire || !ops->release || !ops->inspect) return NS_ARGUMENT;
    if (o->magic) return NS_STATE; /* Caller supplies zero-initialized storage. */
    pthread_once(&global_once,global_init);
    if (global_error) return NS_THREAD;
    pthread_mutex_lock(&global_mutex);
    if (owner_tags==UINT64_MAX) { pthread_mutex_unlock(&global_mutex); return NS_LIMIT; }
    uint64_t tag=++owner_tags;
    pthread_mutex_unlock(&global_mutex);
    memset(o,0,sizeof(*o)); o->magic=NS_MAGIC; o->tag=tag; o->ops=*ops; o->provider=provider;
    o->controller=pthread_self();
    return NS_OK;
}
int ns_owner_dispose(struct ns_owner *o) {
    if (!valid(o)) return NS_ARGUMENT;
    if (o->active || o->busy) return NS_BUSY;
    for (unsigned k=0;k<NS_RESOURCE_COUNT;++k) if (o->slots[k].fact!=NS_ABSENT) return NS_BUSY;
    memset(o,0,sizeof(*o));
    return NS_OK;
}
const struct ns_resource *ns_resource(const struct ns_owner *o,enum ns_kind k) {
    return valid(o) && kind_ok(k)?&o->slots[k]:NULL;
}
static int children(const struct ns_owner *o,enum ns_kind k) {
    if (o->active) return 1;
    for (unsigned i=(unsigned)k+1;i<NS_RESOURCE_COUNT;++i) if (o->slots[i].fact!=NS_ABSENT) return 1;
    return 0;
}
static int adopt(struct ns_owner *o,struct ns_resource *r,struct ns_evidence e,uint64_t deadline) {
    r->last=e;
    int malformed=(e.id!=r->id || e.fact<NS_ABSENT || e.fact>NS_UNKNOWN ||
                   (e.fact==NS_HELD && !e.handle) || (e.fact==NS_ABSENT && e.handle) ||
                   (e.fact==NS_HELD && r->handle && r->handle!=e.handle));
    if (!r->handle) r->handle=e.handle; /* Uncertain opaque handle, never dereferenced here. */
    if (malformed) { r->fact=NS_UNKNOWN; o->stopped=1; return NS_CONTRACT; }
    r->fact=e.fact;
    if (e.fact==NS_ABSENT) r->handle=NULL;
    if (e.error || e.fact==NS_UNKNOWN) { o->stopped=1; return NS_BACKEND; }
    if (ns_now_ms()>=deadline) { o->stopped=1; return NS_TIMEOUT; }
    return NS_OK;
}
int ns_acquire(struct ns_owner *o,enum ns_kind k,uint64_t deadline) {
    if (!valid(o) || !kind_ok(k)) return NS_ARGUMENT;
    struct ns_resource *r=&o->slots[k];
    if (o->busy) return NS_BUSY;
    if (o->stopped || r->id || o->active) return NS_STATE;
    if (k!=NS_CONTEXT && o->slots[k-1].fact!=NS_HELD) return NS_STATE;
    uint32_t timeout; int error=budget(deadline,&timeout);
    if (error) { o->stopped=1; return error; }
    if ((error=next_id(o,&r->id))!=NS_OK) return error;
    r->fact=NS_UNKNOWN;
    void *parent=k==NS_CONTEXT?NULL:o->slots[k-1].handle;
    o->busy=1;
    struct ns_evidence e=o->ops.acquire(o->provider,k,r->id,parent,timeout);
    o->busy=0;
    error=adopt(o,r,e,deadline);
    if (!error && r->fact!=NS_HELD) { o->stopped=1; return NS_CONTRACT; }
    return error;
}
int ns_release(struct ns_owner *o,enum ns_kind k,uint64_t deadline) {
    if (!valid(o) || !kind_ok(k)) return NS_ARGUMENT;
    struct ns_resource *r=&o->slots[k];
    if (o->busy) return NS_BUSY;
    if (!r->id) return NS_STATE;
    if (r->fact==NS_ABSENT) return NS_OK; /* Idempotent, no callback. */
    if (children(o,k)) return NS_BUSY;
    if (r->fact!=NS_HELD) return NS_STATE; /* Inspect uncertainty before a new release. */
    if (r->releases>=NS_MAX_CLEANUP_CALLS) return NS_LIMIT;
    uint32_t timeout; int error=budget(deadline,&timeout);
    if (error) { o->stopped=1; return error; }
    ++r->releases; r->fact=NS_UNKNOWN;
    o->busy=1;
    struct ns_evidence e=o->ops.release(o->provider,k,r->id,r->handle,timeout);
    o->busy=0;
    error=adopt(o,r,e,deadline);
    if (!error && r->fact!=NS_ABSENT) { o->stopped=1; return NS_BACKEND; }
    return error;
}
int ns_inspect(struct ns_owner *o,enum ns_kind k,uint64_t deadline) {
    if (!valid(o) || !kind_ok(k)) return NS_ARGUMENT;
    struct ns_resource *r=&o->slots[k];
    if (o->busy) return NS_BUSY;
    if (!r->id || r->fact==NS_ABSENT) return NS_STATE;
    if (children(o,k)) return NS_BUSY;
    if (r->inspections>=NS_MAX_CLEANUP_CALLS) return NS_LIMIT;
    uint32_t timeout; int error=budget(deadline,&timeout);
    if (error) { o->stopped=1; return error; }
    ++r->inspections;
    o->busy=1;
    struct ns_evidence e=o->ops.inspect(o->provider,k,r->id,r->handle,timeout);
    o->busy=0;
    return adopt(o,r,e,deadline);
}
static void receipt_release(struct ns_receipt *r) {
    pthread_mutex_lock(&r->mutex);
    int destroy=(--r->refs==0);
    pthread_mutex_unlock(&r->mutex);
    if (destroy) {
        pthread_cond_destroy(&r->cond); pthread_mutex_destroy(&r->mutex); free(r); account(2,0);
    }
}
static void *joiner_main(void *arg) {
    struct ns_receipt *r=arg;
    pthread_mutex_lock(&r->mutex);
    while (!r->bootstrap) pthread_cond_wait(&r->cond,&r->mutex);
    int started=r->bootstrap>0; pthread_t worker=r->worker;
    pthread_mutex_unlock(&r->mutex);
    int error=started?pthread_join(worker,NULL):0;
    pthread_mutex_lock(&r->mutex);
    r->join_error=error; r->joined=started && !error;
    pthread_cond_broadcast(&r->cond);
    pthread_mutex_unlock(&r->mutex);
    receipt_release(r);
    return NULL;
}
static int cancelled(void *cookie) {
    struct ns_transfer *t=cookie;
    pthread_mutex_lock(&t->mutex); int value=t->cancel; pthread_mutex_unlock(&t->mutex);
    return value;
}
static void *worker_main(void *arg) {
    struct ns_transfer *t=arg;
    struct ns_io io={t->direction,t->capacity,t->direction==NS_READ?t->buffer:NULL,
                     t->direction==NS_WRITE?t->buffer:NULL,t,cancelled};
    struct ns_work_result result={NS_RESULT,0,0};
    t->work(&io,&result,t->user);
    pthread_mutex_lock(&t->mutex);
    t->result=result; t->callback_returned=1;
    pthread_mutex_unlock(&t->mutex);
    /* Thread-local destructors may still touch borrowed buffer/provider state.
       callback_returned is NOT a completion/release permission. */
    return NULL;
}
static void transfer_free(struct ns_transfer *t) {
    free(t->buffer); account(1,0);
    pthread_mutex_destroy(&t->mutex); free(t); account(0,0);
}
int ns_submit(struct ns_owner *o,enum ns_direction direction,const void *data,size_t size,
              ns_work work,void *user,ns_spawn spawn,struct ns_ticket *ticket) {
    if (!valid(o) || !work || !ticket || (direction!=NS_READ && direction!=NS_WRITE) ||
        !size || size>NS_MAX_BUFFER || (direction==NS_WRITE && !data)) return NS_ARGUMENT;
    if (o->busy) return NS_BUSY;
    if (o->stopped || o->active || o->slots[NS_INTERFACE].fact!=NS_HELD) return NS_STATE;
    struct ns_transfer *t=calloc(1,sizeof(*t));
    if (!t) return NS_NOMEM;
    account(0,1);
    if (pthread_mutex_init(&t->mutex,NULL)) { free(t); account(0,0); return NS_THREAD; }
    t->buffer=malloc(size);
    if (!t->buffer) { pthread_mutex_destroy(&t->mutex); free(t); account(0,0); return NS_NOMEM; }
    account(1,1);
    struct ns_receipt *r=calloc(1,sizeof(*r));
    if (!r) { transfer_free(t); return NS_NOMEM; }
    if (pthread_mutex_init(&r->mutex,NULL)) { free(r); transfer_free(t); return NS_THREAD; }
    if (cond_init(&r->cond)) { pthread_mutex_destroy(&r->mutex); free(r); transfer_free(t); return NS_THREAD; }
    account(2,1); r->refs=2; t->receipt=r;
    int error=next_id(o,&t->id);
    if (error) { receipt_release(r); receipt_release(r); transfer_free(t); return error; }
    t->direction=direction; t->capacity=size; t->work=work; t->user=user;
    t->result=(struct ns_work_result){NS_RESULT,0,0}; /* Also covers pthread_exit inside work. */
    if (direction==NS_WRITE) memcpy(t->buffer,data,size);
    pthread_attr_t attr;
    error=pthread_attr_init(&attr);
    if (error) { receipt_release(r); receipt_release(r); transfer_free(t); return NS_THREAD; }
    error=pthread_attr_setdetachstate(&attr,PTHREAD_CREATE_DETACHED);
    pthread_t joiner;
    if (!spawn) spawn=pthread_create;
    o->busy=1;
    if (!error) error=spawn(&joiner,&attr,joiner_main,r);
    o->busy=0;
    pthread_attr_destroy(&attr);
    if (error) { receipt_release(r); receipt_release(r); transfer_free(t); o->stopped=1; return NS_THREAD; }
    /* Joiner exists before the worker; inability to create a joiner can never
       leave a running worker with nobody able to establish quiescence. */
    pthread_t worker;
    o->busy=1;
    error=spawn(&worker,NULL,worker_main,t);
    o->busy=0;
    pthread_mutex_lock(&r->mutex);
    if (!error) r->worker=worker;
    r->bootstrap=error?-1:1;
    pthread_cond_broadcast(&r->cond);
    pthread_mutex_unlock(&r->mutex);
    if (error) { receipt_release(r); transfer_free(t); o->stopped=1; return NS_THREAD; }
    o->active=t; ticket->owner=o->tag; ticket->call=t->id;
    return NS_OK;
}
static struct ns_transfer *find(struct ns_owner *o,struct ns_ticket ticket) {
    return valid(o) && ticket.owner==o->tag && o->active && o->active->id==ticket.call?o->active:NULL;
}
int ns_request_cancel(struct ns_owner *o,struct ns_ticket ticket) {
    struct ns_transfer *t=find(o,ticket);
    if (!t) return NS_STALE;
    pthread_mutex_lock(&t->mutex);
    if (t->cancel) { pthread_mutex_unlock(&t->mutex); return NS_STATE; }
    t->cancel=1;
    pthread_mutex_unlock(&t->mutex);
    o->stopped=1;
    return NS_OK;
}
int ns_observe(struct ns_owner *o,struct ns_ticket ticket,uint64_t deadline,struct ns_report *out) {
    struct ns_transfer *t=find(o,ticket);
    if (!t) return NS_STALE;
    if (!out) return NS_ARGUMENT;
    memset(out,0,sizeof(*out)); struct ns_receipt *r=t->receipt;
    uint64_t now=ns_now_ms();
    if (deadline>now && deadline-now>NS_MAX_CALL_MS) deadline=now+NS_MAX_CALL_MS;
    pthread_mutex_lock(&r->mutex);
    while (!r->joined && !r->join_error) {
        int error=wait_until(&r->cond,&r->mutex,deadline);
        if (error && error!=ETIMEDOUT) { pthread_mutex_unlock(&r->mutex); o->stopped=1; return NS_THREAD; }
        if (error==ETIMEDOUT && ns_now_ms()>=deadline) break;
    }
    out->joined=r->joined; out->join_error=r->join_error;
    pthread_mutex_unlock(&r->mutex);
    pthread_mutex_lock(&t->mutex);
    out->callback_returned=t->callback_returned; out->cancel_requested=t->cancel;
    if (out->joined) out->result=t->result;
    pthread_mutex_unlock(&t->mutex);
    out->count_valid=out->joined && out->result.count_known==1 && out->result.count<=t->capacity;
    out->deadline_expired=ns_now_ms()>=deadline;
    if (out->deadline_expired || out->join_error || (out->joined && (out->result.status || !out->count_valid))) o->stopped=1;
    return NS_OK; /* Observation success, NOT transfer or scan success. */
}
static int joined(struct ns_transfer *t) {
    pthread_mutex_lock(&t->receipt->mutex);
    int value=t->receipt->joined && !t->receipt->join_error;
    pthread_mutex_unlock(&t->receipt->mutex);
    return value;
}
int ns_copy_read(struct ns_owner *o,struct ns_ticket ticket,void *dest,size_t capacity,size_t *copied) {
    struct ns_transfer *t=find(o,ticket);
    if (!t) return NS_STALE;
    if (!dest || !copied || t->direction!=NS_READ) return NS_ARGUMENT;
    if (!joined(t)) return NS_BUSY;
    if (t->result.count_known!=1 || t->result.count>t->capacity || t->result.count>capacity) return NS_RESULT;
    memcpy(dest,t->buffer,t->result.count); *copied=t->result.count;
    return NS_OK;
}
int ns_retire(struct ns_owner *o,struct ns_ticket ticket) {
    struct ns_transfer *t=find(o,ticket);
    if (!t) return NS_STALE;
    if (!joined(t)) return NS_BUSY;
    struct ns_receipt *r=t->receipt;
    if (t->result.status || t->result.count_known!=1 || t->result.count>t->capacity) o->stopped=1;
    o->active=NULL;
    transfer_free(t); receipt_release(r);
    return NS_OK;
}
