/* SPDX-License-Identifier: GPL-2.0-or-later
 * Synthetic lab wrapper for the public JBIG-KIT2.2 encode/decode API.
 * No printer, transport or native implementation under test is called.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "jbig.h"
#define LIMIT (16u*1024u*1024u)
static unsigned char *output;
static size_t used;
static uint32_t word(const unsigned char *p) {return (uint32_t)p[0]<<24|(uint32_t)p[1]<<16|(uint32_t)p[2]<<8|p[3];}
static void emit(unsigned char *p,size_t n,void *context) {
    (void)context;if(n>LIMIT-used)exit(80);memcpy(output+used,p,n);used+=n;
}
int main(void) {
    unsigned char header[28];
    if(fread(header,1,28,stdin)!=28 || memcmp(header,"JBR2",4))return 2;
    uint32_t op=word(header+4),w=word(header+8),h=word(header+12),l=word(header+16),mode=word(header+20),n=word(header+24);
    if(op>1 || mode>2 || !w || !h || w>65535 || h>65535 || (uint64_t)w*h>64u*1024u*1024u || !l || l>65535 || n>LIMIT)return 3;
    size_t stride=(w+7)/8,rawsize=stride*h;
    unsigned char *input=malloc(n?n:1);output=malloc(LIMIT);if(!input || !output)return 4;
    if(fread(input,1,n,stdin)!=n || fgetc(stdin)!=EOF)return 5;
    if(!op) {
        if(n!=rawsize)return 6;
        if(w%8)for(uint32_t y=0;y<h;y++)if(input[y*stride+stride-1]&((1u<<(8-w%8))-1))return 7;
        struct jbg_enc_state enc;unsigned char *planes[]={input};
        jbg_enc_init(&enc,w,h,1,planes,emit,NULL);
        jbg_enc_options(&enc,mode?3:0,mode?0x5c:0,l,mode==2?16:0,0);
        jbg_enc_out(&enc);jbg_enc_free(&enc);
    } else {
        if(n<22 || input[0] || input[1] || input[2]!=1 || input[3] || word(input+4)!=w || word(input+8)!=h || word(input+12)!=l ||
           input[16]!=(mode==2?16:0) || input[17] || input[18]!=(mode?3:0) || input[19]!=(mode?0x5c:0))return 8;
        struct jbg_dec_state dec;size_t consumed=0;
        jbg_dec_init(&dec);jbg_dec_maxsize(&dec,w,h);dec.maxmem=32u*1024u*1024u;
        int rc=jbg_dec_in(&dec,input,n,&consumed);
        if(rc!=JBG_EOK || consumed!=n || jbg_dec_getwidth(&dec)!=w || jbg_dec_getheight(&dec)!=h ||
           jbg_dec_getplanes(&dec)!=1 || jbg_dec_getsize(&dec)!=rawsize) {
            fprintf(stderr,"decode=%d consumed=%zu/%u\n",rc,consumed,n);return 9;
        }
        emit(jbg_dec_getimage(&dec,0),rawsize,NULL);jbg_dec_free(&dec);
    }
    if(fwrite(output,1,used,stdout)!=used || fflush(stdout))return 10;
    free(input);free(output);return 0;
}
