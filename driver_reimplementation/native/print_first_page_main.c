/* SPDX-License-Identifier: GPL-2.0-or-later
 * Dedicated fixed-page child. No flags bypass root-issued authority. The old
 * production CLI guards are untouched. Parent must own its attempt and IPC. */
#ifdef __APPLE__
#define _DARWIN_C_SOURCE 1
#endif
#include "print_first_page_admission.h"
#include <fcntl.h>
#include <limits.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static volatile sig_atomic_t stopped;
static void stop_handler(int signum) { (void)signum; stopped=1; }
static int descriptor(const char *text) {
    if(!text || !*text || strlen(text)>10 || (*text=='0' && text[1])) return -1;
    unsigned n=0;
    for(const char *p=text;*p;++p) {
        if(*p<'0' || *p>'9' || n>((unsigned)INT_MAX-(unsigned)(*p-'0'))/10) return -1;
        n=n*10+(unsigned)(*p-'0');
    }
    return n>=3?(int)n:-1;
}
static int private_dir(int fd,struct stat *out) {
    return fstat(fd,out) || !S_ISDIR(out->st_mode) || (out->st_mode&07777)!=0700 ||
        out->st_uid!=geteuid() || !out->st_nlink;
}
static int load(int root,const char *leaf,unsigned char *data,size_t n) {
    struct stat named,held,after;
    if(fstatat(root,leaf,&named,AT_SYMLINK_NOFOLLOW) || !S_ISREG(named.st_mode) || named.st_uid!=geteuid() ||
       named.st_nlink!=1 || (named.st_mode&07777)!=0400 || named.st_size!=(off_t)n) return -1;
    int fd=openat(root,leaf,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if(fd<0) return -1;
    unsigned char extra;
    int ok=!fstat(fd,&held) && held.st_dev==named.st_dev && held.st_ino==named.st_ino &&
        held.st_size==named.st_size && held.st_mode==named.st_mode && held.st_uid==named.st_uid &&
        held.st_nlink==1 && pread(fd,data,n,0)==(ssize_t)n && pread(fd,&extra,1,(off_t)n)==0 &&
        !fstat(fd,&after) && after.st_dev==held.st_dev && after.st_ino==held.st_ino &&
        after.st_size==held.st_size && after.st_mode==held.st_mode && after.st_uid==held.st_uid && after.st_nlink==1 &&
        !fstatat(root,leaf,&after,AT_SYMLINK_NOFOLLOW) && after.st_dev==held.st_dev && after.st_ino==held.st_ino;
    int rc=close(fd); return ok && !rc?0:-1;
}
int main(int argc,char **argv) {
    unsigned char capsule[PU_PLAN_SIZE],manifest[PFP_MANIFEST_BYTES],job[PFP_JOB_BYTES],session[32];
    struct stat a,b; struct pfp_transaction_result out;
    if(argc!=7 || strcmp(argv[1],"--first-page-supervised")) goto denied;
    int root=descriptor(argv[2]),bundle=descriptor(argv[3]),ready=descriptor(argv[4]),decision=descriptor(argv[5]);
    int fds[]={root,bundle,ready,decision};
    for(unsigned i=0;i<4;++i) {
        if(fds[i]<3) goto denied;
        for(unsigned j=0;j<i;++j) if(fds[i]==fds[j]) goto denied;
    }
    if(strlen(argv[6])!=64) goto denied;
    unsigned nonzero=0;
    for(unsigned i=0;i<32;++i) {
        unsigned value=0;
        for(unsigned j=0;j<2;++j) {
            unsigned char c=(unsigned char)argv[6][2*i+j];
            if(!((c>='0' && c<='9') || (c>='a' && c<='f'))) goto denied;
            value=value*16+(c<='9'?c-'0':c-'a'+10);
        }
        session[i]=(unsigned char)value; nonzero|=value;
    }
    if(!nonzero || private_dir(root,&a) || private_dir(bundle,&b) ||
       (a.st_dev==b.st_dev && a.st_ino==b.st_ino)) goto denied;
    struct sigaction action; memset(&action,0,sizeof(action)); sigemptyset(&action.sa_mask);
    action.sa_handler=stop_handler;
    if(sigaction(SIGINT,&action,NULL) || sigaction(SIGTERM,&action,NULL)) goto denied;
    action.sa_handler=SIG_IGN; if(sigaction(SIGPIPE,&action,NULL)) goto denied;
    if(load(bundle,"plan.bin",capsule,sizeof(capsule)) || load(bundle,"manifest.json",manifest,sizeof(manifest)) ||
       load(bundle,"offline-only.job",job,sizeof(job)) || pfp_bind_first_page_gate(ready,decision,session)) goto denied;
    int rc=pfp_first_page_transaction(root,capsule,sizeof(capsule),manifest,sizeof(manifest),job,sizeof(job),&stopped,&out);
    return pfp_write_transaction_result(stdout,&out)?126:rc;
denied:
    return fputs("{\"stage\":\"entry\",\"transport_called\":false,\"safe_to_retry\":false,\"device_print_verified\":false}\n",stdout)<0 || fflush(stdout)?126:125;
}
