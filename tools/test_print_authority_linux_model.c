/* SPDX-License-Identifier: GPL-2.0-or-later
 * Full Linux authority function over an explicit IN-MEMORY syscall model.
 * No filesystem/process/device syscall of that function reaches the OS. No
 * grant, root file, production image or USB symbols are created. The original
 * sizeof(void*) guard is unchanged: full positive cases require a 32-bit host.
 * On a 64-bit host only that public entry's profile refusal is exercised.
 */
#define _GNU_SOURCE 1
#define _DARWIN_C_SOURCE 1
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>

enum { NONE, ROOT, VAR, LIB, ANCHOR, REGISTRY, STAMP, APPROVAL, INTENT, IMAGE, BOOT, PROC };
static int roles[32],call_count,fail_at,scenario,syncs;
static unsigned checks;
static unsigned char grant_bytes[256],packet[192],intent[192],stamp[24],plan[32],session[32];
static char proc[4096];static size_t proc_size;
static const unsigned char image[]="authority-model-image";
static const unsigned char boot_id[]="11111111-2222-3333-4444-555555555555\n";
static void need(int yes) { ++checks;if(!yes) { fprintf(stderr,"model check failed: %u / scenario %d / call %d\n",checks,scenario,call_count);exit(1); } }
static int fault(void) { ++call_count;if(call_count==fail_at) { errno=EIO;return 1; }return 0; }
static int valid(int fd) { need(fd>=3 && fd<32 && roles[fd]);return roles[fd]; }
static int acquire(int role) { for(int fd=4;fd<32;++fd) if(!roles[fd]) { roles[fd]=role;return fd; }need(0);return -1; }
static const unsigned char *body(int role,size_t *size) {
    if(role==STAMP) { *size=sizeof(stamp);return stamp; }
    if(role==APPROVAL) { *size=sizeof(grant_bytes);return grant_bytes; }
    if(role==INTENT) { *size=sizeof(intent);return intent; }
    if(role==IMAGE) { *size=sizeof(image)-1;return image; }
    if(role==BOOT) { *size=sizeof(boot_id)-1;return boot_id; }
    if(role==PROC) { *size=proc_size;return (const unsigned char *)proc; }
    need(0);*size=0;return NULL;
}
static void metadata(int role,struct stat *s) {
    memset(s,0,sizeof(*s));s->st_dev=45826;s->st_ino=100+(unsigned)role;s->st_nlink=1;
    if(role<=REGISTRY) {
        s->st_mode=S_IFDIR|(role==REGISTRY?0700:0755);s->st_nlink=2;
        if(role==REGISTRY) { s->st_uid=s->st_gid=1000;s->st_ino=131774; }
    } else {
        size_t size=0;(void)body(role,&size);s->st_size=(off_t)size;
        s->st_mode=S_IFREG|((role==IMAGE)?0500:(role==INTENT)?0600:0444);
        if(role==IMAGE || role==INTENT)s->st_uid=s->st_gid=1000;
    }
    if(scenario==1 && role==REGISTRY)s->st_mode=S_IFDIR|0755;
    if(scenario==2 && role==REGISTRY)s->st_uid=0;
    if(scenario==3 && role==ANCHOR)s->st_mode=S_IFDIR|0777;
    if(scenario==4 && role==APPROVAL)s->st_uid=1000;
    if(scenario==5 && role==APPROVAL)s->st_nlink=2;
    if(scenario==7 && role==IMAGE)s->st_mode=S_IFREG|0700;
}
static int m_uname(struct utsname *u) {
    if(fault())return -1;
    memset(u,0,sizeof(*u));strcpy(u->sysname,"Linux");strcpy(u->nodename,"printpi");strcpy(u->machine,"armv6l");return 0;
}
static uid_t m_getuid(void) { return fault()?(uid_t)-1:1000; }
static uid_t m_geteuid(void) { return fault()?(uid_t)-1:1000; }
static pid_t m_getppid(void) { return fault()?-1:3385; }
static int m_fstat(int fd,struct stat *s) { int role=valid(fd);if(fault())return -1;metadata(role,s);return 0; }
static int relative(int parent,const char *name) {
    if(parent==AT_FDCWD && !strcmp(name,"/"))return ROOT;
    int role=valid(parent);
    if(role==ROOT && !strcmp(name,"var"))return VAR;
    if(role==VAR && !strcmp(name,"lib"))return LIB;
    if(role==LIB && !strcmp(name,"m1136-first-page"))return ANCHOR;
    if(role==ANCHOR && !strcmp(name,"registry"))return REGISTRY;
    if(role==ANCHOR && !strcmp(name,"registry.id"))return STAMP;
    if(role==ANCHOR && !strcmp(name,"approval"))return APPROVAL;
    if(role==REGISTRY && !strcmp(name,"admission.intent"))return INTENT;
    need(0);return NONE;
}
static int m_fstatat(int fd,const char *name,struct stat *s,int flags) {
    int role=relative(fd,name);need(flags==AT_SYMLINK_NOFOLLOW);if(fault())return -1;metadata(role,s);return 0;
}
static int m_stat(const char *name,struct stat *s) { need(!strcmp(name,"/proc/self/exe"));if(fault())return -1;metadata(IMAGE,s);return 0; }
static int m_openat(int fd,const char *name,int flags,...) {
    int role=relative(fd,name);need((flags&O_ACCMODE)==O_RDONLY && (flags&O_NOFOLLOW) && (flags&O_CLOEXEC));
    if(fault())return -1;
    return acquire(role);
}
static int m_open(const char *name,int flags,...) {
    int role=NONE;need((flags&O_ACCMODE)==O_RDONLY && (flags&O_CLOEXEC));
    if(!strcmp(name,"/proc/self/exe"))role=IMAGE;
    else if(!strcmp(name,"/proc/sys/kernel/random/boot_id"))role=BOOT;
    else if(!strcmp(name,"/proc/3385/stat"))role=PROC;
    else need(0);
    if(fault())return -1;
    return acquire(role);
}
static ssize_t m_pread(int fd,void *out,size_t n,off_t offset) {
    int role=valid(fd);size_t size=0;const unsigned char *data=body(role,&size);
    need(offset>=0);if(fault())return -1;
    if((uint64_t)offset>=size)return 0;
    size_t count=size-(size_t)offset;if(count>n)count=n;memcpy(out,data+(size_t)offset,count);
    if(scenario==8 && role==IMAGE && count)((unsigned char *)out)[0]^=1;
    return (ssize_t)count;
}
static ssize_t m_read(int fd,void *out,size_t n) { return m_pread(fd,out,n,0); }
static int m_close(int fd) { (void)valid(fd);need(fd!=3);roles[fd]=NONE;return fault()?-1:0; }
static int m_fsync(int fd) { int role=valid(fd);need(role==INTENT || role==REGISTRY);++syncs;return fault()?-1:0; }
static int m_clock(clockid_t clock,struct timespec *t) {
    need(clock==7);if(fault())return -1;t->tv_sec=0;t->tv_nsec=scenario==11?50000:20000;return 0;
}

/* Headers above are real host headers. Only CALLS in the included original
 * source are mapped; function-like stat avoids replacing the struct tag. */
#ifndef __linux__
#define __linux__ 1
#endif
#ifdef __APPLE__
#define st_mtim st_mtimespec
#define st_ctim st_ctimespec
#endif
#ifndef CLOCK_BOOTTIME
#define CLOCK_BOOTTIME 7
#endif
#define uname(p) m_uname(p)
#define getuid() m_getuid()
#define geteuid() m_geteuid()
#define getppid() m_getppid()
#define fstat(fd,s) m_fstat(fd,s)
#define fstatat(fd,n,s,f) m_fstatat(fd,n,s,f)
#define stat(n,s) m_stat(n,s)
#define openat(...) m_openat(__VA_ARGS__)
#define open(...) m_open(__VA_ARGS__)
#define pread(fd,p,n,o) m_pread(fd,p,n,o)
#define read(fd,p,n) m_read(fd,p,n)
#define close(fd) m_close(fd)
#define fsync(fd) m_fsync(fd)
#define clock_gettime(c,t) m_clock(c,t)
#include "print_first_page_authority.c"

static void put(unsigned char *p,uint64_t v,size_t n) { while(n) { p[--n]=(unsigned char)v;v>>=8; } }
static void reset(int fault_index,int which,const unsigned char *g,const unsigned char *p,const char *ps) {
    memset(roles,0,sizeof(roles));roles[3]=REGISTRY;call_count=0;fail_at=fault_index;scenario=which;syncs=0;
    memcpy(grant_bytes,g,256);memcpy(packet,p,192);memcpy(intent,p,192);memcpy(proc,ps,proc_size);proc[proc_size]=0;
    memcpy(stamp,"M1136R1\0",8);put(stamp+8,45826,8);put(stamp+16,131774,8);
    if(which==6)stamp[0]^=1;
    if(which==9) { char *end=strrchr(proc,')');need(end && end[2]=='D');end[2]='T'; }
    if(which==10) {
        char *s=strrchr(proc,')')+4;
        for(unsigned field=1;field<17;++field) { s=strchr(s,' ');need(s!=NULL);++s; }
        need(*s=='1');*s='2';
    }
    if(which==12)intent[0]^=1;
}
static int authorize(void) {
    int rc=pfa_authorize(3,plan,session,3385,packet);
    for(unsigned fd=4;fd<32;++fd)need(roles[fd]==NONE);
    return rc;
}
int main(void) {
    unsigned char original_grant[256],original_packet[192];char original_proc[4096];
    need(fread(original_grant,1,256,stdin)==256 && fread(original_packet,1,192,stdin)==192);
    proc_size=fread(original_proc,1,sizeof(original_proc),stdin);need(!ferror(stdin) && proc_size>0 && proc_size<4096);
    memcpy(plan,original_grant+16,32);memcpy(session,original_grant+80,32);
    reset(0,0,original_grant,original_packet,original_proc);
    if(sizeof(void *)!=4) {
        need(authorize()!=0 && syncs==0);
        printf("{\"profile\":\"unsupported-word-size-refused\",\"positive_cases\":0,\"checks\":%u,\"authority_os_file_calls\":0,\"device_opened\":false}\n",checks);
        return 0;
    }
    need(authorize()==0 && syncs==2);int calls=call_count;unsigned positive=1;
    for(unsigned i=0;i<2;++i) {
        reset(0,0,original_grant,original_packet,original_proc);
        char *end=strrchr(proc,')');need(end!=NULL);end[2]=i?'S':'R';
        need(authorize()==0 && syncs==2);++positive;
    }
    for(int i=1;i<=calls;++i) {
        reset(i,0,original_grant,original_packet,original_proc);need(authorize()!=0);
    }
    for(int i=1;i<=12;++i) {
        reset(0,i,original_grant,original_packet,original_proc);need(authorize()!=0);
    }
    const unsigned offsets[]={0,16,48,80,112,144,176,180,184,208,216,224};
    for(size_t i=0;i<sizeof(offsets)/sizeof(offsets[0]);++i) {
        reset(0,0,original_grant,original_packet,original_proc);grant_bytes[offsets[i]]^=1;
        need(!pu_job_sha256(grant_bytes,256,packet+112));memcpy(intent,packet,192);need(authorize()!=0);
    }
    printf("{\"profile\":\"linux32-full-authority-syscall-model\",\"positive_cases\":%u,\"fault_positions\":%d,\"checks\":%u,\"authority_os_file_calls\":0,\"device_opened\":false}\n",positive,calls,checks);
    return 0;
}
