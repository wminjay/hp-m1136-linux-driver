/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "test_print_zimf_cases.h"
#include <stdio.h>
#include <stdlib.h>
static FILE *input;
static uint32_t read_bytes(void *p,uint32_t n) {return fread(p,1,n,input)==n;}
static void *allocate(uint32_t n) {return malloc(n);}
static void release(void *p) {free(p);}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    input=fopen(argv[1],"rb");if(!input)return 2;
    struct fz_api api={pz_create,pz_destroy,pz_write,pz_finish,pz_abort,pz_status,pz_vector,pz_tag_next,pz_tag_find,pz_tag_uint,pz_tag_int,pz_raster24,read_bytes,allocate,release};
    struct fz_result r;uint32_t rc=fz_cases(&api,&r);
    if(rc) {fprintf(stderr,"ZIMF_FAILED_LINE=%u\n",rc);return 1;}
    if(fgetc(input)!=EOF||fclose(input))return 2;
    printf("{\"result\":\"passed\",\"documents\":%u,\"streams\":%u,\"records\":%u,\"rasters\":%u,\"tags\":%u,\"bridges\":%u,\"bridge_pages\":%u,\"rejections\":%u,\"contracts\":%u,\"guards\":%u}\n",r.documents,r.streams,r.records,r.rasters,r.tags,r.bridges,r.bridge_pages,r.rejections,r.contracts,r.guards);return 0;
}
