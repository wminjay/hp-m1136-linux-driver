/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic input file runner only. */
#include "test_print_job_cases.h"
#include <stdio.h>
#include <stdlib.h>
static FILE *input;
static int read_bytes(void *p,uint32_t n) {return fread(p,1,n,input)==n;}
static void *allocate(uint32_t n) {return malloc(n?n:1);}
static int release(void *p) {free(p);return 1;}
int main(int argc,char **argv) {
    if(argc!=2 || !(input=fopen(argv[1],"rb")))return 2;
    const struct pj_test_api api={pj_workspace,pj_jbig_encode,pj_build_job,read_bytes,allocate,release};
    struct pj_test_result r;uint32_t rc=pj_test_cases(&api,&r);
    if(rc) {fprintf(stderr,"native print case failure=%u cases=%u\n",rc,r.cases);return 1;}
    if(fgetc(input)!=EOF || ferror(input) || fclose(input))return 3;
    printf("{\"result\":\"passed\",\"cases\":%u,\"jbig\":%u,\"jobs\":%u,\"rejected\":%u,\"output_bytes\":%u,\"guards\":%u}\n",
        r.cases,r.jbig,r.jobs,r.rejected,r.output_bytes,r.guards);return 0;
}
