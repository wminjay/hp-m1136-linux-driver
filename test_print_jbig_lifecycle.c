/* SPDX-License-Identifier: GPL-2.0-or-later. Separate host lifecycle regression. */
#include "print_jbig_abi.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint32_t live,bad,reentries;
void *jb_allocate(uint32_t n) {void *p=malloc(n);if(p)live++;return p;}
void jb_release(void *p) {if(p) {if(!live)abort();live--;free(p);}}
struct capture {void *handle;unsigned char data[2048];uint32_t used,ended,reenter;};
static void JB_CDECL output(const unsigned char *p,uint32_t n,void *context) {
    struct capture *c=context;
    if(c->handle && c->reenter) {
        if(JBIG_Write(c->handle,NULL,0,0) || JBIG_End(c->handle) || live!=3)bad++;
        reentries++;
    }
    if(!p) {if(n)bad++;c->ended++;return;}
    if(n>sizeof(c->data)-c->used) {bad++;return;}memcpy(c->data+c->used,p,n);c->used+=n;
}
static unsigned char bih[24]={0,0,1,0,0,0,0,32,0,0,0,9,0,0,0,4,16,0,3,0x5c};
static void begin(struct capture *c) {c->handle=JBIG_Start(bih,0,output,c);if(!c->handle)abort();}
static void end(struct capture *c) {if(JBIG_End(c->handle))bad++;c->handle=NULL;}
int main(void) {
    unsigned char a[36],b[36];for(unsigned i=0;i<36;i++) {a[i]=(unsigned char)(i*17);b[i]=(unsigned char)(255-i*13);}
    struct capture reference_a={0},reference_b={0},inter_a={0},inter_b={0},reentrant={.reenter=1};
    begin(&reference_a);if(!JBIG_Write(reference_a.handle,a,4,9))bad++;end(&reference_a);
    begin(&reference_b);if(!JBIG_Write(reference_b.handle,b,4,9))bad++;end(&reference_b);
    begin(&inter_a);begin(&inter_b);if(live!=6)bad++;
    for(unsigned row=0;row<9;row++) {
        if(!JBIG_Write(inter_a.handle,a+4*row,4,1) || !JBIG_Write(inter_b.handle,b+4*row,4,1))bad++;
    }
    end(&inter_b);end(&inter_a);
    if(reference_a.used!=inter_a.used || memcmp(reference_a.data,inter_a.data,reference_a.used) ||
       reference_b.used!=inter_b.used || memcmp(reference_b.data,inter_b.data,reference_b.used) ||
       reference_a.ended!=1 || reference_b.ended!=1 || inter_a.ended!=1 || inter_b.ended!=1)bad++;
    begin(&reentrant);if(!JBIG_Write(reentrant.handle,a,4,9))bad++;end(&reentrant);
    if(live || reentrant.ended!=1 || reentries!=4)bad++;
    if(bad) {fprintf(stderr,"lifecycle bad=%u live=%u reentries=%u\n",bad,live,reentries);return 1;}
    printf("{\"result\":\"passed\",\"interleaved_images\":2,\"reentrant_callbacks\":%u,\"live\":%u}\n",reentries,live);return 0;
}
