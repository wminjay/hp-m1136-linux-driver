/* SPDX-License-Identifier: GPL-2.0-or-later. Host-only heap fault/canary shim. */
#include "print_jbig_abi.h"
#include <stdlib.h>
#include <string.h>
static void *blocks[32];static uint32_t sizes[32],calls,fail_at,bad;
void jb_test_memory_reset(uint32_t failure) {
    for(unsigned i=0;i<32;i++)if(blocks[i])abort();
    calls=0;fail_at=failure;bad=0;
}
uint32_t jb_test_memory_live(void) {uint32_t n=0;for(unsigned i=0;i<32;i++)n+=blocks[i]!=NULL;return n;}
uint32_t jb_test_memory_bad(void) {return bad;}
void *jb_allocate(uint32_t n) {
    calls++;if(calls==fail_at)return NULL;
    for(unsigned i=0;i<32;i++)if(!blocks[i]) {
        unsigned char *p=malloc((size_t)n+32);if(!p)return NULL;
        memset(p,0xc6,16);memset(p+16,0xcd,n);memset(p+16+n,0xc6,16);blocks[i]=p;sizes[i]=n;return p+16;
    }
    abort();
}
void jb_release(void *p) {
    if(!p)return;
    for(unsigned i=0;i<32;i++)if(blocks[i] && (unsigned char *)blocks[i]+16==p) {
        unsigned char *b=blocks[i];
        for(unsigned j=0;j<16;j++)if(b[j]!=0xc6 || b[16+sizes[i]+j]!=0xc6)bad++;
        free(b);blocks[i]=NULL;return;
    }
    abort();
}
