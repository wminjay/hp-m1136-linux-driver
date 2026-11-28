#define _DEFAULT_SOURCE 1
#define _DARWIN_C_SOURCE 1
#include "driver_reimplementation/native/scanner_mapped_owner.h"
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/socket.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static void pause_ms(void) { struct timespec t={0,1000000}; (void)nanosleep(&t,NULL); }
static void complete(mm_owner *o) {
    int rc=MM_PENDING;
    for (unsigned i=0;i<100 && rc==MM_PENDING;i++) rc=mm_observe(o,50);
    assert(rc==MM_OK && o->acknowledged && !o->pending);
}
static void reap(mm_owner *o) {
    int rc=MM_PENDING;
    for (unsigned i=0;i<1000 && rc==MM_PENDING;i++) { rc=mm_reap(o); if (rc==MM_PENDING) pause_ms(); }
    assert(rc==MM_OK && o->reaped && o->status_known);
}
static void finish(mm_owner *o) {
    if (!o->stop_attempted && !o->reaped) assert(mm_request_stop(o)==MM_OK);
    if (!o->reaped) reap(o);
    assert(mm_dispose(o)==MM_OK && o->disposed && !o->map);
}
static uint64_t ready(mm_owner *o,unsigned value) {
    uint64_t token=0;
    assert(mm_fill(o,value,0)==MM_OK); complete(o); assert(mm_borrow(o,&token)==MM_OK && token);
    return token;
}
static void check(mm_owner *o,uint64_t token,unsigned value) {
    unsigned char data[MM_BYTES]; memset(data,0xff,sizeof(data));
    assert(mm_copy(o,token,0,data,sizeof(data))==MM_OK);
    for (unsigned i=0;i<MM_BYTES;i++) assert(data[i]==value);
}
static void *foreign_thread(void *p) {
    mm_owner *o=p;
    assert(mm_request_stop(o)==MM_STATE); assert(mm_dispose(o)==MM_STATE);
    assert(mm_fill(o,1,0)==MM_STATE); return NULL;
}
static volatile sig_atomic_t signalled;
static void handler(int sig) { (void)sig; signalled=1; }

int main(int argc,char **argv) {
    struct rlimit zero={0,0}; assert(setrlimit(RLIMIT_CORE,&zero)==0);
    assert(argc==2); const char *name=argv[1]; mm_owner o={0}; assert(mm_open(&o)==MM_OK);
    unsigned iterations=1; int retained=0;
    if (!strcmp(name,"roundtrip")) {
        uint64_t t=ready(&o,0x5a); check(&o,t,0x5a); assert(mm_return(&o,t)==MM_OK); finish(&o);
    } else if (!strcmp(name,"held")) {
        assert(mm_fill(&o,7,1)==MM_OK); assert(mm_observe(&o,1)==MM_PENDING);
        assert(mm_dispose(&o)==MM_STATE); assert(mm_fill(&o,8,0)==MM_STATE);
        assert(mm_release_test_gate(&o)==MM_OK); assert(mm_release_test_gate(&o)==MM_STATE);
        complete(&o); finish(&o);
    } else if (!strcmp(name,"ack-not-exit")) {
        assert(mm_fill(&o,8,0)==MM_OK); complete(&o);
        assert(mm_reap(&o)==MM_PENDING); assert(mm_dispose(&o)==MM_STATE); finish(&o);
    } else if (!strcmp(name,"lease-blocks-write")) {
        uint64_t t=ready(&o,9); assert(mm_fill(&o,10,0)==MM_STATE); check(&o,t,9);
        assert(mm_return(&o,t)==MM_OK); finish(&o);
    } else if (!strcmp(name,"stale-lease")) {
        uint64_t t=ready(&o,9),u=0; assert(mm_return(&o,t)==MM_OK);
        assert(mm_borrow(&o,&u)==MM_OK && t!=u); unsigned char c;
        assert(mm_copy(&o,t,0,&c,1)==MM_STATE); assert(mm_return(&o,t)==MM_STATE);
        assert(mm_return(&o,u)==MM_OK); finish(&o);
    } else if (!strcmp(name,"foreign-lease")) {
        uint64_t a=ready(&o,1); assert(mm_return(&o,a)==MM_OK); finish(&o);
        mm_owner other={0}; assert(mm_open(&other)==MM_OK);
        uint64_t b=ready(&other,2); unsigned char c;
        assert(a!=b); assert(mm_copy(&other,a,0,&c,1)==MM_STATE);
        assert(mm_return(&other,b)==MM_OK); finish(&other);
    } else if (!strcmp(name,"lease-budget")) {
        assert(mm_fill(&o,3,0)==MM_OK); complete(&o); uint64_t t[MM_LEASES],extra=0;
        for (unsigned i=0;i<MM_LEASES;i++) assert(mm_borrow(&o,&t[i])==MM_OK);
        assert(mm_borrow(&o,&extra)==MM_STATE && !extra); assert(mm_lease_count(&o)==MM_LEASES);
        for (unsigned i=0;i<MM_LEASES;i++) assert(mm_return(&o,t[i])==MM_OK);
        finish(&o);
    } else if (!strcmp(name,"bounds")) {
        uint64_t t=ready(&o,0x80); unsigned char c;
        assert(mm_copy(&o,t,SIZE_MAX,&c,1)==MM_ARGUMENT);
        assert(mm_copy(&o,t,1,&c,SIZE_MAX)==MM_ARGUMENT);
        assert(mm_copy(&o,t,MM_BYTES,&c,1)==MM_ARGUMENT);
        assert(mm_copy(&o,t,MM_BYTES,&c,0)==MM_OK);
        assert(mm_copy(&o,t,0,NULL,1)==MM_ARGUMENT);
        assert(mm_return(&o,t)==MM_OK); finish(&o);
    } else if (!strcmp(name,"stop-not-exit")) {
        assert(mm_request_stop(&o)==MM_OK); assert(mm_dispose(&o)==MM_STATE);
        assert(mm_request_stop(&o)==MM_STATE); reap(&o); finish(&o);
    } else if (!strcmp(name,"reap-with-lease")) {
        uint64_t t=ready(&o,4); assert(mm_request_stop(&o)==MM_OK); reap(&o);
        assert(mm_dispose(&o)==MM_STATE); check(&o,t,4);
        assert(mm_return(&o,t)==MM_OK); finish(&o);
    } else if (!strcmp(name,"stop-held")) {
        assert(mm_fill(&o,42,1)==MM_OK); assert(mm_observe(&o,1)==MM_PENDING);
        assert(mm_request_stop(&o)==MM_OK); reap(&o);
        assert(o.pending && !o.acknowledged && !o.gate_attempted && o.failed); finish(&o);
    } else if (!strcmp(name,"kill-child")) {
        uint64_t t=ready(&o,6); assert(kill(o.child,SIGKILL)==0); reap(&o);
        assert(WIFSIGNALED(o.wait_status) && WTERMSIG(o.wait_status)==SIGKILL && o.failed);
        assert(mm_dispose(&o)==MM_STATE); check(&o,t,6); assert(mm_return(&o,t)==MM_OK); finish(&o);
    } else if (!strcmp(name,"interrupt")) {
        struct sigaction action={0}; action.sa_handler=handler; sigemptyset(&action.sa_mask);
        assert(sigaction(SIGUSR1,&action,NULL)==0); assert(mm_fill(&o,7,1)==MM_OK);
        pid_t helper=fork(); assert(helper>=0);
        if (!helper) { for (unsigned i=0;i<10;i++) pause_ms(); kill(getppid(),SIGUSR1); _exit(0); }
        int rc=mm_observe(&o,50); assert(rc==MM_SYSTEM && signalled && o.failed && o.pending);
        int status; assert(waitpid(helper,&status,0)==helper && WIFEXITED(status) && WEXITSTATUS(status)==0);
        assert(mm_release_test_gate(&o)==MM_STATE); finish(&o);
    } else if (!strcmp(name,"wrong-thread")) {
        pthread_t thread; assert(pthread_create(&thread,NULL,foreign_thread,&o)==0);
        assert(pthread_join(thread,NULL)==0); finish(&o);
    } else if (!strcmp(name,"wrong-process")) {
        pid_t helper=fork(); assert(helper>=0);
        if (!helper) _exit(mm_dispose(&o)==MM_STATE?0:99);
        int status; assert(waitpid(helper,&status,0)==helper && WIFEXITED(status) && WEXITSTATUS(status)==0); finish(&o);
    } else if (!strcmp(name,"stolen-reap")) {
        assert(mm_request_stop(&o)==MM_OK); int status;
        assert(waitpid(o.child,&status,0)==o.child); assert(mm_reap(&o)==MM_SYSTEM);
        assert(!o.reaped && !o.status_known); assert(mm_dispose(&o)==MM_STATE);
        retained=1; /* Deliberately retained until THIS test process exits. */
    } else if (!strcmp(name,"uncertain-close")) {
        assert(mm_request_stop(&o)==MM_OK); reap(&o);
        int old=o.fd[1]; assert(close(old)==0); /* Test-only premature close. */
        assert(mm_dispose(&o)==MM_SYSTEM && o.close_unknown && !o.disposed);
        int pair[2]; assert(socketpair(AF_UNIX,SOCK_STREAM,0,pair)==0);
        int extra=-1;
        if (pair[0]!=old && pair[1]!=old) { assert(dup2(pair[0],old)==old); extra=old; }
        assert(mm_dispose(&o)==MM_STATE); assert(fcntl(old,F_GETFD)>=0);
        if (extra>=0) assert(close(extra)==0);
        assert(close(pair[0])==0 && close(pair[1])==0);
        retained=1; /* Unknown original descriptor metadata not retried. */
    } else if (!strcmp(name,"reinit")) {
        void *old=o.map; pid_t child=o.child;
        assert(mm_open(&o)==MM_ARGUMENT && o.map==old && o.child==child); finish(&o);
        assert(mm_open(&o)==MM_ARGUMENT); assert(mm_dispose(&o)==MM_OK);
    } else if (!strcmp(name,"readonly")) {
        pid_t helper=fork(); assert(helper>=0);
        if (!helper) { *(volatile unsigned char *)(void *)o.map=1; _exit(99); }
        int status; assert(waitpid(helper,&status,0)==helper);
        assert(WIFSIGNALED(status) && (WTERMSIG(status)==SIGSEGV || WTERMSIG(status)==SIGBUS)); finish(&o);
    } else if (!strcmp(name,"single-owner")) {
        mm_owner other={0}; assert(mm_open(&other)==MM_STATE && !other.magic); finish(&o);
    } else if (!strcmp(name,"sequence-limit")) {
        o.sequence=UINT32_MAX; assert(mm_fill(&o,1,0)==MM_ARGUMENT && !o.pending); finish(&o);
    } else if (!strcmp(name,"killed-pending")) {
        assert(mm_fill(&o,13,1)==MM_OK); assert(kill(o.child,SIGKILL)==0); reap(&o);
        assert(o.failed && o.pending && !o.acknowledged); finish(&o);
    } else if (!strcmp(name,"reap-idempotent")) {
        assert(mm_request_stop(&o)==MM_OK); reap(&o); int status=o.wait_status;
        assert(mm_reap(&o)==MM_OK && o.wait_status==status); finish(&o);
    } else if (!strcmp(name,"stress")) {
        iterations=200;
        for (unsigned i=0;i<iterations;i++) { uint64_t t=ready(&o,i); check(&o,t,i); assert(mm_return(&o,t)==MM_OK); }
        finish(&o);
    } else { assert(!"unknown scenario"); }
    printf("{\"case\":\"%s\",\"iterations\":%u,\"reaped\":%u,\"disposed\":%u,\"failed\":%u,\"retained_until_process_exit\":%d}\n",
        name,iterations,o.reaped,o.disposed,o.failed,retained);
    return 0;
}
