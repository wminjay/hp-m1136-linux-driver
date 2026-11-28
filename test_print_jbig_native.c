/* SPDX-License-Identifier: GPL-2.0-or-later. Host/ARM runner, no printer access. */
#include "test_print_jbig_cases.h"
#include <stdio.h>
#include <stdlib.h>
void jb_test_memory_reset(uint32_t);
uint32_t jb_test_memory_live(void);
uint32_t jb_test_memory_bad(void);
static FILE *input;
static int read_bytes(void *p,uint32_t n) {return fread(p,1,n,input)==n;}
static void *allocate(uint32_t n) {return malloc(n?n:1);}
static int release(void *p) {free(p);return 1;}
static uint32_t callbacks;
static void JB_CDECL callback(const unsigned char *p,uint32_t n,void *c) {(void)p;(void)n;(void)c;callbacks++;}
static uint32_t faults(void) {
    unsigned char bih[24]={0,0,1,0,0,0,0,32,0,0,0,9,0,0,0,4,16,0,3,0x5c};
    for(uint32_t fail=1;fail<=3;fail++) {
        jb_test_memory_reset(fail);callbacks=0;
        if(JBIG_Start(bih,0,callback,NULL) || callbacks || jb_test_memory_live() || jb_test_memory_bad())return fail;
    }
    jb_test_memory_reset(0);callbacks=0;void *s=JBIG_Start(bih,0,callback,NULL);if(!s || callbacks!=1)return 4;
    if(JBIG_Write(s,NULL,0,0)!=1 || JBIG_Write(s,NULL,0,UINT32_MAX)!=1 || callbacks!=1)return 5;
    if(JBIG_Write(s,NULL,4,1)!=0 || JBIG_Write(s,bih,4,1)!=0 || callbacks!=1)return 6;
    if(JBIG_End(s) || callbacks!=2 || jb_test_memory_live() || jb_test_memory_bad() || JBIG_End(NULL))return 7;
    return 0;
}
int main(int argc,char **argv) {
    uint32_t rc=faults();if(rc) {fprintf(stderr,"native fault case=%u\n",rc);return 4;}
    if(argc!=2 || !(input=fopen(argv[1],"rb")))return 2;
    const struct jb_test_api api={JBIG_Start,JBIG_StartEx,JBIG_Write,JBIG_End,read_bytes,allocate,release};
    struct jb_test_result r;rc=jb_test_cases(&api,&r);
    if(rc) {fprintf(stderr,"native stream case=%u completed=%u\n",rc,r.cases);return 1;}
    if(fgetc(input)!=EOF || ferror(input) || fclose(input) || jb_test_memory_live() || jb_test_memory_bad())return 3;
    printf("{\"result\":\"passed\",\"cases\":%u,\"writes\":%u,\"callbacks\":%u,\"output_bytes\":%u,\"rejected\":%u}\n",
        r.cases,r.writes,r.callbacks,r.output_bytes,r.rejected);return 0;
}
