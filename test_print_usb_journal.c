/* SPDX-License-Identifier: GPL-2.0-or-later
 * Local log API negative fixtures only; no pu_send invocation. */
#ifdef __APPLE__
#define _DARWIN_C_SOURCE 1
#endif
#include "print_usb_journal.h"
#include "print_usb_fake.h"
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
static size_t length(int fd) { struct stat s;assert(!fstat(fd,&s));return (size_t)s.st_size; }
int main(int argc,char **argv) {
    assert(argc==3);
    int directory=open(argv[1],O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    int input=open(argv[2],O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);assert(directory>=0 && input>=0);
    unsigned char original[PU_PLAN_SIZE],plan[PU_PLAN_SIZE];
    assert(read(input,original,sizeof(original))==(ssize_t)sizeof(original));assert(!close(input));
    struct pu_plan decoded;unsigned cases=0;
    for(size_t n=0;n<PU_PLAN_SIZE;++n) { assert(puj_parse_plan(original,n,&decoded));++cases; }
    assert(puj_parse_plan(original,PU_PLAN_SIZE+1,&decoded));++cases;
    assert(puj_parse_plan(NULL,PU_PLAN_SIZE,&decoded));++cases;
    assert(puj_parse_plan(original,PU_PLAN_SIZE,NULL));++cases;
    assert(!puj_parse_plan(original,PU_PLAN_SIZE,&decoded));++cases;
    const unsigned offsets[]={0,9,10,11,35,162,163,164,165,166,167};
    for(unsigned i=0;i<sizeof(offsets)/sizeof(offsets[0]);++i) {
        memcpy(plan,original,sizeof(plan));plan[offsets[i]]^=1;assert(puj_parse_plan(plan,sizeof(plan),&decoded));++cases;
    }
    struct pu_report report={.result=PU_OK};
    for(unsigned scenario=0;scenario<14;++scenario) {
        memcpy(plan,original,sizeof(plan));plan[168]^=(unsigned char)(scenario+1);
        struct pu_journal j;puj_init(&j);
        struct pu_event e={.operation=PU_OP_BEGIN,.edge=PU_INTENT};
        if(scenario==0) {
            assert(!puj_close(&j));assert(puj_create(&j,directory,plan));
            assert(j.failed && j.fd==-1 && j.directory==-1);++cases;continue;
        }
        assert(!puj_create(&j,directory,plan));
        if(scenario==1) {
            assert(!puj_record(&j,&e,&report));assert(!puj_finish(&j,&report));
            assert(j.finished && j.sequence==2);assert(!puj_close(&j));assert(!puj_close(&j));
            assert(puj_create(&j,directory,plan));assert(puj_close(&j));++cases;continue;
        }
        if(scenario==2) { e.sequence=1;assert(puj_record(&j,&e,&report));e.sequence=0; }
        if(scenario==3) { assert(!puj_record(&j,&e,&report));assert(puj_record(&j,&e,&report)); }
        if(scenario==4) assert(!fchmod(j.fd,0400));
        if(scenario==5) {
            int f=openat(directory,j.filename,O_WRONLY|O_APPEND|O_NOFOLLOW);assert(f>=0);
            assert(write(f,"x",1)==1);assert(!close(f));
        }
        if(scenario==6) {
            char moved[100];int n=snprintf(moved,sizeof(moved),"%s.preserved",j.filename);assert(n>0 && n<(int)sizeof(moved));
            assert(!renameat(directory,j.filename,directory,moved));
        }
        if(scenario==7) { j.busy=1;assert(puj_close(&j));assert(j.fd>=0);j.busy=0; }
        if(scenario==8) { assert(!puj_finish(&j,&report));assert(puj_finish(&j,&report)); }
        if(scenario==9) { j.sequence=PUJ_MAX_EVENTS;e.sequence=PUJ_MAX_EVENTS; }
        if(scenario==10) assert(!fchmod(directory,0500));
        if(scenario==11) {
            char linked[100];int n=snprintf(linked,sizeof(linked),"%s.link",j.filename);assert(n>0 && n<(int)sizeof(linked));
            assert(!linkat(directory,j.filename,directory,linked,0));
        }
        if(scenario==12) {
            /* O_APPEND prevents a displaced cursor from overwriting header. */
            assert(lseek(j.fd,0,SEEK_SET)==0);
            assert(!puj_record(&j,&e,&report));assert(!puj_finish(&j,&report));
            assert(j.sequence==2 && j.bytes>PUJ_HEADER_SIZE);assert(!puj_close(&j));++cases;continue;
        }
        if(scenario==13) {
            struct timespec times[2]={{0,UTIME_OMIT},{0,0}};
            times[1].tv_sec=(time_t)(j.modified_sec-1);times[1].tv_nsec=j.modified_nsec;
            assert(!futimens(j.fd,times));
        }
        assert(puj_record(&j,&e,&report));size_t before=length(j.fd);
        assert(j.failed && puj_record(&j,&e,&report) && puj_finish(&j,&report));
        assert(length(j.fd)==before);assert(puj_close(&j));assert(j.fd==-1 && j.directory==-1);
        if(scenario==10) assert(!fchmod(directory,0700)); /* Synthetic fault fixture only. */
        ++cases;
    }
    assert(!close(directory));
    assert(!pf.init_calls && !pf.opens && !pf.bulk_calls);
    printf("{\"journal_api_cases\":%u,\"truncated_capsule_sizes\":%u,\"fake_native_calls\":0}\n",cases,PU_PLAN_SIZE);
    return 0;
}
