/* SPDX-License-Identifier: GPL-2.0-or-later
 * Native checked API + FAKE libusb only. Sink below is TEST code, not a
 * production journal/launcher. File mode writes only beneath a private dir fd.
 */
#ifdef __APPLE__
#define _DARWIN_C_SOURCE 1 /* Expose O_NOFOLLOW alongside POSIX.1-2008 on macOS. */
#endif
#include "print_usb_linux.h"
#include "print_usb_fake.h"
#include "print_sha256.h"
#include <libusb.h>
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define CAP 1024
struct observation { struct pu_event e; unsigned init, opens, claims, bulk; };
struct recorder {
    int fail_at, late_at, stop_at, fd, directory;
    unsigned used;
    struct observation observations[CAP];
};
static struct pu_target target(void) {
    struct pu_target t = {.bus=1,.address=7,.port_count=2,.ports={1,2},
        .serial="TEST-M1136",.call_timeout_ms=100,.total_timeout_ms=1000};
    return t;
}
static void clean(void) {
    assert(!pf.live_contexts && !pf.live_handles && !pf.live_lists && !pf.live_configs);
    assert(!pf.live_claimed && !pf.inflight);
    assert(pf.releases<=1 && pf.closes<=1 && pf.exits<=1 && pf.free_lists<=1 && pf.free_configs<=1);
}
static void reset(struct recorder *r) {
    memset(r,0,sizeof(*r));
    r->fail_at=r->late_at=r->stop_at=r->fd=r->directory=-1;
    pu_fake_reset();
}
static int record(void *opaque, const struct pu_event *e, const struct pu_report *facts) {
    struct recorder *r=opaque;
    assert(!pf.inflight && r->used<CAP && e->sequence==r->used);
    r->observations[r->used++]=(struct observation){*e,pf.init_calls,pf.opens,pf.claims,pf.bulk_calls};
    assert(facts->digest_checked && facts->digest_match);
    assert(facts->audit_callbacks==r->used && facts->audit_delivered==r->used-1);
    if(e->edge==PU_RETURN) {
        if(e->operation==PU_OP_INIT && e->native_result==0) assert(facts->context_opened);
        if(e->operation==PU_OP_OPEN && e->native_result==0) assert(facts->device_opened);
        if(e->operation==PU_OP_CLAIM && e->native_result==0) assert(facts->claimed);
        if(e->operation==PU_OP_CLOSE) assert(facts->close_returned && !e->has_native_result);
        if(e->operation==PU_OP_EXIT) assert(facts->exit_returned && !e->has_native_result);
        if(e->operation==PU_OP_BULK) {
            assert(e->has_native_result && e->has_raw_count && facts->bulk_attempted);
            assert(facts->last_raw_count==e->raw_count && facts->bulk_calls==pf.bulk_calls);
        }
    }
    if(r->fd>=0) {
        char line[1024];
        int n=snprintf(line,sizeof(line),
            "{\"schema\":\"native-audit-TEST-ONLY-v1\",\"sequence\":%u,\"operation\":%d,\"edge\":%d,"
            "\"offset\":%zu,\"length\":%zu,\"has_native_result\":%d,\"native_result\":%lld,"
            "\"has_raw_count\":%d,\"raw_count\":%d,\"confirmed_bytes\":%zu,"
            "\"claimed\":%d,\"close_returned\":%d,\"exit_returned\":%d,"
            "\"candidate_result\":%d,\"offline_test_build\":true,\"device_print_verified\":false}\n",
            e->sequence,(int)e->operation,(int)e->edge,e->offset,e->length,e->has_native_result,
            (long long)e->native_result,e->has_raw_count,e->raw_count,facts->confirmed_bytes,
            facts->claimed,facts->close_returned,facts->exit_returned,facts->result);
        assert(n>0 && (size_t)n<sizeof(line));
        size_t offset=0;
        for(unsigned i=0;offset<(size_t)n && i<64;++i) {
            ssize_t count=write(r->fd,line+offset,(size_t)n-offset);
            if(count<=0) return 1;
            offset+=(size_t)count;
        }
        if(offset!=(size_t)n) return 1;
        /* Inject loss of checkpoint AFTER ordinary file bytes were written.
         * It is not a real filesystem failure or native hardware experiment. */
        if((int)e->sequence==r->fail_at) { errno=EIO; return 1; }
        if(fsync(r->fd) || fsync(r->directory)) return 1;
    }
    if((int)e->sequence==r->late_at) pf.now+=10000;
    if((int)e->sequence==r->stop_at) { assert(pf.stop); *pf.stop=1; }
    return (int)e->sequence==r->fail_at;
}
static int execute(struct recorder *rec, unsigned char *job, size_t size, struct pu_report *r) {
    struct pu_target t=target();
    volatile sig_atomic_t stop=0; pf.stop=&stop; pf.expected=job; pf.expected_length=size;
    struct pu_audit a={.record=record,.user=rec};
    assert(!pu_job_sha256(job,size,a.expected_job_sha256));
    int code=pu_send_checked(&t,job,size,&stop,&a,r);
    assert(code==r->result); clean(); return code;
}
static unsigned first_event(const struct recorder *r, enum pu_operation op, enum pu_edge edge) {
    for(unsigned i=0;i<r->used;++i)
        if(r->observations[i].e.operation==op && r->observations[i].e.edge==edge) return i;
    assert(0); return 0;
}
static unsigned char *load(const char *path,size_t *size) {
    int fd=open(path,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC); assert(fd>=0);
    struct stat st; assert(!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_size>=0);
    assert((uintmax_t)st.st_size<=PSH_MAX_INPUT);
    *size=(size_t)st.st_size;
    unsigned char *data=malloc(*size ? *size : 1); assert(data);
    size_t offset=0;
    while(offset<*size) { ssize_t n=read(fd,data+offset,*size-offset); assert(n>0); offset+=(size_t)n; }
    unsigned char extra; assert(read(fd,&extra,1)==0); assert(!close(fd)); return data;
}
static void print_digest(const unsigned char hash[32]) {
    for(unsigned i=0;i<32;++i) printf("%02x",hash[i]);
}
int main(int argc,char **argv) {
    if(argc==3 && !strcmp(argv[1],"--hash")) {
        size_t n; unsigned char *data=load(argv[2],&n), hash[32];
        assert(!pu_job_sha256(data,n,hash)); print_digest(hash); puts(""); free(data); return 0;
    }
    size_t size=2*PU_CHUNK+17;
    unsigned char *job=malloc(size); assert(job);
    for(size_t i=0;i<size;++i) job[i]=(unsigned char)(i*37+11);
    struct recorder *rec=malloc(sizeof(*rec)), *baseline=malloc(sizeof(*baseline)); assert(rec && baseline);
    struct pu_report r;
    if(argc==2 && !strcmp(argv[1],"--legacy-guard")) {
        reset(rec); struct pu_target t=target(); volatile sig_atomic_t stop=0;
        assert(pu_send(&t,job,size,&stop,&r)==PU_AUDIT_REQUIRED);
        assert(!pf.init_calls && !pf.version_calls && !pf.clock_calls && !pf.opens && !pf.bulk_calls);
        puts("{\"legacy_rejected\":true,\"fake_usb\":true}");
        free(job); free(rec); free(baseline); return 0;
    }
    if(argc==5 && !strcmp(argv[1],"--journal")) {
        free(job); job=load(argv[4],&size); assert(size);
        reset(rec);
        /* Baseline event positions are collected in memory using fake symbols. */
        assert(execute(rec,job,size,&r)==PU_OK);
        unsigned failure=first_event(rec,PU_OP_BULK,PU_RETURN);
        reset(rec);
        assert(!strcmp(argv[2],"complete") || !strcmp(argv[2],"fail-return"));
        if(!strcmp(argv[2],"fail-return")) rec->fail_at=(int)failure;
        rec->directory=open(argv[3],O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC); assert(rec->directory>=0);
        struct stat st; assert(!fstat(rec->directory,&st) && S_ISDIR(st.st_mode));
        assert((st.st_mode&0777)==0700 && st.st_uid==geteuid());
        rec->fd=openat(rec->directory,"events.jsonl",O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
        assert(rec->fd>=0 && !fstat(rec->fd,&st) && st.st_nlink==1 && (st.st_mode&0777)==0600);
        int result=execute(rec,job,size,&r);
        assert(result==(!strcmp(argv[2],"complete") ? PU_OK : PU_AUDIT));
        assert(!close(rec->fd)); assert(!close(rec->directory));
        printf("{\"result\":\"%s\",\"digest\":\"",pu_result_name(result)); print_digest(r.job_sha256);
        printf("\",\"confirmed_bytes\":%zu,\"bulk_calls\":%u,\"callbacks\":%u,\"delivered\":%u,"
               "\"audit_failed\":%d,\"release_returned\":%d,\"close_returned\":%d,\"exit_returned\":%d,"
               "\"test_sink_only\":true,\"fake_usb\":true,\"device_print_verified\":false}\n",
               r.confirmed_bytes,r.bulk_calls,r.audit_callbacks,r.audit_delivered,r.audit_failed,
               r.release_returned,r.close_returned,r.exit_returned);
        free(job); free(rec); free(baseline); return 0;
    }
    assert(argc==1);
    reset(baseline); assert(execute(baseline,job,size,&r)==PU_OK);
    assert(r.digest_checked && r.digest_match && r.all_bytes_confirmed && pf.bulk_calls==3);
    assert(baseline->used==42 && r.audit_delivered==42 && !r.audit_failed);
    unsigned boundaries=baseline->used, scenarios=1;
    for(unsigned kind=0;kind<3;++kind) for(unsigned i=0;i<boundaries;++i) {
        reset(rec);
        if(kind==0) rec->fail_at=(int)i;
        else if(kind==1) rec->late_at=(int)i;
        else rec->stop_at=(int)i;
        int wanted=kind==0 ? PU_AUDIT : (kind==1 ? PU_DEADLINE : PU_STOPPED);
        int code=execute(rec,job,size,&r);
        if(code!=wanted) fprintf(stderr,"boundary %u kind %u: %s != %s\n",i,kind,pu_result_name(code),pu_result_name(wanted));
        assert(code==wanted);
        assert(pf.bulk_calls<=baseline->observations[i].bulk);
        assert(pf.init_calls<=baseline->observations[i].init);
        assert(pf.opens<=baseline->observations[i].opens);
        assert(pf.claims<=baseline->observations[i].claims);
        if(kind==0) {
            assert(r.audit_failed && r.audit_failed_sequence==i && r.audit_callbacks==i+1);
            assert(r.audit_delivered==i && rec->used==i+1);
        } else assert(!r.audit_failed);
        ++scenarios;
    }
    /* Raw transport failure precedes lost RETURN: both facts survive. */
    const int codes[]={LIBUSB_ERROR_TIMEOUT,LIBUSB_ERROR_IO,0,0,LIBUSB_ERROR_TIMEOUT};
    const int counts[]={7,7,7,-1,-1};
    const int results[]={PU_NATIVE,PU_NATIVE,PU_SHORT,PU_COUNT,PU_COUNT};
    for(unsigned i=0;i<5;++i) {
        reset(rec); pf.bulk_rc=codes[i]; pf.bulk_actual=counts[i];
        rec->fail_at=(int)first_event(baseline,PU_OP_BULK,PU_RETURN);
        pf.release_rc=LIBUSB_ERROR_IO;
        assert(execute(rec,job,size,&r)==results[i]);
        assert(r.audit_failed && r.native_rc==codes[i] && r.release_rc==LIBUSB_ERROR_IO);
        assert(pf.bulk_calls==1 && r.close_returned && r.exit_returned); ++scenarios;
    }
    /* Cleanup failure is independent from a logger failure at its RETURN. */
    reset(rec); pf.release_rc=LIBUSB_ERROR_IO;
    rec->fail_at=(int)first_event(baseline,PU_OP_RELEASE,PU_RETURN);
    assert(execute(rec,job,size,&r)==PU_CLEANUP);
    assert(r.audit_failed && r.release_rc==LIBUSB_ERROR_IO && r.all_bytes_confirmed); ++scenarios;
    /* Check every digest byte and mutable-buffer changes before entry. */
    struct pu_target t=target(); volatile sig_atomic_t stop=0;
    struct pu_audit a={.record=record,.user=rec};
    assert(!pu_job_sha256(job,size,a.expected_job_sha256));
    for(unsigned i=0;i<32;++i) {
        reset(rec); a.expected_job_sha256[i]^=1;
        assert(pu_send_checked(&t,job,size,&stop,&a,&r)==PU_DIGEST);
        assert(r.digest_checked && !r.digest_match && !rec->used && !pf.init_calls && !pf.version_calls);
        a.expected_job_sha256[i]^=1; clean(); ++scenarios;
    }
    reset(rec); job[size-1]^=1;
    assert(pu_send_checked(&t,job,size,&stop,&a,&r)==PU_DIGEST);
    job[size-1]^=1; clean(); ++scenarios;
    reset(rec);
    assert(pu_send_checked(&t,job,size,&stop,NULL,&r)==PU_AUDIT_REQUIRED);
    assert(!pf.clock_calls && !pf.init_calls && !pf.version_calls); ++scenarios;
    a.record=NULL;
    assert(pu_send_checked(&t,job,size,&stop,&a,&r)==PU_AUDIT_REQUIRED); ++scenarios;
    /* Invalid bounds fail before touching an inaccessible input extent. */
    a.record=record;
    assert(pu_send_checked(&t,job,PU_MAX_JOB+1,&stop,&a,&r)==PU_ARGUMENT); ++scenarios;
    unsigned char hash[32];
    assert(pu_job_sha256(job,PSH_MAX_INPUT+1,hash)==-1);
    assert(pu_job_sha256(NULL,1,hash)==-1 && pu_job_sha256(job,1,NULL)==-1);
    assert(!pu_job_sha256(NULL,0,hash)); ++scenarios;
    printf("{\"native_audit_cases\":%u,\"boundaries\":%u,\"fake_usb\":true,\"live_resources\":0}\n",scenarios,boundaries);
    free(job); free(rec); free(baseline); return 0;
}
