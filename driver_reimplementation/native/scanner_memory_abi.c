#define _DARWIN_C_SOURCE
#define _GNU_SOURCE
#define _POSIX_C_SOURCE 200809L
#include "scanner_memory_abi.h"
#include "scanner_owner.h"
#include <dlfcn.h>
#include <limits.h>
#include <stdlib.h>
#include <string.h>

struct work {
    pthread_mutex_t mutex;
    pthread_cond_t cond;
    unsigned char *source;
    uint32_t length,hold,honor;
    struct ns_work_result result;
};
struct session {
    struct ns_owner owner;
    pthread_t controller;
    uint64_t id,bound,last,stats[4];
    uint32_t direction,limit;
    int started,closed,start_error;
    struct ns_ticket ticket;
    struct work *work;
    void *handles[3];
    struct session *next;
};
static pthread_mutex_t registry_mutex=PTHREAD_MUTEX_INITIALIZER;
static struct session *registry;
static pthread_once_t pin_once=PTHREAD_ONCE_INIT;
static void *library_pin;
static const char anchor=0;
static void pin_library(void) {
    Dl_info info;
    if (dladdr(&anchor,&info) && info.dli_fname) library_pin=dlopen(info.dli_fname,RTLD_NOW|RTLD_LOCAL);
    /* Intentional process-lifetime reference; no dlclose. Native workers never
       execute Python, and must not lose their code during Python GC/shutdown. */
}
uint32_t nb_abi(void) { return NB_ABI; }
static struct session *lookup(uint64_t id) {
    pthread_mutex_lock(&registry_mutex);
    struct session *s=registry;
    while (s && s->id!=id) s=s->next;
    if (s && !pthread_equal(s->controller,pthread_self())) s=NULL;
    pthread_mutex_unlock(&registry_mutex);
    /* Only this controller may mutate/delete s. No Python/native callbacks. */
    return s;
}
static int timeout_ok(uint32_t ms) { return ms>0 && ms<=NS_MAX_CALL_MS; }
static uint64_t deadline(uint32_t ms) {
    uint64_t now=ns_now_ms();
    return now>UINT64_MAX-ms?now:now+ms;
}
static struct ns_evidence acquire(void *arg,enum ns_kind kind,uint64_t id,void *parent,uint32_t ms) {
    struct session *s=arg; (void)parent; (void)ms;
    s->handles[kind]=malloc(1); /* Fake local resource, never a device handle. */
    return (struct ns_evidence){id,s->handles[kind],s->handles[kind]?NS_HELD:NS_ABSENT,s->handles[kind]?0:NS_NOMEM};
}
static struct ns_evidence release(void *arg,enum ns_kind kind,uint64_t id,void *handle,uint32_t ms) {
    struct session *s=arg; (void)ms;
    if (s->handles[kind]!=handle) return (struct ns_evidence){id,handle,NS_UNKNOWN,NS_CONTRACT};
    free(handle); s->handles[kind]=NULL;
    return (struct ns_evidence){id,NULL,NS_ABSENT,0};
}
static struct ns_evidence inspect(void *arg,enum ns_kind kind,uint64_t id,void *handle,uint32_t ms) {
    struct session *s=arg; (void)handle; (void)ms;
    return (struct ns_evidence){id,s->handles[kind],s->handles[kind]?NS_HELD:NS_ABSENT,0};
}
int nb_create(uint64_t *id) {
    if (!id) return NS_ARGUMENT;
    pthread_once(&pin_once,pin_library);
    if (!library_pin) return NS_STATE;
    struct session *s=calloc(1,sizeof(*s));
    if (!s) return NS_NOMEM;
    const struct ns_ops ops={acquire,release,inspect};
    int error=ns_owner_init(&s->owner,&ops,s);
    if (error) { free(s); return error; }
    s->id=s->owner.tag; s->controller=pthread_self();
    pthread_mutex_lock(&registry_mutex);
    unsigned count=0;
    for (struct session *p=registry;p;p=p->next) ++count;
    if (count>=64) {
        pthread_mutex_unlock(&registry_mutex); ns_owner_dispose(&s->owner); free(s); return NS_LIMIT;
    }
    s->next=registry; registry=s; *id=s->id;
    pthread_mutex_unlock(&registry_mutex);
    return NS_OK;
}
int nb_claim(uint64_t id,uint32_t ms) {
    struct session *s=lookup(id);
    if (!s || s->closed) return NS_STALE;
    if (!timeout_ok(ms)) return NS_ARGUMENT;
    uint64_t end=deadline(ms);
    for (int k=0;k<3;++k) {
        int error=ns_acquire(&s->owner,(enum ns_kind)k,end);
        if (error) return error; /* Partial tree retained; no hidden rollback. */
    }
    return NS_OK;
}
int nb_lease(uint64_t id) {
    struct session *s=lookup(id);
    if (!s) return -1;
    if (s->closed) return 0;
    int held=0,absent=0;
    for (int k=0;k<3;++k) { held+=s->owner.slots[k].fact==NS_HELD; absent+=s->owner.slots[k].fact==NS_ABSENT; }
    return held==3?1:absent==3?0:2;
}
int nb_bind(uint64_t id,uint64_t seq,uint32_t direction,uint32_t limit) {
    struct session *s=lookup(id);
    if (!s || s->closed) return NS_STALE;
    if (!seq || seq<=s->last || direction>1 || !limit || limit>NS_MAX_BUFFER) return NS_ARGUMENT;
    if (s->bound || s->owner.stopped || nb_lease(id)!=1) return NS_STATE;
    s->bound=seq; s->direction=direction; s->limit=limit; s->start_error=NS_STATE;
    return NS_OK;
}
static void run_work(const struct ns_io *io,struct ns_work_result *r,void *arg) {
    struct work *w=arg;
    pthread_mutex_lock(&w->mutex);
    while (w->hold && !(w->honor && io->cancel_requested(io->cancel_cookie))) pthread_cond_wait(&w->cond,&w->mutex);
    pthread_mutex_unlock(&w->mutex);
    if (io->input && w->length) memcpy(io->input,w->source,w->length);
    /* Synthetic count/status describe this work, not a real OS transfer.
       Cooperative cancellation changes status, NEVER fabricates a zero count. */
    *r=w->result;
    if (w->honor && io->cancel_requested(io->cancel_cookie)) r->status=77;
}
static void free_work(struct work *w) {
    if (!w) return;
    free(w->source); pthread_cond_destroy(&w->cond); pthread_mutex_destroy(&w->mutex); free(w);
}
int nb_start(uint64_t id,uint64_t seq,const void *data,uint32_t length,uint32_t known,
             uint64_t count,uint32_t status,uint32_t hold,uint32_t honor) {
    struct session *s=lookup(id);
    if (!s || s->closed || s->bound!=seq) return NS_STALE;
    if (s->started || s->work) return NS_STATE;
    if (length>s->limit || (length && !data) || known>1 || hold>1 || honor>1 ||
        count>NS_MAX_BUFFER+1u || status>INT_MAX || (s->direction==NS_WRITE && length!=s->limit)) return NS_ARGUMENT;
    struct work *w=calloc(1,sizeof(*w));
    if (!w) return NS_NOMEM;
    if (pthread_mutex_init(&w->mutex,NULL)) { free(w); return NS_THREAD; }
    if (pthread_cond_init(&w->cond,NULL)) { pthread_mutex_destroy(&w->mutex); free(w); return NS_THREAD; }
    if (length) {
        w->source=malloc(length);
        if (!w->source) { free_work(w); return NS_NOMEM; }
        memcpy(w->source,data,length);
    }
    w->length=length; w->hold=hold; w->honor=honor;
    w->result=(struct ns_work_result){(int)status,(int)known,(size_t)count};
    /* A READ cannot attest bytes that this synthetic provider did not write.
       Malformed count tests deliberately use >capacity, not uninitialized data. */
    if (s->direction==NS_READ && known && count>length && count<=s->limit) { free_work(w); return NS_ARGUMENT; }
    int error=ns_submit(&s->owner,(enum ns_direction)s->direction,data,s->limit,run_work,w,NULL,&s->ticket);
    s->start_error=error;
    if (error) { free_work(w); return error; }
    s->work=w; s->started=1; ++s->stats[0]; ++s->stats[1+s->direction];
    return NS_OK;
}
int nb_observe(uint64_t id,uint64_t seq,uint32_t ms,uint64_t *out,uint32_t words) {
    struct session *s=lookup(id);
    if (!s || s->closed || !seq) return NS_STALE;
    if (!timeout_ok(ms) || !out || words!=NB_WORDS) return NS_ARGUMENT;
    memset(out,0,NB_WORDS*sizeof(*out));
    if (!s->bound && seq>s->last) {
        /* Controller interruption BEFORE bind: no admission, no worker.
           finish seals this unused sequence so it cannot subsequently start. */
        out[1]=1; out[6]=1; out[8]=1; out[9]=NS_STATE; return NS_OK;
    }
    if (s->bound!=seq) return NS_STALE;
    if (!s->started) { out[1]=1; out[6]=1; out[8]=1; out[9]=(uint64_t)s->start_error; return NS_OK; }
    struct ns_report r; int error=ns_observe(&s->owner,s->ticket,deadline(ms),&r);
    if (error) return error;
    out[0]=1; out[1]=(uint64_t)r.joined; out[2]=(uint64_t)r.callback_returned;
    out[3]=(uint64_t)r.join_error; out[4]=(uint64_t)r.deadline_expired; out[5]=(uint64_t)r.cancel_requested;
    out[6]=(uint64_t)r.result.count_known; out[7]=(uint64_t)r.result.count;
    out[8]=(uint64_t)r.count_valid; out[9]=(uint64_t)(int64_t)r.result.status;
    return NS_OK;
}
int nb_copy(uint64_t id,uint64_t seq,void *dest,uint32_t capacity,uint64_t *copied) {
    struct session *s=lookup(id);
    if (!s || s->closed || s->bound!=seq || !s->started) return NS_STALE;
    if (!copied) return NS_ARGUMENT;
    size_t n=0; int error=ns_copy_read(&s->owner,s->ticket,dest,capacity,&n);
    if (!error) *copied=(uint64_t)n;
    return error;
}
int nb_cancel(uint64_t id,uint64_t seq) {
    struct session *s=lookup(id);
    if (!s || s->closed || s->bound!=seq) return NS_STALE;
    if (!s->started) return NS_STATE;
    int error=ns_request_cancel(&s->owner,s->ticket);
    if (!error) {
        ++s->stats[3]; pthread_mutex_lock(&s->work->mutex);
        pthread_cond_broadcast(&s->work->cond); pthread_mutex_unlock(&s->work->mutex);
    }
    return error;
}
int nb_unblock(uint64_t id,uint64_t seq) {
    struct session *s=lookup(id);
    if (!s || s->closed || s->bound!=seq || !s->started) return NS_STALE;
    pthread_mutex_lock(&s->work->mutex); s->work->hold=0;
    pthread_cond_broadcast(&s->work->cond); pthread_mutex_unlock(&s->work->mutex);
    return NS_OK;
}
int nb_finish(uint64_t id,uint64_t seq) {
    struct session *s=lookup(id);
    if (!s || s->closed || !seq) return NS_STALE;
    if (!s->bound) {
        if (seq<s->last) return NS_STALE;
        s->last=seq; return NS_OK; /* Idempotent finish or never-admitted call. */
    }
    if (s->bound!=seq) return NS_STALE;
    if (s->started) { int error=ns_retire(&s->owner,s->ticket); if (error) return error; }
    free_work(s->work); s->work=NULL; s->started=0; s->last=seq; s->bound=0;
    return NS_OK;
}
int nb_stats(uint64_t id,uint64_t *out,uint32_t words) {
    struct session *s=lookup(id);
    if (!s) return NS_STALE;
    if (!out || words!=4) return NS_ARGUMENT;
    memcpy(out,s->stats,sizeof(s->stats)); return NS_OK;
}
int nb_close(uint64_t id,uint32_t ms) {
    struct session *s=lookup(id);
    if (!s) return NS_STALE;
    if (!timeout_ok(ms)) return NS_ARGUMENT;
    if (s->closed) return NS_OK;
    if (s->bound || s->started) return NS_BUSY;
    uint64_t end=deadline(ms);
    for (int k=2;k>=0;--k) {
        if (!s->owner.slots[k].id) continue;
        int error=ns_release(&s->owner,(enum ns_kind)k,end);
        if (error) return error;
    }
    int error=ns_owner_dispose(&s->owner);
    if (!error) s->closed=1;
    return error;
}
int nb_forget(uint64_t id) {
    pthread_mutex_lock(&registry_mutex);
    struct session **p=&registry;
    while (*p && (*p)->id!=id) p=&(*p)->next;
    if (!*p) { pthread_mutex_unlock(&registry_mutex); return NS_OK; }
    struct session *s=*p;
    if (!s->closed || !pthread_equal(s->controller,pthread_self())) { pthread_mutex_unlock(&registry_mutex); return NS_BUSY; }
    *p=s->next; pthread_mutex_unlock(&registry_mutex); free(s); return NS_OK;
}
uint64_t nb_registry_count(void) {
    pthread_mutex_lock(&registry_mutex); uint64_t n=0;
    for (struct session *s=registry;s;s=s->next) ++n;
    pthread_mutex_unlock(&registry_mutex); return n;
}
int nb_wait_empty(uint32_t ms) { return timeout_ok(ms)?ns_debug_wait_empty(deadline(ms)):NS_ARGUMENT; }
