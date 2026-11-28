/* SPDX-License-Identifier: GPL-2.0-or-later
 * Dedicated native journal/checked-core integration. Production activation is
 * deliberately disabled pending launcher/build/runtime/service policy gates.
 * No path-selected registry, automatic retry, restore or device recovery.
 */
#ifdef __APPLE__
#define _DARWIN_C_SOURCE 1
#endif
#include "print_usb_journal.h"
#include "print_sha256.h"
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#ifdef PU_OFFLINE_TEST
#include "print_usb_fake.h"
#endif
#ifdef PUJ_TEST_IO
extern void puj_test_transport(void);
extern unsigned puj_test_writes,puj_test_syncs,puj_test_closes;
#endif
static volatile sig_atomic_t stopped;
static void stop_handler(int sig) { (void)sig;stopped=1; }
static int fd_number(const char *s) {
    unsigned v=0;if(!s || !*s) return -1;
    for(;*s;++s) {
        if(*s<'0' || *s>'9' || v>((unsigned)INT_MAX-(unsigned)(*s-'0'))/10) return -1;
        v=v*10+(unsigned)(*s-'0');
    }
    return v>=3 ? (int)v : -1;
}
static int unhex(const char *s,unsigned char out[32]) {
    if(strlen(s)!=64) return -1;
    for(unsigned i=0;i<32;++i) {
        unsigned v=0;
        for(unsigned k=0;k<2;++k) {
            unsigned char c=(unsigned char)s[i*2+k];unsigned x;
            if(c>='0' && c<='9') x=c-'0';else if(c>='a' && c<='f') x=c-'a'+10;else return -1;
            v=v*16+x;
        }
        out[i]=(unsigned char)v;
    }
    return 0;
}
static int private_directory(int fd,struct stat *st) {
    return fd<3 || fstat(fd,st) || !S_ISDIR(st->st_mode) || (st->st_mode&07777)!=0700 ||
           st->st_uid!=geteuid() || !st->st_nlink ? -1 : 0;
}
static int same(const struct stat *a,const struct stat *b) {
    if(a->st_dev!=b->st_dev || a->st_ino!=b->st_ino || a->st_mode!=b->st_mode || a->st_uid!=b->st_uid ||
       a->st_nlink!=b->st_nlink || a->st_size!=b->st_size) return 0;
#ifdef __APPLE__
    return a->st_mtimespec.tv_sec==b->st_mtimespec.tv_sec && a->st_mtimespec.tv_nsec==b->st_mtimespec.tv_nsec &&
           a->st_ctimespec.tv_sec==b->st_ctimespec.tv_sec && a->st_ctimespec.tv_nsec==b->st_ctimespec.tv_nsec;
#else
    return a->st_mtim.tv_sec==b->st_mtim.tv_sec && a->st_mtim.tv_nsec==b->st_mtim.tv_nsec &&
           a->st_ctim.tv_sec==b->st_ctim.tv_sec && a->st_ctim.tv_nsec==b->st_ctim.tv_nsec;
#endif
}
static unsigned char *load(int directory,const char *name,size_t bound,size_t exact,size_t *length) {
    struct stat before,opened,after;
    if(fstatat(directory,name,&before,AT_SYMLINK_NOFOLLOW) || !S_ISREG(before.st_mode) ||
       (before.st_mode&07777)!=0600 || before.st_uid!=geteuid() || before.st_nlink!=1 || before.st_size<=0 ||
       (uintmax_t)before.st_size>(uintmax_t)bound || (exact && (uintmax_t)before.st_size!=(uintmax_t)exact)) return NULL;
    int fd=openat(directory,name,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if(fd<0) return NULL;
    unsigned char *data=NULL;
    if(fstat(fd,&opened) || !same(&before,&opened)) goto done;
    *length=(size_t)opened.st_size;data=malloc(*length);if(!data) goto done;
    size_t offset=0;
    while(offset<*length) {
        if(stopped) goto rejected;
        ssize_t count=read(fd,data+offset,*length-offset);
        if(count<=0 || (uintmax_t)count>(uintmax_t)(*length-offset)) goto rejected;
        offset+=(size_t)count;
    }
    unsigned char extra;
    if(read(fd,&extra,1)!=0 || fstat(fd,&after) || !same(&opened,&after) ||
       fstatat(directory,name,&after,AT_SYMLINK_NOFOLLOW) || !same(&opened,&after)) goto rejected;
    goto done;
 rejected:
    free(data);data=NULL;
 done:
    if(close(fd)) { free(data);data=NULL; } /* Never retry close. */
    return data;
}
static int envelope(const unsigned char *data,size_t n) {
    static const unsigned char start[]="\033E\033%-12345X@PJL ENTER LANGUAGE=ZJS\nJZJZ";
    static const unsigned char end[]={0,0,0,16,0,0,0,1,0,0,0,0,0,0,0x5a,0x5a};
    return n>=sizeof(start)-1+sizeof(end) && !memcmp(data,start,sizeof(start)-1) && !memcmp(data+n-sizeof(end),end,sizeof(end));
}
static void usage(void) {
    puts("Native PRINT transaction integration; production activation DISABLED.\n"
         "Only audited fake-linked rehearsal builds may execute this path.\n"
         "Usage: --execute --service-window-confirmed --usb-lifecycle-ack REGISTRY_FD BUNDLE_FD PLAN_SHA256\n"
         "FDs are inherited, distinct private directories. Fixed leaves: plan.bin, manifest.json, offline-only.job.\n"
         "Registry dev/ino, approval ID, target, budgets and byte pins are bound by the external plan digest.\n"
         "Digest pins/flags are NOT authorization or service arbitration. Never retry an uncertain attempt.\n"
         "No private-document logging, recovery, retry or hard deadline guarantee; no paper-output proof.");
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--help")) { usage();return fflush(stdout)?3:0; }
#ifndef PU_OFFLINE_TEST
    /* Do not silently promote a test-integrated journal into a live launcher.
     * A future reviewed revision must supply build/runtime/authorization and
     * maintenance-window coordination, with separately approved Pi validation. */
    (void)argc;(void)argv;
    fputs("production_policy_not_enabled: no files or USB opened\n",stderr);return 2;
#endif
    if(argc!=7 || strcmp(argv[1],"--execute") || strcmp(argv[2],"--service-window-confirmed") || strcmp(argv[3],"--usb-lifecycle-ack")) {
        usage();return 2;
    }
    struct sigaction action;memset(&action,0,sizeof(action));action.sa_handler=stop_handler;sigemptyset(&action.sa_mask);
    if(sigaction(SIGINT,&action,NULL) || sigaction(SIGTERM,&action,NULL)) return 2;
#ifdef PU_OFFLINE_TEST
    pu_fake_reset();
#endif
    int registry=fd_number(argv[4]),bundle=fd_number(argv[5]),exit_code=2,called=0;
    const char *stage="inputs";
    struct stat registry_st,bundle_st;
    struct pu_journal journal;puj_init(&journal);
    struct pu_plan plan;struct pu_report report;memset(&report,0,sizeof(report));report.result=PU_ARGUMENT;
    unsigned char pin[32],hash[32],*capsule=NULL,*manifest=NULL,*data=NULL;
    size_t size=0;
    if(unhex(argv[6],pin) || private_directory(registry,&registry_st) || private_directory(bundle,&bundle_st) ||
       (registry_st.st_dev==bundle_st.st_dev && registry_st.st_ino==bundle_st.st_ino)) goto done;
    stage="plan";
    capsule=load(bundle,"plan.bin",PU_PLAN_SIZE,PU_PLAN_SIZE,&size);
    if(!capsule || pu_job_sha256(capsule,size,hash) || memcmp(hash,pin,32) || puj_parse_plan(capsule,size,&plan)) goto done;
#ifdef PU_OFFLINE_TEST
    if(!plan.offline) goto done;
#endif
    if((uint64_t)registry_st.st_dev!=plan.registry_dev || (uint64_t)registry_st.st_ino!=plan.registry_ino) goto done;
    stage="manifest";
    manifest=load(bundle,"manifest.json",128u*1024u,0,&size);
    if(!manifest || pu_job_sha256(manifest,size,hash) || memcmp(hash,plan.manifest_sha256,32)) goto done;
    /* Capsule producer validates manifest semantics; C binds approved exact
     * bytes, not arbitrary JSON/PJL semantic validity or caller authorization. */
    stage="job";
    data=load(bundle,"offline-only.job",PU_MAX_JOB,plan.job_bytes,&size);
    if(!data || !envelope(data,size) || pu_job_sha256(data,size,hash) || memcmp(hash,plan.job_sha256,32)) goto done;
    stage="reservation";
    if(puj_create(&journal,registry,capsule)) goto done;
    struct pu_audit audit={.record=puj_record,.user=&journal};memcpy(audit.expected_job_sha256,plan.job_sha256,32);
#ifdef PU_OFFLINE_TEST
    pf.expected=data;pf.expected_length=size;pf.stop=&stopped;
#endif
#ifdef PUJ_TEST_IO
    puj_test_transport();
#endif
    stage="transport";called=1;
    int result=pu_send_checked(&plan.target,data,size,&stopped,&audit,&report);
    /* No release/free underneath an in-flight call: this point is reached only
     * after the synchronous backend and its necessary cleanup have returned. */
    exit_code=result==PU_OK?0:1;
    stage="return-record";
    if(puj_finish(&journal,&report)) exit_code=3;
 done:
    if(puj_close(&journal)) exit_code=3;
    free(data);free(manifest);free(capsule);
    printf("{\"stage\":\"%s\",\"transport_called\":%s,\"transport_result\":\"%s\","
           "\"confirmed_bytes\":%zu,\"bulk_calls\":%u,\"audit_callbacks\":%u,\"audit_delivered\":%u,"
           "\"audit_failed\":%d,\"release_returned\":%d,\"close_returned\":%d,\"exit_returned\":%d,"
           "\"journal_created\":%d,\"journal_failed\":%d,\"journal_finished\":%d,\"journal_close_uncertain\":%d,"
           "\"acknowledged_records\":%u,\"exit_code_candidate\":%d,\"safe_to_retry\":false,\"device_print_verified\":false",
           stage,called?"true":"false",pu_result_name(report.result),report.confirmed_bytes,report.bulk_calls,
           report.audit_callbacks,report.audit_delivered,report.audit_failed,report.release_returned,report.close_returned,report.exit_returned,
           journal.created,journal.failed,journal.finished,journal.close_uncertain,journal.sequence,exit_code);
#ifdef PU_OFFLINE_TEST
    printf(",\"offline_test_build\":true,\"fake_init_calls\":%u,\"fake_opens\":%u,\"fake_claims\":%u,"
           "\"fake_releases\":%u,\"fake_closes\":%u,\"fake_exits\":%u,\"fake_live_resources\":%u",
           pf.init_calls,pf.opens,pf.claims,pf.releases,pf.closes,pf.exits,
           pf.live_contexts+pf.live_handles+pf.live_lists+pf.live_configs+pf.live_claimed+pf.inflight);
#endif
#ifdef PUJ_TEST_IO
    printf(",\"test_write_calls\":%u,\"test_fsync_calls\":%u,\"test_close_calls\":%u",puj_test_writes,puj_test_syncs,puj_test_closes);
#endif
    puts("}");
    return fflush(stdout)?3:exit_code;
}
