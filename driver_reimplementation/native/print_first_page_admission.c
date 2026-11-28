/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_first_page_admission.h"
#include "print_sha256.h"
#include <fcntl.h>
#include <limits.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static struct { int bound, consumed, ready, decision; unsigned parent; unsigned char session[32]; } gate;
static int any(const unsigned char *p,size_t n) { unsigned v=0; while(n--) v|=*p++; return v!=0; }
static int pipe_end(int fd,int mode,struct stat *s) {
    int flags=fcntl(fd,F_GETFL);
    return fd>=3 && !fstat(fd,s) && S_ISFIFO(s->st_mode) && flags>=0 &&
        (flags&O_ACCMODE)==mode && !(flags&O_NONBLOCK);
}
int pfp_bind_first_page_gate(int ready,int decision,const unsigned char session[32]) {
    static int attempted; struct stat a,b;
    if(attempted) return -1;
    attempted=1;
    pid_t parent=getppid();
    if(!session || !any(session,32) || parent<=1 || (uintmax_t)parent>INT_MAX || ready==decision ||
       !pipe_end(ready,O_WRONLY,&a) || !pipe_end(decision,O_RDONLY,&b) ||
       (a.st_dev==b.st_dev && a.st_ino==b.st_ino)) return -1;
    gate.bound=1; gate.ready=ready; gate.decision=decision; gate.parent=(unsigned)parent;
    memcpy(gate.session,session,32); return 0;
}
static void put(unsigned char *p,uint64_t value,size_t n) { while(n) { p[--n]=(unsigned char)value; value>>=8; } }
static void make_packet(unsigned char p[PFA_PACKET_SIZE],unsigned op,unsigned pid,const struct stat *root,
                        const unsigned char pin[32],const unsigned char grant[32],const unsigned char scope[32]) {
    memset(p,0,PFA_PACKET_SIZE); memcpy(p,"M1136FIRSTGATE1",15); p[16]=(unsigned char)op;
    put(p+24,pid,4); put(p+28,gate.parent,4); put(p+32,(uint64_t)root->st_dev,8); put(p+40,(uint64_t)root->st_ino,8);
    memcpy(p+48,pin,32); memcpy(p+80,gate.session,32);
    if(grant) memcpy(p+112,grant,32);
    if(scope) memcpy(p+144,scope,32);
}
int pfp_require_first_page_admission(int root,const unsigned char cap[PU_PLAN_SIZE],volatile sig_atomic_t *stop) {
    struct stat s; unsigned char pin[32],packet[PFA_PACKET_SIZE],expected[PFA_PACKET_SIZE];
    int ok=0, closed=0; size_t offset=0; pid_t pid=getpid();
    if(!gate.bound || gate.consumed) return 0;
    gate.consumed=1;
    if(!cap || !stop || *stop || root<3 || root==gate.ready || root==gate.decision || pid<=0 ||
       (uintmax_t)pid>INT_MAX || getppid()!=(pid_t)gate.parent || fstat(root,&s) || !S_ISDIR(s.st_mode) ||
       s.st_uid!=geteuid() || (s.st_mode&07777)!=0700 || !s.st_nlink || pu_job_sha256(cap,PU_PLAN_SIZE,pin)) goto done;
    make_packet(packet,1,(unsigned)pid,&s,pin,NULL,NULL);
    for(unsigned calls=0;offset<PFA_PACKET_SIZE && calls<PFA_PACKET_SIZE;++calls) {
        if(*stop) goto done;
        ssize_t n=write(gate.ready,packet+offset,PFA_PACKET_SIZE-offset);
        if(n<=0 || (uintmax_t)n>PFA_PACKET_SIZE-offset) goto done;
        offset+=(size_t)n;
    }
    closed=close(gate.ready); gate.ready=-1;
    if(closed || offset!=PFA_PACKET_SIZE || *stop) goto done;
    offset=0;
    for(unsigned calls=0;offset<PFA_PACKET_SIZE && calls<PFA_PACKET_SIZE;++calls) {
        if(*stop) goto done;
        ssize_t n=read(gate.decision,packet+offset,PFA_PACKET_SIZE-offset);
        if(n<=0 || (uintmax_t)n>PFA_PACKET_SIZE-offset) goto done;
        offset+=(size_t)n;
    }
    unsigned char extra;
    if(offset!=PFA_PACKET_SIZE || *stop || read(gate.decision,&extra,1)!=0 || *stop) goto done;
    make_packet(expected,2,(unsigned)pid,&s,pin,packet+112,packet+144);
    if(memcmp(packet,expected,sizeof(packet)) || !any(packet+112,32) || !any(packet+144,32) ||
       getppid()!=(pid_t)gate.parent) goto done;
    closed=close(gate.decision); gate.decision=-1;
    if(closed || *stop || pfa_authorize(root,pin,gate.session,gate.parent,packet) || *stop) goto done;
    ok=1;
done:
    if(gate.ready>=0) { if(close(gate.ready)) ok=0; gate.ready=-1; }
    if(gate.decision>=0) { if(close(gate.decision)) ok=0; gate.decision=-1; }
    return ok && !closed && stop && !*stop?PFP_ADMITTED:0;
}
