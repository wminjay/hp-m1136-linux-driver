/* SPDX-License-Identifier: GPL-2.0-or-later
 * One fixed GET-settings request. Does not initialize defaults, lock resources,
 * start a scan or read image data. stdout retains every known returned byte.
 * Run only with stdout/stderr redirected to new private regular files.
 */
#define _POSIX_C_SOURCE 200809L
#include "scanner_usb_linux.h"
#include <errno.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
static volatile sig_atomic_t stopped;
static void stop(int sig) {(void)sig;stopped=1;}
static unsigned word(const unsigned char *p) {
    return ((unsigned)p[0]<<24)|((unsigned)p[1]<<16)|((unsigned)p[2]<<8)|p[3];
}
static int log_step(const char *stage,const struct su_report *r) {
    if (fprintf(stderr,"{\"stage\":\"%s\",\"result\":\"%s\",\"native_rc\":%d,\"raw_count\":%d,\"count_known\":%d,\"claimed\":%d,\"release_returned\":%d,\"release_rc\":%d,\"close_returned\":%d,\"exit_returned\":%d}\n",
        stage,su_result_name(r->result),r->native_rc,r->raw_count,r->count_known,r->claimed,
        r->release_returned,r->release_rc,r->close_returned,r->exit_returned)<0) return -1;
    return fflush(stderr) || fsync(STDERR_FILENO) ? -1 : 0;
}
int main(int argc,char **argv) {
    struct stat out,err;
    if (argc!=3 || strcmp(argv[1],"--query-settings") || getuid()!=1000 || geteuid()!=1000 ||
        fstat(STDOUT_FILENO,&out) || fstat(STDERR_FILENO,&err) || !S_ISREG(out.st_mode) ||
        !S_ISREG(err.st_mode) || out.st_size || err.st_size || out.st_nlink!=1 || err.st_nlink!=1 ||
        (out.st_mode&0777)!=0600 || (err.st_mode&0777)!=0600 ||
        (out.st_dev==err.st_dev && out.st_ino==err.st_ino)) return 2;
    char *end=NULL;errno=0;unsigned long address=strtoul(argv[2],&end,10);
    if (errno || !end || *end || !address || address>127) return 2;
    struct sigaction sa;memset(&sa,0,sizeof(sa));sa.sa_handler=stop;
    if (sigaction(SIGINT,&sa,NULL) || sigaction(SIGTERM,&sa,NULL)) return 2;
    static const unsigned char request[32]={0x41,0x53,0x50,0x01,0,0,0,6};
    unsigned char bytes[4096];size_t received=0;int result=2,rc,opened=0;
    struct su_session *s=NULL;struct su_report r={0};
    if (log_step("open-intent",&r) || stopped) return 2;
    rc=su_open((unsigned)address,&s,&r);
    opened=rc==SU_OK;
    if (log_step("open-return",&r) || rc || stopped) goto cleanup;
    if (log_step("get-settings-write-intent",&r) || stopped) goto cleanup;
    rc=su_write(s,request,sizeof(request),5000,&r);
    if (log_step("get-settings-write-return",&r) || rc || stopped) goto cleanup;
    for (unsigned calls=0;calls<8 && received<sizeof(bytes);calls++) {
        unsigned char block[512];
        if (log_step("get-settings-read-intent",&r) || stopped) goto cleanup;
        rc=su_read(s,block,sizeof(block),5000,&r);
        if (r.count_known && r.raw_count>0) {
            size_t n=(size_t)r.raw_count;
            memcpy(bytes+received,block,n);received+=n;
            if (fwrite(block,1,n,stdout)!=n || fflush(stdout) || fsync(STDOUT_FILENO)) goto cleanup;
        }
        if (log_step("get-settings-read-return",&r) || rc || stopped) goto cleanup;
        if (received>=32) {
            if (word(bytes)!=0x41535001 || word(bytes+4)!=6 || word(bytes+16)!=0 || word(bytes+20)!=100) goto cleanup;
            if (received>=132) {if (received==132) result=0;break;}
        }
    }
cleanup:
    if (s) {
        if (opened) {
            if (log_step("close-intent",&r)) result=2;
            rc=su_close(s,&r);
            if (log_step("close-return",&r) || rc) result=2;
        }
        if (su_dispose(&s)) result=2;
    }
    if (stopped) result=2;
    return result;
}
