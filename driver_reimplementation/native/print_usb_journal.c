/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifdef __APPLE__
#define _DARWIN_C_SOURCE 1
#endif
#include "print_usb_journal.h"
#include "print_sha256.h"
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#ifdef PUJ_TEST_IO
#ifndef PU_OFFLINE_TEST
#error "Journal fault injection requires an explicitly offline test build"
#endif
extern ssize_t puj_test_write(int,const void *,size_t);
extern int puj_test_fsync(int);
extern int puj_test_close(int);
#define log_write puj_test_write
#define log_sync puj_test_fsync
#define log_close puj_test_close
#else
#define log_write write
#define log_sync fsync
#define log_close close
#endif
static uint32_t get32(const unsigned char *p) {
    return (uint32_t)p[0]<<24 | (uint32_t)p[1]<<16 | (uint32_t)p[2]<<8 | p[3];
}
static uint64_t get64(const unsigned char *p) { return (uint64_t)get32(p)<<32 | get32(p+4); }
static void put32(unsigned char *p,uint32_t v) {
    p[0]=(unsigned char)(v>>24);p[1]=(unsigned char)(v>>16);p[2]=(unsigned char)(v>>8);p[3]=(unsigned char)v;
}
static int zero(const unsigned char *p,size_t n) {
    for(size_t i=0;i<n;++i) if(p[i]) return 0;
    return 1;
}
int puj_parse_plan(const unsigned char *p,size_t n,struct pu_plan *out) {
    if(!p || !out || n!=PU_PLAN_SIZE || memcmp(p,"M1136P1\0",8) || p[8]>1 ||
       !zero(p+9,3) || p[35] || !zero(p+162,6)) return -1;
    struct pu_plan v; memset(&v,0,sizeof(v));
    v.offline=p[8];v.job_bytes=get32(p+12);
    v.target.call_timeout_ms=get32(p+16);v.target.total_timeout_ms=get32(p+20);
    v.target.bus=p[24];v.target.address=p[25];v.target.port_count=p[26];
    unsigned serial=p[27];
    if(!v.job_bytes || v.job_bytes>PU_MAX_JOB || !v.target.call_timeout_ms || v.target.call_timeout_ms>30000 ||
       !v.target.total_timeout_ms || v.target.total_timeout_ms>300000 || !v.target.bus ||
       !v.target.address || v.target.address>127 || !v.target.port_count || v.target.port_count>PU_MAX_PORTS ||
       !serial || serial>PU_MAX_SERIAL || !zero(p+28+v.target.port_count,PU_MAX_PORTS-v.target.port_count) ||
       !zero(p+36+serial,PU_MAX_SERIAL-serial) || zero(p+168,32)) return -1;
    for(unsigned i=0;i<v.target.port_count;++i) { if(!p[28+i]) return -1;v.target.ports[i]=p[28+i]; }
    for(unsigned i=0;i<serial;++i) { if(p[36+i]<32 || p[36+i]>126) return -1;v.target.serial[i]=(char)p[36+i]; }
    memcpy(v.approval,p+168,32);memcpy(v.manifest_sha256,p+200,32);memcpy(v.job_sha256,p+232,32);
    v.registry_dev=get64(p+264);v.registry_ino=get64(p+272);
    if(!v.registry_ino) return -1;
    *out=v;return 0;
}
void puj_init(struct pu_journal *j) { memset(j,0,sizeof(*j));j->fd=j->directory=-1; }
static int fail(struct pu_journal *j) { j->failed=1;return -1; }
static int write_all(struct pu_journal *j,const unsigned char *p,size_t size) {
    size_t offset=0;
    for(unsigned calls=0;offset<size && calls<64;++calls) {
        ssize_t n=log_write(j->fd,p+offset,size-offset);
        if(n<=0 || (uintmax_t)n>(uintmax_t)(size-offset)) return fail(j);
        offset+=(size_t)n;
    }
    return offset==size ? 0 : fail(j);
}
static int checkpoint(struct pu_journal *j) {
    return log_sync(j->fd) || log_sync(j->directory) ? fail(j) : 0;
}
/* Check retained fd AND its registry name. These checks detect observed
 * changes, not hostile same-UID races or unreliable filesystem semantics. */
static int metadata(struct pu_journal *j,size_t size,int unchanged) {
    struct stat a,b,directory;
    if(fstat(j->directory,&directory) || !S_ISDIR(directory.st_mode) || (directory.st_mode&07777)!=0700 ||
       directory.st_uid!=geteuid() || !directory.st_nlink || (uint64_t)directory.st_dev!=j->registry_dev ||
       (uint64_t)directory.st_ino!=j->registry_ino) return fail(j);
    if(fstat(j->fd,&a) || fstatat(j->directory,j->filename,&b,AT_SYMLINK_NOFOLLOW) ||
       !S_ISREG(a.st_mode) || (a.st_mode&07777)!=0600 || a.st_uid!=geteuid() || a.st_nlink!=1 ||
       a.st_size<0 || (uintmax_t)a.st_size!=(uintmax_t)size || a.st_dev!=b.st_dev || a.st_ino!=b.st_ino ||
       a.st_mode!=b.st_mode || a.st_size!=b.st_size || a.st_nlink!=b.st_nlink || a.st_uid!=b.st_uid ||
       (uint64_t)a.st_dev!=j->file_dev || (uint64_t)a.st_ino!=j->file_ino) return fail(j);
#ifdef __APPLE__
    int64_t mt=a.st_mtimespec.tv_sec,ct=a.st_ctimespec.tv_sec;
    long mn=a.st_mtimespec.tv_nsec,cn=a.st_ctimespec.tv_nsec;
    if(mt!=b.st_mtimespec.tv_sec || ct!=b.st_ctimespec.tv_sec || mn!=b.st_mtimespec.tv_nsec || cn!=b.st_ctimespec.tv_nsec) return fail(j);
#else
    int64_t mt=a.st_mtim.tv_sec,ct=a.st_ctim.tv_sec;
    long mn=a.st_mtim.tv_nsec,cn=a.st_ctim.tv_nsec;
    if(mt!=b.st_mtim.tv_sec || ct!=b.st_ctim.tv_sec || mn!=b.st_mtim.tv_nsec || cn!=b.st_ctim.tv_nsec) return fail(j);
#endif
    if(unchanged && (mt!=j->modified_sec || ct!=j->changed_sec || mn!=j->modified_nsec || cn!=j->changed_nsec)) return fail(j);
    j->modified_sec=mt;j->changed_sec=ct;j->modified_nsec=mn;j->changed_nsec=cn;
    return 0;
}
static int create_file(struct pu_journal *j,int directory,const unsigned char plan[PU_PLAN_SIZE]) {
    struct pu_plan p;struct stat st;
    if(puj_parse_plan(plan,PU_PLAN_SIZE,&p) || fstat(directory,&st) || !S_ISDIR(st.st_mode) ||
       (st.st_mode&07777)!=0700 || st.st_uid!=geteuid() ||
       (uint64_t)st.st_dev!=p.registry_dev || (uint64_t)st.st_ino!=p.registry_ino) return fail(j);
#ifdef PU_OFFLINE_TEST
    if(!p.offline) return fail(j);
#else
    if(p.offline) return fail(j);
#endif
    j->registry_dev=p.registry_dev;j->registry_ino=p.registry_ino;
    j->directory=fcntl(directory,F_DUPFD_CLOEXEC,3);
    if(j->directory<0) return fail(j);
    static const char hex[]="0123456789abcdef";
    for(unsigned i=0;i<32;++i) { j->filename[2*i]=hex[p.approval[i]>>4];j->filename[2*i+1]=hex[p.approval[i]&15]; }
    memcpy(j->filename+64,".pjt",5);
    j->fd=openat(j->directory,j->filename,O_WRONLY|O_APPEND|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    if(j->fd<0) return fail(j);
    j->created=1; /* Even empty/incomplete entries consume this ID. */
    if(fstat(j->fd,&st) || !S_ISREG(st.st_mode) || (st.st_mode&07777)!=0600 || st.st_uid!=geteuid() ||
       st.st_nlink!=1 || st.st_size!=0) return fail(j);
    j->file_dev=(uint64_t)st.st_dev;j->file_ino=(uint64_t)st.st_ino;
    unsigned char header[PUJ_HEADER_SIZE];
    memcpy(header,"M1136J1\0",8);memcpy(header+8,plan,PU_PLAN_SIZE);
    if(pu_job_sha256(header,8+PU_PLAN_SIZE,header+8+PU_PLAN_SIZE) || write_all(j,header,sizeof(header)) ||
       checkpoint(j) || metadata(j,sizeof(header),0) || j->failed) return fail(j);
    memcpy(j->chain,header+8+PU_PLAN_SIZE,32);j->bytes=sizeof(header);
    return 0;
}
int puj_create(struct pu_journal *j,int directory,const unsigned char plan[PU_PLAN_SIZE]) {
    if(!j || !plan) return -1;
    if(j->started || j->failed || j->busy || j->closed) return fail(j);
    j->started=1;j->busy=1;
    int result=create_file(j,directory,plan);
    j->busy=0;return result;
}
static int append(struct pu_journal *j,const unsigned char *data,size_t n) {
    if(j->failed || !j->created || j->fd<0 || j->directory<0 || j->finished ||
       !n || n>PUJ_MAX_PAYLOAD || j->sequence>=PUJ_MAX_EVENTS ||
       j->bytes>PUJ_MAX_BYTES || 40+n>PUJ_MAX_BYTES-j->bytes) return fail(j);
    if(j->bytes<PUJ_HEADER_SIZE || metadata(j,j->bytes,1)) return fail(j);
    unsigned char hash_input[40+PUJ_MAX_PAYLOAD],frame[40+PUJ_MAX_PAYLOAD];
    put32(frame,j->sequence);put32(frame+4,(uint32_t)n);
    memcpy(hash_input,j->chain,32);memcpy(hash_input+32,frame,8);memcpy(hash_input+40,data,n);
    if(pu_job_sha256(hash_input,40+n,frame+8)) return fail(j);
    memcpy(frame+40,data,n);
    if(write_all(j,frame,40+n) || checkpoint(j) || metadata(j,j->bytes+40+n,0) || j->failed) return fail(j);
    memcpy(j->chain,frame+8,32);++j->sequence;j->bytes+=40+n;
    return 0;
}
static int snapshot(struct pu_journal *j,const struct pu_event *e,const struct pu_report *r) {
    unsigned char payload[PUJ_MAX_PAYLOAD];
    int candidate=(!e || e->operation==PU_OP_END) ? r->result : -1;
    int n=snprintf((char *)payload,sizeof(payload),
        "{\"kind\":\"%s\",\"operation\":%d,\"edge\":%d,\"offset\":%zu,\"length\":%zu,"
        "\"has_native_result\":%d,\"native_result\":%lld,\"has_raw_count\":%d,\"raw_count\":%d,"
        "\"candidate_result\":%d,\"native_rc\":%d,\"claim_rc\":%d,\"release_rc\":%d,"
        "\"requested_bytes\":%zu,\"confirmed_bytes\":%zu,\"bulk_calls\":%u,\"last_requested\":%u,"
        "\"last_raw_count\":%d,\"last_count_known\":%d,\"uncertain_delivery\":%d,"
        "\"context_opened\":%d,\"device_opened\":%d,\"identity_checked\":%d,\"claimed\":%d,"
        "\"claim_attempted\":%d,\"release_attempted\":%d,\"release_returned\":%d,"
        "\"close_returned\":%d,\"exit_returned\":%d,\"bulk_attempted\":%d,\"all_bytes_confirmed\":%d,"
        "\"digest_checked\":%d,\"digest_match\":%d,\"audit_failed\":%d,\"audit_callbacks\":%u,"
        "\"audit_delivered\":%u,\"audit_failed_sequence\":%u,\"device_print_verified\":false}\n",
        e?"event":"function-returned",e?(int)e->operation:-1,e?(int)e->edge:-1,e?e->offset:0,e?e->length:0,
        e?e->has_native_result:0,(long long)(e?e->native_result:0),e?e->has_raw_count:0,e?e->raw_count:0,
        candidate,r->native_rc,r->claim_rc,r->release_rc,r->requested_bytes,r->confirmed_bytes,r->bulk_calls,r->last_requested,
        r->last_raw_count,r->last_count_known,r->uncertain_delivery,r->context_opened,r->device_opened,r->identity_checked,r->claimed,
        r->claim_attempted,r->release_attempted,r->release_returned,r->close_returned,r->exit_returned,r->bulk_attempted,r->all_bytes_confirmed,
        r->digest_checked,r->digest_match,r->audit_failed,r->audit_callbacks,r->audit_delivered,r->audit_failed_sequence);
    if(n<=0 || (size_t)n>=sizeof(payload)) return fail(j);
    return append(j,payload,(size_t)n);
}
int puj_record(void *user,const struct pu_event *e,const struct pu_report *r) {
    struct pu_journal *j=user;
    if(!j || !e || !r) return -1;
    if(j->busy || j->finish_attempted || e->sequence!=j->sequence) return fail(j);
    j->busy=1;int result=snapshot(j,e,r);j->busy=0;return result;
}
int puj_finish(struct pu_journal *j,const struct pu_report *r) {
    if(!j || !r) return -1;
    if(j->busy || j->finish_attempted) return fail(j);
    j->finish_attempted=1;j->busy=1;
    int result=snapshot(j,NULL,r);
    j->busy=0;if(!result) j->finished=1;return result;
}
int puj_close(struct pu_journal *j) {
    if(!j) return -1;
    if(j->busy) return fail(j); /* Caller must not close beneath a callback. */
    j->closed=1;
    int fds[]={j->fd,j->directory};j->fd=j->directory=-1;
    for(unsigned i=0;i<2;++i) if(fds[i]>=0 && log_close(fds[i])) { j->close_uncertain=1;j->failed=1; }
    return j->failed ? -1 : 0;
}
