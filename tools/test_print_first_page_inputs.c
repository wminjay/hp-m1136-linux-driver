/* SPDX-License-Identifier: GPL-2.0-or-later
 * In-memory tests only; stdin: fixed manifest followed by fixed job. Synthetic
 * capsule has no authority. Does not link a transport backend or open any file.
 */
#include "print_first_page_inputs.h"
#include "print_sha256.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned cases;
static unsigned char cap[PU_PLAN_SIZE], manifest[PFP_MANIFEST_BYTES], job[PFP_JOB_BYTES];
static struct pfp_expected limits = {4, 100, 1000, 11, 22}; /* test values only */
static struct pfp_inputs out;
static void u32(unsigned char *dst, uint32_t n) {
    dst[0]=(unsigned char)(n>>24); dst[1]=(unsigned char)(n>>16); dst[2]=(unsigned char)(n>>8); dst[3]=(unsigned char)n;
}
static int all_zero(const void *p, size_t n) {
    const unsigned char *b=p;
    while(n--) if (*b++) return 0;
    return 1;
}
static void check(enum pfp_result want, const unsigned char *c, size_t nc,
                  const unsigned char *m, size_t nm, const unsigned char *j, size_t nj,
                  const struct pfp_expected *lim) {
    ++cases; memset(&out,0xab,sizeof(out));
    enum pfp_result got=pfp_check_inputs(c,nc,m,nm,j,nj,lim,&out);
    if (got!=want || (want!=PFP_INPUTS_MATCH && !all_zero(&out,sizeof(out)))) {
        fprintf(stderr,"case %u, expected %d got %d\n",cases,(int)want,(int)got);exit(1);
    }
}
static void expect(enum pfp_result r) {check(r,cap,sizeof(cap),manifest,sizeof(manifest),job,sizeof(job),&limits);}
static void flip(size_t offset,enum pfp_result why) {cap[offset]^=1;expect(why);cap[offset]^=1;}

int main(void) {
    if(fread(manifest,1,sizeof(manifest),stdin)!=sizeof(manifest) || fread(job,1,sizeof(job),stdin)!=sizeof(job) ||
       fgetc(stdin)!=EOF || ferror(stdin)) return 2;
    memcpy(cap,"M1136P1\0",8);u32(cap+12,sizeof(job));u32(cap+16,limits.call_ms);u32(cap+20,limits.total_ms);
    cap[24]=1;cap[25]=(unsigned char)limits.current_address;cap[26]=2;
    const char serial[]="000000000QHDAGR6PR1a";cap[27]=(unsigned char)(sizeof(serial)-1);
    cap[28]=1;cap[29]=3;memcpy(cap+36,serial,sizeof(serial)-1);memcpy(cap+168,"NOT-AN-AUTHORIZATION",20);
    cap[271]=11;cap[279]=22;
    if(pu_job_sha256(manifest,sizeof(manifest),cap+200) || pu_job_sha256(job,sizeof(job),cap+232)) return 2;
    expect(PFP_INPUTS_MATCH);
    if(memcmp(job,out.job,sizeof(job)) || memcmp(out.plan.job_sha256,cap+232,32) || out.plan.target.address!=4) return 1;
    job[0]^=1; if(out.job[0]==job[0]) return 1;job[0]^=1; /* separate owned copy */
    flip(0,PFP_CAPSULE);flip(8,PFP_LANE);flip(9,PFP_CAPSULE);flip(15,PFP_CONTENT_BINDING);
    flip(19,PFP_BUDGET);flip(23,PFP_BUDGET);flip(25,PFP_TARGET);flip(29,PFP_TARGET);flip(36,PFP_TARGET);
    cap[24]=2;expect(PFP_TARGET);cap[24]=1;cap[30]=1;expect(PFP_CAPSULE);cap[30]=0;
    cap[25]=7;expect(PFP_TARGET);limits.current_address=7;expect(PFP_INPUTS_MATCH);cap[25]=4;limits.current_address=4;
    flip(271,PFP_REGISTRY);flip(279,PFP_REGISTRY);
    limits.call_ms=1001;u32(cap+16,1001);expect(PFP_BUDGET);limits.call_ms=100;u32(cap+16,100);
    for(size_t n=200;n<264;++n) flip(n,PFP_CONTENT_BINDING);
    for(size_t n=0;n<sizeof(manifest);++n){manifest[n]^=1;expect(PFP_MANIFEST);manifest[n]^=1;}
    for(size_t n=0;n<sizeof(job);++n){job[n]^=1;expect(PFP_JOB);job[n]^=1;}
    /* Changing both bytes and their claimed capsule digest is not sufficient. */
    job[10]^=4;pu_job_sha256(job,sizeof(job),cap+232);expect(PFP_CONTENT_BINDING);
    job[10]^=4;pu_job_sha256(job,sizeof(job),cap+232);
    manifest[10]^=4;pu_job_sha256(manifest,sizeof(manifest),cap+200);expect(PFP_CONTENT_BINDING);
    manifest[10]^=4;pu_job_sha256(manifest,sizeof(manifest),cap+200);
    check(PFP_ARGUMENT,NULL,0,manifest,sizeof(manifest),job,sizeof(job),&limits);
    check(PFP_ARGUMENT,cap,sizeof(cap),NULL,0,job,sizeof(job),&limits);
    check(PFP_ARGUMENT,cap,sizeof(cap),manifest,sizeof(manifest),NULL,0,&limits);
    check(PFP_ARGUMENT,cap,sizeof(cap),manifest,sizeof(manifest),job,sizeof(job),NULL);
    check(PFP_CAPSULE,cap,sizeof(cap)-1,manifest,sizeof(manifest),job,sizeof(job),&limits);
    check(PFP_MANIFEST,cap,sizeof(cap),manifest,sizeof(manifest)-1,job,sizeof(job),&limits);
    check(PFP_JOB,cap,sizeof(cap),manifest,sizeof(manifest),job,sizeof(job)-1,&limits);
    if(pfp_check_inputs(cap,sizeof(cap),manifest,sizeof(manifest),job,sizeof(job),&limits,NULL)!=PFP_ARGUMENT) return 1;
    expect(PFP_INPUTS_MATCH);
    printf("%u counted cases passed; fixed inputs only, no transport\n",cases);
    return 0;
}
