/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE 1
#endif
#include "print_first_page_authority.h"
#ifdef __linux__
#include "print_sha256.h"
#endif
#include <fcntl.h>
#include <limits.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>

static uint64_t number(const unsigned char *p, size_t n) {
    uint64_t v=0; while(n--) v=(v<<8)|*p++; return v;
}
static int nonzero(const unsigned char *p, size_t n) {
    unsigned v=0; while(n--) v|=*p++; return v!=0;
}
int pfa_match_grant(const unsigned char *p, size_t n, const struct pfa_expected *e) {
    static const unsigned char magic[16]="M1136APPROVAL1";
    if(!p || n!=PFA_SIZE || !e || memcmp(p,magic,16) || nonzero(p+224,32) ||
       !e->parent_pid || !e->uid || !e->parent_start || !e->now_ns || !e->registry_ino) return -1;
    const unsigned char *pins[]={e->plan,e->build,e->session,e->scope,e->boot};
    for(unsigned i=0;i<5;++i) if(!nonzero(pins[i],32) || memcmp(p+16+32*i,pins[i],32)) return -1;
    uint64_t begin=number(p+192,8), end=number(p+200,8);
    if(number(p+176,4)!=e->parent_pid || number(p+180,4)!=e->uid ||
       number(p+184,8)!=e->parent_start || number(p+208,8)!=e->registry_dev ||
       number(p+216,8)!=e->registry_ino || !begin || end<=begin ||
       end-begin>UINT64_C(120000000000) || e->now_ns<begin || e->now_ns>=end) return -1;
    return 0;
}

int pfa_parse_parent_stat(const char *data, size_t length, unsigned pid, uint64_t *out) {
    char prefix[32];
    if(!data || !out || !pid || pid>INT_MAX || !length || length>4095 || data[length-1]!='\n') return -1;
    for(size_t i=0;i+1<length;++i) if(!data[i] || data[i]=='\n') return -1;
    int n=snprintf(prefix,sizeof(prefix),"%u (",pid);
    if(n<=0 || (size_t)n>=sizeof(prefix) || length<(size_t)n+4 || memcmp(data,prefix,(size_t)n)) return -1;
    const char *end=NULL, *limit=data+length-1;
    for(const char *p=data+n;p<limit;++p) if(*p==')') end=p;
    if(!end || limit-end<4 || end[1]!=' ' ||
       (end[2]!='R' && end[2]!='S' && end[2]!='D') || end[3]!=' ') return -1;
    /* Preserve exactly one owner thread, the full field count, positive start
     * ticks and numeric framing. A disk wait changes no identity/authority. */
    const char *p=end+4;unsigned count=1;uint64_t start=0;
    while(p<limit) {
        const char *q=p;while(q<limit && *q!=' ') ++q;
        if(q==p || q-p>21) return -1;
        const char *digits=p;if(*digits=='-') ++digits;
        if(digits==q) return -1;
        for(const char *v=digits;v<q;++v) if(*v<'0' || *v>'9') return -1;
        if(count==17 && !(q-p==1 && *p=='1')) return -1;
        if(count==19) {
            if(p!=digits || q-p>20) return -1;
            for(const char *v=p;v<q;++v) {
                if(start>(UINT64_MAX-(unsigned)(*v-'0'))/10) return -1;
                start=start*10+(unsigned)(*v-'0');
            }
        }
        ++count;
        if(q==limit) p=q;
        else { p=q+1;if(p==limit) return -1; }
    }
    if(count!=50 || !start) return -1;
    *out=start;return 0;
}

#ifdef __linux__
static int same(const struct stat *a, const struct stat *b) {
    return a->st_dev==b->st_dev && a->st_ino==b->st_ino && a->st_mode==b->st_mode &&
        a->st_uid==b->st_uid && a->st_gid==b->st_gid && a->st_size==b->st_size && a->st_nlink==b->st_nlink &&
        a->st_mtim.tv_sec==b->st_mtim.tv_sec && a->st_mtim.tv_nsec==b->st_mtim.tv_nsec &&
        a->st_ctim.tv_sec==b->st_ctim.tv_sec && a->st_ctim.tv_nsec==b->st_ctim.tv_nsec;
}
/* Fixed regular files only. File and named identity must still agree after
 * read/checkpoint; each known descriptor receives one close attempt. */
static int fixed(int directory, const char *leaf, unsigned uid, unsigned mode,
                  unsigned char *out, size_t n, int checkpoint) {
    struct stat a,b,c;
    if(fstatat(directory,leaf,&a,AT_SYMLINK_NOFOLLOW) || !S_ISREG(a.st_mode) ||
       a.st_uid!=uid || (uid==0 && a.st_gid!=0) || (a.st_mode&07777)!=mode ||
       a.st_nlink!=1 || a.st_size!=(off_t)n) return -1;
    int fd=openat(directory,leaf,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if(fd<0) return -1;
    unsigned char extra;
    int ok=!fstat(fd,&b) && same(&a,&b) && pread(fd,out,n,0)==(ssize_t)n && pread(fd,&extra,1,(off_t)n)==0;
    if(ok && checkpoint) ok=!fsync(fd) && !fsync(directory);
    ok=ok && !fstat(fd,&c) && same(&a,&c) && !fstatat(directory,leaf,&c,AT_SYMLINK_NOFOLLOW) && same(&a,&c);
    int rc=close(fd);
    return ok && !rc?0:-1;
}
static int anchor(void) {
    static const char *const names[]={"/","var","lib","m1136-first-page"};
    int fd=-1;
    for(unsigned i=0;i<4;++i) {
        int next=openat(i?fd:AT_FDCWD,names[i],O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
        int closed=fd<0?0:close(fd); fd=next;
        if(fd<0) return -1;
        struct stat s;
        if(closed || fstat(fd,&s) || !S_ISDIR(s.st_mode) || s.st_uid!=0 || !s.st_nlink ||
           (s.st_mode&0022) || (i==3 && ((s.st_mode&07777)!=0755 || s.st_gid!=0))) {
            close(fd); return -1;
        }
    }
    return fd;
}
static int boottime(uint64_t *out) {
    struct timespec t;
    if(clock_gettime(CLOCK_BOOTTIME,&t) || t.tv_sec<0 || t.tv_nsec<0 || t.tv_nsec>=1000000000 ||
       (uint64_t)t.tv_sec>(UINT64_MAX-(uint64_t)t.tv_nsec)/1000000000u) return -1;
    *out=(uint64_t)t.tv_sec*1000000000u+(uint64_t)t.tv_nsec; return 0;
}
static int boot(unsigned char digest[32]) {
    unsigned char raw[38];
    int fd=open("/proc/sys/kernel/random/boot_id",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if(fd<0) return -1;
    ssize_t n=read(fd,raw,sizeof(raw)); int rc=close(fd);
    if(n!=37 || rc || raw[36]!='\n') return -1;
    for(unsigned i=0;i<36;++i) {
        int dash=i==8 || i==13 || i==18 || i==23;
        if(dash?raw[i]!='-':!((raw[i]>='0' && raw[i]<='9') || (raw[i]>='a' && raw[i]<='f'))) return -1;
    }
    return pu_job_sha256(raw,36,digest);
}
static int parent_start(unsigned pid, uint64_t *out) {
    char path[64], data[4096];
    int n=snprintf(path,sizeof(path),"/proc/%u/stat",pid);
    if(n<=0 || (size_t)n>=sizeof(path)) return -1;
    int fd=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if(fd<0) return -1;
    ssize_t got=read(fd,data,sizeof(data)); int rc=close(fd);
    uint64_t start=0;
    if(rc || got<=0 || pfa_parse_parent_stat(data,(size_t)got,pid,&start) || getppid()!=(pid_t)pid) return -1;
    *out=start;return 0;
}
static int self_build(unsigned char digest[32]) {
    int fd=open("/proc/self/exe",O_RDONLY|O_CLOEXEC);
    if(fd<0) return -1;
    struct stat s,after; unsigned char *data=NULL; int ok=0;
    if(fstat(fd,&s) || !S_ISREG(s.st_mode) || s.st_uid!=1000 || (s.st_mode&07777)!=0500 ||
       s.st_nlink!=1 || s.st_size<=0 || s.st_size>4*1024*1024) goto done;
    data=malloc((size_t)s.st_size); if(!data) goto done;
    for(off_t offset=0;offset<s.st_size;) {
        size_t n=(size_t)(s.st_size-offset); if(n>65536) n=65536;
        if(pread(fd,data+offset,n,offset)!=(ssize_t)n) goto done;
        offset+=(off_t)n;
    }
    ok=!pu_job_sha256(data,(size_t)s.st_size,digest) && !fstat(fd,&after) && same(&s,&after) &&
        !stat("/proc/self/exe",&after) && same(&s,&after);
done:
    free(data); int rc=close(fd); return ok && !rc?0:-1;
}
#endif

int pfa_authorize(int root, const unsigned char plan[32], const unsigned char session[32],
                   unsigned parent, const unsigned char packet[PFA_PACKET_SIZE]) {
#ifdef __linux__
    struct utsname u; struct stat held,named;
    struct pfa_expected expected; unsigned char raw[PFA_SIZE], digest[32], stamp[24], intent[PFA_PACKET_SIZE];
    memset(&expected,0,sizeof(expected));
    if(!plan || !session || !packet || root<3 || uname(&u) || strcmp(u.sysname,"Linux") ||
       strcmp(u.nodename,"printpi") || strcmp(u.machine,"armv6l") || sizeof(void *)!=4 ||
       getuid()!=1000 || geteuid()!=1000 || getppid()!=(pid_t)parent || !parent || parent>INT_MAX ||
       fstat(root,&held) || !S_ISDIR(held.st_mode) || held.st_uid!=1000 || held.st_gid!=1000 ||
       (held.st_mode&07777)!=0700 || !held.st_nlink) return -1;
    int a=anchor(); if(a<0) return -1;
    int ok=!fstatat(a,"registry",&named,AT_SYMLINK_NOFOLLOW) && named.st_dev==held.st_dev &&
        named.st_ino==held.st_ino && named.st_mode==held.st_mode && named.st_uid==held.st_uid && named.st_gid==held.st_gid &&
        !fixed(a,"registry.id",0,0444,stamp,sizeof(stamp),0) && !memcmp(stamp,"M1136R1\0",8) &&
        number(stamp+8,8)==(uint64_t)held.st_dev && number(stamp+16,8)==(uint64_t)held.st_ino &&
        !fixed(a,"approval",0,0444,raw,sizeof(raw),0) && !pu_job_sha256(raw,sizeof(raw),digest) &&
        !memcmp(digest,packet+112,32);
    int closed=close(a); if(!ok || closed) return -1;
    memcpy(expected.plan,plan,32); memcpy(expected.session,session,32); memcpy(expected.scope,packet+144,32);
    expected.parent_pid=parent; expected.uid=1000;
    expected.registry_dev=(uint64_t)held.st_dev; expected.registry_ino=(uint64_t)held.st_ino;
    if(self_build(expected.build) || boot(expected.boot) || parent_start(parent,&expected.parent_start) ||
       boottime(&expected.now_ns) || pfa_match_grant(raw,sizeof(raw),&expected)) return -1;
    /* Independently observe checkpoint returns here as well. The existence of
     * the parent's intent file is never treated as proof of its fsync return. */
    if(fixed(root,"admission.intent",1000,0600,intent,sizeof(intent),1) || memcmp(intent,packet,sizeof(intent)) ||
       getppid()!=(pid_t)parent || boottime(&expected.now_ns) || pfa_match_grant(raw,sizeof(raw),&expected)) return -1;
    return 0;
#else
    (void)root; (void)plan; (void)session; (void)parent; (void)packet;
    return -1;
#endif
}
