/* SPDX-License-Identifier: GPL-2.0-or-later
 * Compiled ONLY into explicit fake test programs, never production objects.
 * Injection is local journal I/O, not a syscall sandbox or actual disk failure.
 */
#if !defined(PU_OFFLINE_TEST) || !defined(PUJ_TEST_IO)
#error "Requires offline fake build and journal test hooks"
#endif
#include "print_usb_fake.h"
#include <errno.h>
#include <limits.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
unsigned puj_test_writes,puj_test_syncs,puj_test_closes;
static int value(const char *key,int fallback) {
    const char *s=getenv(key);if(!s) return fallback;
    char *end=NULL;errno=0;long n=strtol(s,&end,10);
    if(errno || !*s || *end || n<INT_MIN || n>INT_MAX) abort();
    return (int)n;
}
ssize_t puj_test_write(int fd,const void *data,size_t size) {
    ++puj_test_writes;
    const char *style=getenv("M1136_TEST_WRITE_STYLE");if(!style) style="error";
    if(!strcmp(style,"short")) return write(fd,data,size>31?31:size);
    if(!strcmp(style,"one")) return write(fd,data,1);
    if((int)puj_test_writes==value("M1136_TEST_WRITE_AT",0)) {
        if(!strcmp(style,"zero")) return 0;
        if(!strcmp(style,"over")) return (ssize_t)size+1;
        if(!strcmp(style,"partial-error")) {
            ssize_t ignored=write(fd,data,size>7?7:size);(void)ignored;
        }
        errno=EIO;return -1;
    }
    return write(fd,data,size);
}
int puj_test_fsync(int fd) {
    ++puj_test_syncs;
    if((int)puj_test_syncs==value("M1136_TEST_FSYNC_AT",0)) { errno=EIO;return -1; }
    return fsync(fd);
}
int puj_test_close(int fd) {
    ++puj_test_closes;
    int result=close(fd);
    if((int)puj_test_closes==value("M1136_TEST_CLOSE_AT",0)) { errno=EIO;return -1; }
    return result;
}
void puj_test_transport(void) {
    pf.bulk_rc=value("M1136_TEST_NATIVE_RC",pf.bulk_rc);
    pf.bulk_actual=value("M1136_TEST_NATIVE_COUNT",pf.bulk_actual);
    pf.release_rc=value("M1136_TEST_RELEASE_RC",pf.release_rc);
}
