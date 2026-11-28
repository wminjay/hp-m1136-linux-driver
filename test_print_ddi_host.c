/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "test_print_ddi_cases.h"
#include <stdio.h>
#include <stdlib.h>
void *td_heap_alloc(uint32_t n) {return malloc(n);}
void td_heap_free(void *p) {free(p);}
_Noreturn void td_panic(uint32_t line) {fprintf(stderr,"DDI test failed at line %u\n",line);exit(1);}
void td_mismatch(uint32_t which,uint32_t offset,uint32_t actual,uint32_t expected) {fprintf(stderr,"DDI mismatch field=%u offset=%u actual=%u expected=%u\n",which,offset,actual,expected);}
int main(int argc,char **argv) {
    if(argc!=2)return 90;
    FILE *f=fopen(argv[1],"rb");if(!f)return 91;
    if(fseek(f,0,SEEK_END))return 92;
    long length=ftell(f);if(length<12||length>2*1024*1024||fseek(f,0,SEEK_SET))return 93;
    unsigned char *data=malloc((size_t)length);if(!data||fread(data,1,(size_t)length,f)!=(size_t)length||fclose(f))return 94;
    struct td_result r;td_run(data,(uint32_t)length,&r);free(data);
    printf("{\"result\":\"passed\",\"oracle_cases\":%u,\"scenarios\":%u,\"allocations\":%u,\"bitmaps\":%u,\"palettes\":%u,\"guard_checks\":%u}\n",r.oracle_cases,r.scenarios,r.allocations,r.bitmaps,r.palettes,r.guard_checks);return 0;
}
