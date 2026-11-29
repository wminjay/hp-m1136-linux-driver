/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "test_print_ddi_cases.h"
#include <stdio.h>
#include <stdlib.h>
void *td_heap_alloc(uint32_t n) {return malloc(n);}
void td_heap_free(void *p) {free(p);}
_Noreturn void td_panic(uint32_t line) {fprintf(stderr,"DDI_FAILED_LINE=%u\n",line);exit(1);}
void td_mismatch(uint32_t field,uint32_t offset,uint32_t actual,uint32_t expected) {fprintf(stderr,"MISMATCH field=%u offset=%u actual=%u expected=%u\n",field,offset,actual,expected);}
static unsigned char *read(const char *name,uint32_t *n) {
    FILE *f=fopen(name,"rb");if(!f||fseek(f,0,SEEK_END))exit(2);long size=ftell(f);if(size<=0||size>4*1024*1024||fseek(f,0,SEEK_SET))exit(2);
    unsigned char *p=malloc((size_t)size);if(!p||fread(p,1,(size_t)size,f)!=(size_t)size||fclose(f))exit(2);*n=(uint32_t)size;return p;
}
int main(int argc,char **argv) {
    if(argc!=3)return 2;
    uint32_t n;unsigned char *p=read(argv[1],&n);struct td_result device;td_run(p,n,&device);free(p);
    p=read(argv[2],&n);struct td_document_result document;td_document_run(p,n,&document);free(p);
    printf("{\"result\":\"passed\",\"device_oracles\":%u,\"device_scenarios\":%u,\"document_oracles\":%u,\"pages\":%u,\"resets\":%u,\"io_failures\":%u,\"allocation_failures\":%u,\"invalid_states\":%u,\"document_guard_checks\":%u}\n",
        device.oracle_cases,device.scenarios,document.oracle_cases,document.pages,document.resets,document.io_failures,document.allocation_failures,document.invalid_states,document.guard_checks);return 0;
}
