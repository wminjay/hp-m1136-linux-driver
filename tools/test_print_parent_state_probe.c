/* SPDX-License-Identifier: GPL-2.0-or-later
 * Linux-only no-device diagnostic. Calls only the original parent's /proc stat
 * reader from the authority source, never pfa_authorize or a gate/transport.
 * Intercept read only to record the EXACT state consumed by that function.
 */
#define _GNU_SOURCE 1
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static unsigned char observed;
static unsigned char first_disk[4096];
static size_t first_disk_n;
static ssize_t observed_read(int fd, void *buffer, size_t maximum) {
    ssize_t n=read(fd,buffer,maximum);
    observed='?';
    if(n>3 && n<4096) {
        const unsigned char *p=buffer;
        for(size_t i=0;i+2<(size_t)n;++i) if(p[i]==')' && p[i+1]==' ') observed=p[i+2];
        if(observed=='D' && !first_disk_n) { first_disk_n=(size_t)n; memcpy(first_disk,p,(size_t)n); }
    }
    return n;
}
#define read observed_read
#include "print_first_page_authority.c"
#undef read

int main(void) {
    unsigned accepted[256]={0}, denied[256]={0};uint64_t start=0;
    unsigned parent=(unsigned)getppid();
    if(parent<=1 || puts("ready")<0 || fflush(stdout)) return 1;
    for(unsigned i=0;i<32768;++i) {
        uint64_t current=0;int result=parent_start(parent,&current);
        if(result) ++denied[observed];
        else { ++accepted[observed];if(start && current!=start) return 2;start=current; }
    }
    printf("{\"samples\":32768,\"parent_pid\":%u,\"parent_start\":%llu,\"states\":{",parent,(unsigned long long)start);
    unsigned emitted=0;
    for(unsigned i=0;i<256;++i) if(accepted[i] || denied[i]) {
        if(i<33 || i>126 || i=='"' || i=='\\') return 3;
        printf("%s\"%c\":{\"accepted\":%u,\"denied\":%u}",emitted++?",":"",i,accepted[i],denied[i]);
    }
    fputs("},\"first_D_stat_hex\":\"",stdout);
    for(size_t i=0;i<first_disk_n;++i) printf("%02x",first_disk[i]);
    return fputs("\"}\n",stdout)<0 || fflush(stdout)?4:0;
}
