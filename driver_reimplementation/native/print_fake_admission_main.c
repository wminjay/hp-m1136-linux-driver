/* SPDX-License-Identifier: GPL-2.0-or-later
 * FAKE ONLY startup rendezvous. The old transaction main and production guard
 * are included UNMODIFIED. No new production entry point is provided.
 * READY means image/plan ready, not journal/device/job readiness or approval.
 */
#ifndef PU_OFFLINE_TEST
#error "Admission rehearsal must link only reviewed fake symbols"
#endif
#ifdef PUJ_TEST_IO
#error "This rehearsal uses the normal fake transaction, not fault environment knobs"
#endif
#define main pu_existing_fake_transaction_main
#include "print_usb_transaction_main.c"
#undef main

#define PA_SIZE 64u
static const unsigned char pa_magic[16]="M1136FAKEGATE1";
struct pa_facts {
    unsigned ready_bytes;
    int ready_close_returned, decision_eof, decision_close_returned, close_uncertain;
};
static void pa_u32(unsigned char *p,uint32_t n) {
    p[0]=(unsigned char)(n>>24);p[1]=(unsigned char)(n>>16);
    p[2]=(unsigned char)(n>>8);p[3]=(unsigned char)n;
}
static void pa_packet(unsigned char p[PA_SIZE],unsigned op,uint32_t pid,const unsigned char hash[32]) {
    memset(p,0,PA_SIZE);memcpy(p,pa_magic,16);p[16]=(unsigned char)op;
    pa_u32(p+20,pid);memcpy(p+24,hash,32);
}
static int pa_pipe(int fd,int mode) {
    struct stat st;int flags=fcntl(fd,F_GETFL);
    return fd>=3 && !fstat(fd,&st) && S_ISFIFO(st.st_mode) && flags>=0 &&
           (flags&O_ACCMODE)==mode && !(flags&O_NONBLOCK);
}
static void pa_close(int fd,int *returned,struct pa_facts *f) {
    if(close(fd)) f->close_uncertain=1;else *returned=1;
}
/* Takes ownership of BOTH validated, distinct inherited pipe ends. One close
 * attempt per known fd. No EINTR/close retry and no hard deadline promise.
 * Closing a pipe may release a peer; accepted GO bytes cannot be retracted.
 */
static int pa_wait(int ready,int decision,const unsigned char pin[32],struct pa_facts *f) {
    unsigned char packet[PA_SIZE],expected[PA_SIZE];size_t offset=0;
    int go=0;pid_t pid=getpid();
    if(pid<=0 || (uintmax_t)pid>INT_MAX) goto cleanup;
    pa_packet(packet,1,(uint32_t)pid,pin);
    for(unsigned calls=0;offset<PA_SIZE && calls<PA_SIZE;++calls) {
        if(stopped) goto close_ready;
        ssize_t n=write(ready,packet+offset,PA_SIZE-offset);
        if(n<=0 || (uintmax_t)n>(uintmax_t)(PA_SIZE-offset)) goto close_ready;
        offset+=(size_t)n;f->ready_bytes=(unsigned)offset;
    }
 close_ready:
    pa_close(ready,&f->ready_close_returned,f);ready=-1;
    if(offset!=PA_SIZE || f->close_uncertain || stopped) goto cleanup;
    offset=0;
    for(unsigned calls=0;offset<PA_SIZE && calls<PA_SIZE;++calls) {
        if(stopped) goto cleanup;
        ssize_t n=read(decision,packet+offset,PA_SIZE-offset);
        if(n<=0 || (uintmax_t)n>(uintmax_t)(PA_SIZE-offset)) goto cleanup;
        offset+=(size_t)n;
    }
    if(offset!=PA_SIZE || stopped) goto cleanup;
    unsigned char extra;
    if(read(decision,&extra,1)!=0 || stopped) goto cleanup;
    f->decision_eof=1;
    pa_packet(expected,2,(uint32_t)pid,pin);
    go=!memcmp(packet,expected,PA_SIZE);
 cleanup:
    if(ready>=0) pa_close(ready,&f->ready_close_returned,f);
    pa_close(decision,&f->decision_close_returned,f);
    return go && !stopped && !f->close_uncertain && f->ready_close_returned && f->decision_close_returned;
}
static int pa_plan(int registry,int bundle,const unsigned char pin[32]) {
    struct stat a,b;struct pu_plan plan;size_t n=0;
    unsigned char hash[32],job_pin[32],manifest_pin[32];
    if(private_directory(registry,&a) || private_directory(bundle,&b) ||
       (a.st_dev==b.st_dev && a.st_ino==b.st_ino)) return 0;
    unsigned char *capsule=load(bundle,"plan.bin",PU_PLAN_SIZE,PU_PLAN_SIZE,&n);
    if(!capsule) return 0;
    int valid=!pu_job_sha256(capsule,n,hash) && !memcmp(hash,pin,32) && !puj_parse_plan(capsule,n,&plan);
    free(capsule);
    if(!valid) return 0;
    if(unhex("5fdd2ce82d546594c6ea2332176c30d5fe8803450bb4eb6627211ad3c8428623",job_pin) ||
       unhex("2dc06d8992cace8d331654711c02cd788f7c1f3e416b88f9b10ee21c07492b4d",manifest_pin)) return 0;
    return plan.offline && plan.registry_dev==(uint64_t)a.st_dev && plan.registry_ino==(uint64_t)a.st_ino &&
           plan.job_bytes==2807 && !memcmp(plan.job_sha256,job_pin,32) && !memcmp(plan.manifest_sha256,manifest_pin,32) &&
           plan.target.bus==1 && plan.target.address==7 && plan.target.port_count==2 &&
           plan.target.ports[0]==1 && plan.target.ports[1]==2 && !strcmp(plan.target.serial,"TEST-M1136") &&
           plan.target.call_timeout_ms==100 && plan.target.total_timeout_ms==1000;
}
int main(int argc,char **argv) {
    struct pa_facts facts={0};int go=0;
    /* No --help dispatch to the original entry; this is a separate test CLI. */
    if(argc!=10 || strcmp(argv[1],"--admission-fake") || strcmp(argv[2],"--execute") ||
       strcmp(argv[3],"--service-window-confirmed") || strcmp(argv[4],"--usb-lifecycle-ack")) goto denied;
    int registry=fd_number(argv[5]),bundle=fd_number(argv[6]),ready=fd_number(argv[8]),decision=fd_number(argv[9]);
    unsigned char pin[32];
    if(registry<3 || bundle<3 || ready<3 || decision<3 || registry==bundle || ready==decision ||
       ready==registry || ready==bundle || decision==registry || decision==bundle ||
       !pa_pipe(ready,O_WRONLY) || !pa_pipe(decision,O_RDONLY) || unhex(argv[7],pin)) goto denied;
    /* Only validated pipe endpoints are adopted/closed explicitly. On malformed
     * arguments process exit closes inherited descriptors; no device work runs. */
    struct sigaction action;memset(&action,0,sizeof(action));sigemptyset(&action.sa_mask);
    action.sa_handler=stop_handler;
    if(sigaction(SIGINT,&action,NULL) || sigaction(SIGTERM,&action,NULL)) goto adopted_denied;
    action.sa_handler=SIG_IGN;
    if(sigaction(SIGPIPE,&action,NULL) || !pa_plan(registry,bundle,pin)) goto adopted_denied;
    go=pa_wait(ready,decision,pin,&facts);
    if(go) {
        char *legacy[8]={argv[0],argv[2],argv[3],argv[4],argv[5],argv[6],argv[7],NULL};
        return pu_existing_fake_transaction_main(7,legacy);
    }
    goto denied;
 adopted_denied:
    pa_close(ready,&facts.ready_close_returned,&facts);pa_close(decision,&facts.decision_close_returned,&facts);
 denied:
    printf("{\"admission_test_only\":true,\"legacy_main_called\":false,\"ready_bytes\":%u,"
           "\"ready_close_returned\":%d,\"complete_decision_eof_observed\":%d,\"decision_close_returned\":%d,"
           "\"pipe_close_uncertain\":%d,\"fake_init_calls\":%u,\"fake_bulk_calls\":%u,"
           "\"safe_to_retry\":false,\"device_print_verified\":false}\n",facts.ready_bytes,
           facts.ready_close_returned,facts.decision_eof,facts.decision_close_returned,facts.close_uncertain,
           pf.init_calls,pf.bulk_calls);
    return fflush(stdout)?126:125;
}
