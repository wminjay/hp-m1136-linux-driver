#if defined(__APPLE__)
#define _DARWIN_C_SOURCE
#endif
#define _POSIX_C_SOURCE 200809L
#include "driver_reimplementation/native/scanner_owner.h"
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr,"CHECK failed %s:%d: %s\n",__FILE__,__LINE__,#x); abort(); } } while (0)
#define OK(x) CHECK((x)==NS_OK)
static uint64_t deadline(void) { return ns_now_ms()+5000; }
struct mock_handle { unsigned marker; struct mock_handle *parent; };
struct fixture {
    struct ns_owner owner;
    struct mock_handle *handles[3];
    uint64_t ids[3];
    unsigned acquire_calls,release_calls,inspect_calls;
    int fail_kind,unknown_acquire,wrong_id,late_acquire,release_unknown,release_warning,retain_release,reenter;
};
static struct ns_evidence acquire(void *arg,enum ns_kind kind,uint64_t id,void *parent,uint32_t timeout) {
    struct fixture *f=arg; CHECK(timeout>0 && timeout<=NS_MAX_CALL_MS); ++f->acquire_calls;
    if (f->reenter) {
        CHECK(ns_owner_dispose(&f->owner)==NS_BUSY);
        CHECK(ns_acquire(&f->owner,NS_DEVICE,deadline())==NS_BUSY);
        CHECK(ns_release(&f->owner,kind,deadline())==NS_BUSY);
    }
    CHECK(!f->handles[kind]);
    struct mock_handle *h=malloc(sizeof(*h)); CHECK(h);
    h->marker=0x1234; h->parent=parent; f->handles[kind]=h; f->ids[kind]=id;
    if (kind!=NS_CONTEXT) CHECK(parent==f->handles[kind-1]);
    if (f->late_acquire) {
        struct timespec t={(time_t)((timeout+5u)/1000u),(long)((timeout+5u)%1000u)*1000000};
        while (nanosleep(&t,&t) && errno==EINTR) {}
    }
    return (struct ns_evidence){f->wrong_id?id+1:id,f->unknown_acquire?NULL:h,
        f->unknown_acquire?NS_UNKNOWN:NS_HELD,(int)kind==f->fail_kind?-7:0};
}
static struct ns_evidence release_resource(void *arg,enum ns_kind kind,uint64_t id,void *handle,uint32_t timeout) {
    struct fixture *f=arg; CHECK(timeout>0 && timeout<=NS_MAX_CALL_MS); ++f->release_calls;
    CHECK(id==f->ids[kind] && handle==f->handles[kind]);
    if (f->retain_release) return (struct ns_evidence){id,handle,NS_HELD,-9};
    CHECK(f->handles[kind]->marker==0x1234);
    for (int i=(int)kind+1;i<3;++i) CHECK(!f->handles[i]);
    free(f->handles[kind]); f->handles[kind]=NULL;
    return (struct ns_evidence){id,NULL,f->release_unknown?NS_UNKNOWN:NS_ABSENT,f->release_warning?-8:0};
}
static struct ns_evidence inspect_resource(void *arg,enum ns_kind kind,uint64_t id,void *handle,uint32_t timeout) {
    struct fixture *f=arg; (void)handle; CHECK(timeout>0); ++f->inspect_calls;
    /* Look up an owned registry by id, NEVER dereference a possibly freed handle. */
    CHECK(id==f->ids[kind]);
    return (struct ns_evidence){id,f->handles[kind],f->handles[kind]?NS_HELD:NS_ABSENT,0};
}
static const struct ns_ops ops={acquire,release_resource,inspect_resource};
static void init(struct fixture *f) {
    memset(f,0,sizeof(*f)); f->fail_kind=-1; OK(ns_owner_init(&f->owner,&ops,f));
}
static void open_all(struct fixture *f) {
    init(f);
    for (int k=0;k<3;++k) OK(ns_acquire(&f->owner,(enum ns_kind)k,deadline()));
}
static void close_all(struct fixture *f) {
    for (int k=2;k>=0;--k) if (f->owner.slots[k].id) OK(ns_release(&f->owner,(enum ns_kind)k,deadline()));
    for (int k=0;k<3;++k) CHECK(!f->handles[k]);
    OK(ns_owner_dispose(&f->owner));
    OK(ns_debug_wait_empty(deadline()));
}
struct gate {
    pthread_mutex_t mutex;
    pthread_cond_t cond;
    int go,entered_destructor,allow_destructor;
    pthread_key_t key;
    struct mock_handle *borrowed_parent;
    const unsigned char *borrowed_buffer;
    unsigned sum;
};
static void gate_init(struct gate *g) {
    memset(g,0,sizeof(*g)); CHECK(!pthread_mutex_init(&g->mutex,NULL)); CHECK(!pthread_cond_init(&g->cond,NULL));
}
static void gate_go(struct gate *g) {
    pthread_mutex_lock(&g->mutex); g->go=1; pthread_cond_broadcast(&g->cond); pthread_mutex_unlock(&g->mutex);
}
static void gate_wait_go(struct gate *g) {
    pthread_mutex_lock(&g->mutex); while (!g->go) pthread_cond_wait(&g->cond,&g->mutex); pthread_mutex_unlock(&g->mutex);
}
static void gate_destroy(struct gate *g) { pthread_cond_destroy(&g->cond); pthread_mutex_destroy(&g->mutex); }
static void tls_destructor(void *arg) {
    struct gate *g=arg;
    pthread_mutex_lock(&g->mutex); g->entered_destructor=1; pthread_cond_broadcast(&g->cond);
    while (!g->allow_destructor) pthread_cond_wait(&g->cond,&g->mutex);
    CHECK(g->borrowed_parent->marker==0x1234);
    CHECK(memcmp(g->borrowed_buffer,"abcdef",6)==0);
    pthread_mutex_unlock(&g->mutex);
}
static void write_with_tls(const struct ns_io *io,struct ns_work_result *r,void *arg) {
    struct gate *g=arg; gate_wait_go(g);
    CHECK(io->output && !io->input && io->capacity==6);
    CHECK(memcmp(io->output,"abcdef",6)==0); g->borrowed_buffer=io->output;
    CHECK(!pthread_setspecific(g->key,g));
    *r=(struct ns_work_result){0,1,6};
}
static void read_cancelled(const struct ns_io *io,struct ns_work_result *r,void *arg) {
    struct gate *g=arg; gate_wait_go(g); CHECK(io->cancel_requested(io->cancel_cookie));
    const unsigned char bytes[]={1,2,0,255,99}; CHECK(io->capacity>=sizeof(bytes));
    memcpy(io->input,bytes,sizeof(bytes)); *r=(struct ns_work_result){77,1,sizeof(bytes)};
}
static void ignore_cancel(const struct ns_io *io,struct ns_work_result *r,void *arg) {
    gate_wait_go(arg); io->input[0]=42; *r=(struct ns_work_result){0,1,1};
}
static void immediate(const struct ns_io *io,struct ns_work_result *r,void *arg) {
    (void)arg;
    if (io->input) memset(io->input,0x5a,io->capacity);
    *r=(struct ns_work_result){0,1,io->capacity};
}
static void bad_count(const struct ns_io *io,struct ns_work_result *r,void *arg) {
    (void)arg; /* Only the reported count is invalid; do not actually overflow memory. */
    *r=(struct ns_work_result){0,1,io->capacity+1};
}
static struct ns_report finished(struct ns_owner *o,struct ns_ticket ticket) {
    struct ns_report r; OK(ns_observe(o,ticket,deadline(),&r)); CHECK(r.joined && !r.join_error); return r;
}
static void hierarchy(void) {
    struct fixture f; open_all(&f);
    CHECK(ns_release(&f.owner,NS_CONTEXT,deadline())==NS_BUSY);
    CHECK(ns_release(&f.owner,NS_DEVICE,deadline())==NS_BUSY);
    CHECK(ns_owner_dispose(&f.owner)==NS_BUSY); CHECK(!f.release_calls);
    OK(ns_release(&f.owner,NS_INTERFACE,deadline()));
    OK(ns_release(&f.owner,NS_INTERFACE,deadline())); CHECK(f.release_calls==1);
    close_all(&f);
}
static void partial_initialization(void) {
    struct fixture f; init(&f); OK(ns_acquire(&f.owner,NS_CONTEXT,deadline())); f.fail_kind=NS_DEVICE;
    CHECK(ns_acquire(&f.owner,NS_DEVICE,deadline())==NS_BACKEND);
    CHECK(ns_resource(&f.owner,NS_DEVICE)->fact==NS_HELD);
    CHECK(ns_acquire(&f.owner,NS_INTERFACE,deadline())==NS_STATE);
    CHECK(ns_release(&f.owner,NS_CONTEXT,deadline())==NS_BUSY);
    close_all(&f);
}
static void unknown_acquisition(void) {
    struct fixture f; init(&f); f.unknown_acquire=1;
    CHECK(ns_acquire(&f.owner,NS_CONTEXT,deadline())==NS_BACKEND);
    CHECK(ns_release(&f.owner,NS_CONTEXT,deadline())==NS_STATE);
    CHECK(ns_acquire(&f.owner,NS_DEVICE,deadline())==NS_STATE);
    OK(ns_inspect(&f.owner,NS_CONTEXT,deadline()));
    CHECK(ns_resource(&f.owner,NS_CONTEXT)->fact==NS_HELD); CHECK(f.owner.stopped);
    close_all(&f);
}
static void mismatched_evidence(void) {
    struct fixture f; init(&f); f.wrong_id=1;
    CHECK(ns_acquire(&f.owner,NS_CONTEXT,deadline())==NS_CONTRACT);
    CHECK(ns_resource(&f.owner,NS_CONTEXT)->fact==NS_UNKNOWN);
    CHECK(ns_release(&f.owner,NS_CONTEXT,deadline())==NS_STATE);
    OK(ns_inspect(&f.owner,NS_CONTEXT,deadline())); close_all(&f);
}
static void uncertain_release(void) {
    struct fixture f; open_all(&f); f.release_unknown=1;
    CHECK(ns_release(&f.owner,NS_INTERFACE,deadline())==NS_BACKEND);
    CHECK(!f.handles[NS_INTERFACE]); CHECK(ns_resource(&f.owner,NS_INTERFACE)->fact==NS_UNKNOWN);
    CHECK(ns_release(&f.owner,NS_INTERFACE,deadline())==NS_STATE);
    CHECK(ns_release(&f.owner,NS_DEVICE,deadline())==NS_BUSY);
    OK(ns_inspect(&f.owner,NS_INTERFACE,deadline())); f.release_unknown=0; close_all(&f);
}
static void release_error_with_fact(void) {
    struct fixture f; open_all(&f); f.release_warning=1;
    CHECK(ns_release(&f.owner,NS_INTERFACE,deadline())==NS_BACKEND);
    CHECK(ns_resource(&f.owner,NS_INTERFACE)->fact==NS_ABSENT);
    CHECK(ns_resource(&f.owner,NS_INTERFACE)->last.error==-8);
    f.release_warning=0; close_all(&f);
}
static void expired_before_callback(void) {
    struct fixture f; init(&f);
    CHECK(ns_acquire(&f.owner,NS_CONTEXT,0)==NS_TIMEOUT); CHECK(!f.acquire_calls);
    OK(ns_owner_dispose(&f.owner));
}
static void late_acquisition(void) {
    struct fixture f; init(&f); f.late_acquire=1;
    CHECK(ns_acquire(&f.owner,NS_CONTEXT,ns_now_ms()+100)==NS_TIMEOUT);
    CHECK(ns_resource(&f.owner,NS_CONTEXT)->fact==NS_HELD);
    close_all(&f);
}
static void callback_return_is_not_join(void) {
    struct fixture f; open_all(&f); struct gate g; gate_init(&g);
    g.borrowed_parent=f.handles[NS_INTERFACE]; CHECK(!pthread_key_create(&g.key,tls_destructor));
    char original[]="abcdef"; struct ns_ticket ticket;
    OK(ns_submit(&f.owner,NS_WRITE,original,6,write_with_tls,&g,NULL,&ticket));
    memset(original,'X',6); gate_go(&g); /* Worker sees its native copy, not mutated caller storage. */
    pthread_mutex_lock(&g.mutex);
    while (!g.entered_destructor) pthread_cond_wait(&g.cond,&g.mutex);
    pthread_mutex_unlock(&g.mutex);
    struct ns_report r; OK(ns_observe(&f.owner,ticket,ns_now_ms()+10,&r));
    CHECK(r.callback_returned && !r.joined && r.deadline_expired);
    CHECK(ns_retire(&f.owner,ticket)==NS_BUSY);
    CHECK(ns_release(&f.owner,NS_INTERFACE,deadline())==NS_BUSY);
    CHECK(ns_owner_dispose(&f.owner)==NS_BUSY);
    pthread_mutex_lock(&g.mutex); g.allow_destructor=1; pthread_cond_broadcast(&g.cond); pthread_mutex_unlock(&g.mutex);
    r=finished(&f.owner,ticket); CHECK(r.count_valid && r.result.count==6);
    OK(ns_retire(&f.owner,ticket)); CHECK(!pthread_key_delete(g.key)); gate_destroy(&g); close_all(&f);
}
static void cancelled_partial_read(void) {
    struct fixture f; open_all(&f); struct gate g; gate_init(&g); struct ns_ticket ticket;
    OK(ns_submit(&f.owner,NS_READ,NULL,16,read_cancelled,&g,NULL,&ticket));
    OK(ns_request_cancel(&f.owner,ticket));
    CHECK(ns_release(&f.owner,NS_INTERFACE,deadline())==NS_BUSY);
    gate_go(&g); struct ns_report r=finished(&f.owner,ticket);
    CHECK(r.result.status==77 && r.count_valid && r.result.count==5);
    unsigned char output[10]; memset(output,0xaa,sizeof(output)); size_t copied=123;
    CHECK(ns_copy_read(&f.owner,ticket,output,4,&copied)==NS_RESULT); CHECK(copied==123 && output[0]==0xaa);
    OK(ns_copy_read(&f.owner,ticket,output,sizeof(output),&copied)); CHECK(copied==5);
    CHECK(!memcmp(output,(unsigned char[]){1,2,0,255,99},5)); CHECK(output[5]==0xaa);
    OK(ns_retire(&f.owner,ticket)); gate_destroy(&g); close_all(&f);
}
static void stale_and_foreign_tickets(void) {
    struct fixture a,b; open_all(&a); open_all(&b); struct ns_ticket ta,tb;
    OK(ns_submit(&a.owner,NS_READ,NULL,1,immediate,NULL,NULL,&ta));
    OK(ns_submit(&b.owner,NS_READ,NULL,1,immediate,NULL,NULL,&tb));
    CHECK(ta.call==tb.call && ta.owner!=tb.owner);
    struct ns_report r; CHECK(ns_observe(&a.owner,tb,deadline(),&r)==NS_STALE);
    finished(&a.owner,ta); finished(&b.owner,tb); OK(ns_retire(&a.owner,ta)); OK(ns_retire(&b.owner,tb));
    struct ns_ticket newer; OK(ns_submit(&a.owner,NS_READ,NULL,1,immediate,NULL,NULL,&newer));
    CHECK(newer.call!=ta.call); CHECK(ns_retire(&a.owner,ta)==NS_STALE);
    finished(&a.owner,newer); OK(ns_retire(&a.owner,newer)); close_all(&a); close_all(&b);
}
static void invalid_count_is_not_data(void) {
    struct fixture f; open_all(&f); struct ns_ticket ticket;
    OK(ns_submit(&f.owner,NS_READ,NULL,8,bad_count,NULL,NULL,&ticket));
    struct ns_report r=finished(&f.owner,ticket); CHECK(!r.count_valid && r.result.count==9 && f.owner.stopped);
    unsigned char out[8]; size_t copied=0;
    CHECK(ns_copy_read(&f.owner,ticket,out,sizeof(out),&copied)==NS_RESULT);
    OK(ns_retire(&f.owner,ticket));
    CHECK(ns_submit(&f.owner,NS_READ,NULL,1,immediate,NULL,NULL,&ticket)==NS_STATE); close_all(&f);
}
static unsigned spawn_calls,fail_spawn;
static int failing_spawn(pthread_t *t,const pthread_attr_t *a,void *(*fn)(void *),void *arg) {
    if (++spawn_calls==fail_spawn) return EAGAIN;
    return pthread_create(t,a,fn,arg);
}
static void thread_start_failures(void) {
    for (fail_spawn=1;fail_spawn<=2;++fail_spawn) {
        struct fixture f; open_all(&f); spawn_calls=0; struct ns_ticket ticket={99,99};
        CHECK(ns_submit(&f.owner,NS_READ,NULL,8,immediate,NULL,failing_spawn,&ticket)==NS_THREAD);
        CHECK(ticket.owner==99 && ticket.call==99 && !f.owner.active);
        OK(ns_debug_wait_empty(deadline())); close_all(&f);
    }
}
static void cancel_does_not_kill_worker(void) {
    struct fixture f; open_all(&f); struct gate g; gate_init(&g); struct ns_ticket ticket;
    OK(ns_submit(&f.owner,NS_READ,NULL,1,ignore_cancel,&g,NULL,&ticket));
    OK(ns_request_cancel(&f.owner,ticket)); CHECK(ns_request_cancel(&f.owner,ticket)==NS_STATE);
    struct ns_report r; OK(ns_observe(&f.owner,ticket,ns_now_ms()+10,&r));
    CHECK(!r.joined && r.cancel_requested); CHECK(ns_retire(&f.owner,ticket)==NS_BUSY);
    gate_go(&g); r=finished(&f.owner,ticket); CHECK(r.result.status==0 && r.cancel_requested);
    OK(ns_retire(&f.owner,ticket)); gate_destroy(&g); close_all(&f);
}
static void cleanup_budget_and_external_evidence(void) {
    struct fixture f; init(&f); OK(ns_acquire(&f.owner,NS_CONTEXT,deadline())); f.retain_release=1;
    for (unsigned i=0;i<NS_MAX_CLEANUP_CALLS;++i) CHECK(ns_release(&f.owner,NS_CONTEXT,deadline())==NS_BACKEND);
    CHECK(ns_release(&f.owner,NS_CONTEXT,deadline())==NS_LIMIT); CHECK(f.release_calls==NS_MAX_CLEANUP_CALLS);
    /* Explicit TEST provider recovery, no workers: simulate out-of-band local
       resource disposal, then prove it via its registry instead of a blind retry. */
    free(f.handles[0]); f.handles[0]=NULL;
    OK(ns_inspect(&f.owner,NS_CONTEXT,deadline())); OK(ns_owner_dispose(&f.owner));
}
static void owner_reinitialization_requires_disposal(void) {
    struct fixture f; open_all(&f); uint64_t old_tag=f.owner.tag;
    CHECK(ns_owner_init(&f.owner,&ops,&f)==NS_STATE);
    CHECK(f.owner.tag==old_tag && ns_resource(&f.owner,NS_INTERFACE)->fact==NS_HELD);
    close_all(&f); OK(ns_owner_init(&f.owner,&ops,&f)); CHECK(f.owner.tag!=old_tag);
    OK(ns_owner_dispose(&f.owner));
}
static void exit_without_result(const struct ns_io *io,struct ns_work_result *r,void *arg) {
    (void)io; (void)r; (void)arg; pthread_exit(NULL);
}
static void thread_exit_is_not_success(void) {
    struct fixture f; open_all(&f); struct ns_ticket ticket;
    OK(ns_submit(&f.owner,NS_READ,NULL,8,exit_without_result,NULL,NULL,&ticket));
    struct ns_report r=finished(&f.owner,ticket);
    CHECK(!r.callback_returned && !r.count_valid && r.result.status==NS_RESULT);
    unsigned char out[8]; size_t copied=123;
    CHECK(ns_copy_read(&f.owner,ticket,out,sizeof(out),&copied)==NS_RESULT); CHECK(copied==123);
    OK(ns_retire(&f.owner,ticket)); close_all(&f);
}
static void resource_callback_reentry(void) {
    struct fixture f; init(&f); f.reenter=1;
    OK(ns_acquire(&f.owner,NS_CONTEXT,deadline())); CHECK(f.acquire_calls==1); close_all(&f);
}
static void foreign_controller(const struct ns_io *io,struct ns_work_result *r,void *arg) {
    struct ns_owner *owner=arg;
    CHECK(ns_owner_dispose(owner)==NS_ARGUMENT);
    CHECK(ns_release(owner,NS_INTERFACE,deadline())==NS_ARGUMENT);
    io->input[0]=42; *r=(struct ns_work_result){0,1,1};
}
static void controller_affinity(void) {
    struct fixture f; open_all(&f); struct ns_ticket ticket;
    OK(ns_submit(&f.owner,NS_READ,NULL,1,foreign_controller,&f.owner,NULL,&ticket));
    finished(&f.owner,ticket); OK(ns_retire(&f.owner,ticket)); close_all(&f);
}
static void retire_without_observe_preserves_failure(void) {
    struct fixture f; open_all(&f); struct ns_ticket ticket;
    OK(ns_submit(&f.owner,NS_READ,NULL,8,bad_count,NULL,NULL,&ticket));
    int error; uint64_t end=deadline();
    while ((error=ns_retire(&f.owner,ticket))==NS_BUSY) {
        CHECK(ns_now_ms()<end); struct timespec delay={0,1000000}; nanosleep(&delay,NULL);
    }
    CHECK(error==NS_OK && f.owner.stopped); close_all(&f);
}
static void invalid_arguments_do_not_submit(void) {
    struct fixture f; open_all(&f); struct ns_ticket ticket={0,0};
    CHECK(ns_submit(&f.owner,NS_READ,NULL,0,immediate,NULL,NULL,&ticket)==NS_ARGUMENT);
    CHECK(ns_submit(&f.owner,NS_READ,NULL,NS_MAX_BUFFER+1u,immediate,NULL,NULL,&ticket)==NS_ARGUMENT);
    CHECK(ns_submit(&f.owner,NS_WRITE,NULL,1,immediate,NULL,NULL,&ticket)==NS_ARGUMENT);
    CHECK(ns_acquire(&f.owner,(enum ns_kind)99,deadline())==NS_ARGUMENT);
    CHECK(!f.owner.active && ticket.owner==0); close_all(&f);
}
static void stress(void) {
    struct fixture f; open_all(&f);
    for (unsigned i=0;i<200;++i) {
        struct ns_ticket ticket; unsigned char data[64]; size_t count=0;
        OK(ns_submit(&f.owner,NS_READ,NULL,sizeof(data),immediate,NULL,NULL,&ticket));
        struct ns_report r=finished(&f.owner,ticket); CHECK(r.count_valid);
        OK(ns_copy_read(&f.owner,ticket,data,sizeof(data),&count)); CHECK(count==sizeof(data));
        for (size_t j=0;j<count;++j) CHECK(data[j]==0x5a);
        OK(ns_retire(&f.owner,ticket));
    }
    close_all(&f);
}
int main(int argc,char **argv) {
    void (*cases[])(void)={hierarchy,partial_initialization,unknown_acquisition,mismatched_evidence,
        uncertain_release,release_error_with_fact,expired_before_callback,late_acquisition,
        callback_return_is_not_join,cancelled_partial_read,stale_and_foreign_tickets,invalid_count_is_not_data,
        thread_start_failures,cancel_does_not_kill_worker,cleanup_budget_and_external_evidence,
        owner_reinitialization_requires_disposal,thread_exit_is_not_success,
        resource_callback_reentry,controller_affinity,
        retire_without_observe_preserves_failure,invalid_arguments_do_not_submit,stress};
    size_t total=sizeof(cases)/sizeof(cases[0]),first=0,last=total;
    if (argc==2) {
        char *end; unsigned long index=strtoul(argv[1],&end,10); CHECK(!*end && index<total);
        first=(size_t)index; last=first+1;
    } else CHECK(argc==1);
    for (size_t i=first;i<last;++i) cases[i]();
    OK(ns_debug_wait_empty(deadline())); struct ns_live live=ns_debug_live();
    CHECK(!live.transfers && !live.buffers && !live.receipts);
    printf("{\"native_cases\":%zu,\"stress_transfers\":%u,\"live_transfers\":%zu,\"live_buffers\":%zu,\"live_receipts\":%zu,\"device_calls\":0}\n",
           last-first,last==total?200u:0u,live.transfers,live.buffers,live.receipts);
    return 0;
}
