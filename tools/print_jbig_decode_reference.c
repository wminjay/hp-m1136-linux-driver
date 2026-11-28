/* SPDX-License-Identifier: GPL-2.0-or-later. Public JBIG decode-only lab. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include "jbig.h"
static unsigned char input[16*1024*1024+1];
static uint32_t word(const unsigned char *p) {return (uint32_t)p[0]<<24|(uint32_t)p[1]<<16|(uint32_t)p[2]<<8|p[3];}
int main(void) {
    size_t n=fread(input,1,sizeof(input),stdin);
    if(n<22 || n>=sizeof(input) || ferror(stdin) || input[0] || input[1] || input[2]!=1 || input[3])return 2;
    uint32_t w=word(input+4),h=word(input+8);
    if(!w || !h || w>65535 || h>65535 || (uint64_t)w*h>64u*1024*1024)return 3;
    struct jbg_dec_state state;size_t used=0;jbg_dec_init(&state);jbg_dec_maxsize(&state,w,h);state.maxmem=32u*1024*1024;
    int rc=jbg_dec_in(&state,input,n,&used);
    if(rc!=JBG_EOK || used!=n || jbg_dec_getwidth(&state)!=w || jbg_dec_getheight(&state)!=h ||
       jbg_dec_getplanes(&state)!=1 || jbg_dec_getsize(&state)!=(size_t)((w+7)/8)*h) {
        fprintf(stderr,"decode=%d consumed=%zu/%zu\n",rc,used,n);jbg_dec_free(&state);return 4;
    }
    size_t raw=jbg_dec_getsize(&state);
    if(fwrite(jbg_dec_getimage(&state,0),1,raw,stdout)!=raw || fflush(stdout))return 5;
    jbg_dec_free(&state);return 0;
}
