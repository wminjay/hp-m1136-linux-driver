/* SPDX-License-Identifier: GPL-2.0-or-later. Shared host/ARM/Windows lab tests. */
#include "test_print_job_cases.h"
static void fill(void *p,unsigned v,uint32_t n) {unsigned char *b=p;for(uint32_t i=0;i<n;i++)b[i]=(unsigned char)v;}
static void copy(void *d,const void *s,uint32_t n) {unsigned char *a=d;const unsigned char *b=s;for(uint32_t i=0;i<n;i++)a[i]=b[i];}
static int same(const void *a,const void *b,uint32_t n) {const unsigned char *p=a,*q=b;for(uint32_t i=0;i<n;i++)if(p[i]!=q[i])return 0;return 1;}
static int value(const void *p,unsigned v,uint32_t n) {const unsigned char *b=p;for(uint32_t i=0;i<n;i++)if(b[i]!=v)return 0;return 1;}
static int word(const struct pj_test_api *a,uint32_t *n) {
    unsigned char b[4];if(!a->read(b,4))return 0;*n=(uint32_t)b[0]<<24|(uint32_t)b[1]<<16|(uint32_t)b[2]<<8|b[3];return 1;
}
static uint32_t guard_checks(const struct pj_test_api *a,unsigned char *input,unsigned char *out,unsigned char *work,struct pj_page *many) {
    uint32_t used=0xfeedface;
    struct pj_bitmap b={input,4,32,1,1,0},saved=b;
    struct pj_page page={b,32,600,600,9,7,0,0},old=page;
    fill(input,0,32);fill(out,0xa5,1024);fill(work,0xc6,2048);
    if(a->jbig(&b,input,32,&used,work,2048)!=PJ_ARGUMENT || !value(input,0,32))return 1;
    if(a->jbig(&b,out,100,&used,input,100)!=PJ_ARGUMENT || !value(input,0,32))return 2;
    if(a->jbig(&b,out,100,(uint32_t *)(void *)input,work,2048)!=PJ_ARGUMENT || !value(input,0,32))return 3;
    if(a->jbig(&b,out,100,(uint32_t *)(void *)out,work,2048)!=PJ_ARGUMENT || !value(out,0xa5,1024))return 4;
    if(a->jbig(&b,(unsigned char *)&b,sizeof(b),&used,work,2048)!=PJ_ARGUMENT || !same(&b,&saved,sizeof(b)))return 5;
    if(a->job(&page,1,1,(unsigned char *)&page,sizeof(page),&used,work,2048)!=PJ_ARGUMENT || !same(&page,&old,sizeof(page)))return 6;
    if(a->job(&page,1,1,out,1024,&used,input,2048)!=PJ_ARGUMENT || !value(input,0,32))return 7;
    if(a->job(&page,1,1,out,1024,(uint32_t *)(void *)input,work,2048)!=PJ_ARGUMENT || !value(input,0,32))return 8;
    if(a->job(&page,1,1,out,1024,&used,out,2048)!=PJ_ARGUMENT || !value(out,0xa5,1024))return 9;
    page.bitmap.height=2;page.bitmap.bytes=8;
    /* Shared readonly pixels are allowed;32 page frames still exceed1KiB. */
    for(unsigned i=0;i<32;i++)many[i]=page;
    used=123;if(a->job(many,32,1,out,1024,&used,work,2048)!=PJ_LIMIT || used || !value(out,0xa5,1024))return 10;
    return 0;
}
static uint32_t guards(const struct pj_test_api *a) {
    /* Heap keeps Windows' CRT-free fixture adapter below its stack-probe size. */
    struct guard_storage { _Alignas(uint32_t) unsigned char input[32],out[1024],work[2048];struct pj_page many[32];};
    struct guard_storage *s=a->allocate(sizeof(*s));if(!s)return 99;
    uint32_t rc=guard_checks(a,s->input,s->out,s->work,s->many);
    if(!a->release(s))return 98;
    return rc;
}
uint32_t pj_test_cases(const struct pj_test_api *a,struct pj_test_result *r) {
    *r=(struct pj_test_result){0};uint32_t failure=guards(a);if(failure)return 100+failure;r->guards=10;
    unsigned char magic[4];uint32_t count;
    if(!a->read(magic,4) || !same(magic,"PNJ1",4) || !word(a,&count) || !count || count>4096)return 1;
    for(uint32_t case_index=0;case_index<count;case_index++) {
        uint32_t h[8];for(unsigned i=0;i<8;i++)if(!word(a,&h[i]))return 2;
        uint32_t kind=h[0],cap=h[1],subtract=h[2],copies=h[3],argument_count=h[4],expected_rc=h[5],expected_n=h[6],stored=h[7];
        if(kind>1 || cap>PJ_MAX_OUTPUT || subtract>2*cap+1 || expected_rc>3 || expected_n>cap || !stored || stored>32)return 3;
        struct pj_page pages[32];void *pixels[32],*snapshots[32];uint32_t lengths[32];
        for(uint32_t i=0;i<stored;i++) {
            uint32_t v[12];for(unsigned j=0;j<12;j++)if(!word(a,&v[j]))return 4;
            if(!v[4] || v[4]>8u*1024*1024)return 5;
            pixels[i]=a->allocate(v[4]);snapshots[i]=a->allocate(v[4]);lengths[i]=v[4];
            if(!pixels[i] || !snapshots[i] || !a->read(pixels[i],v[4]))return 6;
            copy(snapshots[i],pixels[i],v[4]);
            pages[i]=(struct pj_page){{pixels[i],v[4],v[0],v[1],v[2],v[3]},v[5],v[6],v[7],v[8],v[9],v[10],v[11]};
        }
        unsigned char *expected=a->allocate(expected_n?expected_n:1),*output=a->allocate(cap+32);
        uint32_t need=cap*(kind?2:1),wn=subtract>need?0:need-subtract;
        unsigned char *work=a->allocate(wn+32);
        if(!expected || !output || !work || !a->read(expected,expected_n))return 7;
        fill(output,0xa5,cap+32);fill(work,0xc6,wn+32);uint32_t used=0xfeedface;
        uint32_t rc=kind?a->job(pages,argument_count,copies,output+16,cap,&used,work+16,wn):
            a->jbig(&pages[0].bitmap,output+16,cap,&used,work+16,wn);
        if(rc!=expected_rc)return 2000+case_index;
        if(!rc) {
            if(used!=expected_n || !same(output+16,expected,used) || !value(output+16+used,0xa5,cap-used))return 3000+case_index;
            r->output_bytes+=used;
        } else {
            if(!value(output+16,0xa5,cap) || (rc!=PJ_ARGUMENT && used))return 4000+case_index;
            r->rejected++;
        }
        if(!value(output,0xa5,16) || !value(output+cap+16,0xa5,16) || !value(work,0xc6,16) || !value(work+wn+16,0xc6,16))return 5000+case_index;
        for(uint32_t i=0;i<stored;i++) {
            if(!same(pixels[i],snapshots[i],lengths[i]) || !a->release(pixels[i]) || !a->release(snapshots[i]))return 6000+case_index;
        }
        if(!a->release(expected) || !a->release(output) || !a->release(work))return 8;
        r->cases++;if(kind)r->jobs++;else r->jbig++;
    }
    return 0;
}
