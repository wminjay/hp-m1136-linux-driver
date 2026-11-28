/* SPDX-License-Identifier: GPL-2.0-or-later
 * GC streaming boundary reconstructed from acquired integer instructions;
 * coding uses the existing public JBIG adaptation. Not the original program.
 */
#include "print_jbig_abi.h"
#include "print_jbig_internal.h"
struct jb_session {
    struct pj_codec_state state;
    struct pj_bitmap bitmap;
    unsigned char bih[20],*band,*encoded;
    uint32_t stride,band_rows,received,buffered,capacity,emitted,busy,failed;
    int32_t initial_tx;
    jb_output output;void *context;
};
static void zero(void *p,uint32_t n) {unsigned char *b=p;for(uint32_t i=0;i<n;i++)b[i]=0;}
static void copy(void *d,const void *s,uint32_t n) {unsigned char *a=d;const unsigned char *b=s;for(uint32_t i=0;i<n;i++)a[i]=b[i];}
static uint32_t word(const unsigned char *p) {return (uint32_t)p[0]<<24|(uint32_t)p[1]<<16|(uint32_t)p[2]<<8|p[3];}
static void put(unsigned char *p,uint32_t n) {p[0]=(unsigned char)(n>>24);p[1]=(unsigned char)(n>>16);p[2]=(unsigned char)(n>>8);p[3]=(unsigned char)n;}
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlap(const void *a,uint32_t an,const void *b,uint32_t bn) {return an && bn && (uintptr_t)a<(uintptr_t)b+bn && (uintptr_t)b<(uintptr_t)a+an;}
static void destroy(struct jb_session *s) {jb_release(s->encoded);jb_release(s->band);jb_release(s);}
void *JB_CALL JBIG_StartEx(const unsigned char *input,int32_t tx,jb_output output,void *context) {
    if(!input || !output)return NULL;
    uint32_t w=word(input+4),h=word(input+8),l=word(input+12),options=input[19]&127;
    if(!w || w>65535 || (w&31) || !h || h>65535 || (uint64_t)w*h>PJ_MAX_PIXELS || (options&~0x5cu) || !(options&64))return NULL;
    if(!l)l=h<128?h:128;
    if(l>65535)return NULL;
    uint32_t mx=input[16]<128?input[16]:0;if(mx>23)mx=23;
    uint32_t min_tx=options&64?5:3;if(mx && mx<min_tx)mx=0;
    if(tx==INT32_MIN)return NULL;
    uint32_t at=(uint32_t)(tx<0?-tx:tx);
    if(at && (at<min_tx || at>mx || w<=128))return NULL;
    uint32_t stride=(w+7)/8,band_rows=l<h?l:h;
    if((uint64_t)stride*h>8u*1024*1024)return NULL;
    struct jb_session *s=jb_allocate(sizeof(*s));if(!s)return NULL;zero(s,sizeof(*s));
    uint64_t worst=(uint64_t)w*band_rows*2+4096;
    s->capacity=worst>PJ_MAX_OUTPUT?PJ_MAX_OUTPUT:(uint32_t)worst;
    s->band=jb_allocate((band_rows+2)*stride);s->encoded=jb_allocate(s->capacity);
    if(!s->band || !s->encoded) {destroy(s);return NULL;}
    zero(s->band,2*stride);s->stride=stride;s->band_rows=band_rows;s->initial_tx=tx;
    s->bitmap=(struct pj_bitmap){NULL,0,w,h,l,0};s->output=output;s->context=context;
    s->state.two_line=(options&64)!=0;s->state.typical=(options&8)!=0;
    s->bih[2]=1;put(s->bih+4,w);put(s->bih+8,h);put(s->bih+12,l);
    s->bih[16]=(unsigned char)mx;s->bih[18]=input[18]>15?3:input[18];s->bih[19]=(unsigned char)options;
    s->busy=1;output(s->bih,20,context);s->emitted=20;s->busy=0;return s;
}
void *JB_CALL JBIG_Start(const unsigned char *bih,int32_t tx,jb_output output,void *context) {
    return JBIG_StartEx(bih,tx,output,context);
}
static void marker(unsigned char *p,uint32_t tx) {p[0]=255;p[1]=6;zero(p+2,4);p[6]=(unsigned char)tx;p[7]=0;}
static int stripe(struct jb_session *s,uint32_t rows) {
    uint32_t first=s->received-rows,n=0,prefix=0,postfix=0;
    if(!first && s->initial_tx<0) {s->state.tx=(uint32_t)-s->initial_tx;prefix=8;}
    if(!first && s->initial_tx>0)postfix=8;
    if(s->emitted>PJ_MAX_OUTPUT-prefix-postfix)return 0;
    uint32_t cap=PJ_MAX_OUTPUT-s->emitted-prefix-postfix;if(cap>s->capacity-postfix)cap=s->capacity-postfix;
    if(pj_encode_stripe(&s->bitmap,s->band+2*s->stride,first,rows,&s->state,0,s->encoded,cap,&n))return 0;
    if(postfix && n>s->capacity-postfix)return 0;
    if(prefix) {unsigned char at[8];marker(at,s->state.tx);s->output(at,8,s->context);}
    if(postfix) {s->state.tx=(uint32_t)s->initial_tx;marker(s->encoded+n,s->state.tx);n+=8;}
    for(uint32_t off=0;off<n;) {uint32_t count=n-off;if(count>4075)count=4075;s->output(s->encoded+off,count,s->context);off+=count;}
    s->emitted+=prefix+n;
    /* [last-1,last] become the two rows before the next stripe. Safe at L0=1. */
    copy(s->band,s->band+rows*s->stride,2*s->stride);return 1;
}
uint32_t JB_CALL JBIG_Write(void *handle,const unsigned char *input,uint32_t stride,uint32_t rows) {
    struct jb_session *s=handle;if(!s || s->busy || s->failed)return 0;
    if((int32_t)rows<1)return 1;
    uint64_t bytes=(uint64_t)stride*rows;
    if(stride<s->stride || rows>s->bitmap.height-s->received || bytes>UINT32_MAX || !range(input,(uint32_t)bytes) ||
       overlap(input,(uint32_t)bytes,s,sizeof(*s)) || overlap(input,(uint32_t)bytes,s->band,(s->band_rows+2)*s->stride) ||
       overlap(input,(uint32_t)bytes,s->encoded,s->capacity)) {s->failed=1;return 0;}
    s->busy=1;
    for(uint32_t i=0;i<rows;i++) {
        copy(s->band+(s->buffered+2)*s->stride,input+i*stride,s->stride);s->buffered++;s->received++;
        if(s->buffered==s->band_rows || s->received==s->bitmap.height) {
            if(!stripe(s,s->buffered)) {s->failed=1;s->busy=0;return 0;}s->buffered=0;
        }
    }
    s->busy=0;return 1;
}
uint32_t JB_CALL JBIG_End(void *handle) {
    struct jb_session *s=handle;
    if(s && !s->busy) {s->busy=1;s->output(NULL,0,s->context);destroy(s);}return 0;
}
