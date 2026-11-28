/* SPDX-License-Identifier: GPL-2.0-or-later. Same callback evidence on all CPUs. */
#include "test_print_jbig_cases.h"
struct event {uint32_t stage,is_null,bytes;unsigned char *data;};
struct observer {struct event *events;uint32_t count,seen,stage,bad;struct jb_test_result *result;};
static void fill(void *p,unsigned v,uint32_t n) {unsigned char *b=p;for(uint32_t i=0;i<n;i++)b[i]=(unsigned char)v;}
static void copy(void *d,const void *s,uint32_t n) {unsigned char *a=d;const unsigned char *b=s;for(uint32_t i=0;i<n;i++)a[i]=b[i];}
static int same(const void *a,const void *b,uint32_t n) {const unsigned char *p=a,*q=b;for(uint32_t i=0;i<n;i++)if(p[i]!=q[i])return 0;return 1;}
static int word(const struct jb_test_api *a,uint32_t *n) {
    unsigned char b[4];if(!a->read(b,4))return 0;*n=(uint32_t)b[0]<<24|(uint32_t)b[1]<<16|(uint32_t)b[2]<<8|b[3];return 1;
}
static void JB_CDECL observe(const unsigned char *p,uint32_t n,void *context) {
    struct observer *o=context;
    if(o->seen>=o->count) {o->bad=1;return;}
    const struct event *e=&o->events[o->seen++];
    if(o->stage!=e->stage || (!p)!=e->is_null || n!=e->bytes || (n && (!p || !same(p,e->data,n))))o->bad=1;
    o->result->callbacks++;o->result->output_bytes+=n;
}
uint32_t jb_test_cases(const struct jb_test_api *a,struct jb_test_result *r) {
    *r=(struct jb_test_result){0};unsigned char magic[4];uint32_t count;
    if(!a->read(magic,4) || !same(magic,"JBA1",4) || !word(a,&count) || !count || count>4096)return 1;
    for(uint32_t index=0;index<count;index++) {
        uint32_t h[7];unsigned char bih[24],saved[24];
        for(unsigned i=0;i<7;i++)if(!word(a,&h[i]))return 2;
        uint32_t ex=h[0],tx=h[1],stride=h[2],bytes=h[3],writes=h[4],events=h[5],accepted=h[6];
        if(ex>1 || bytes>8u*1024*1024 || writes>256 || events>4096 || accepted>1 || !a->read(bih,24))return 3;
        copy(saved,bih,24);
        unsigned char *raw=a->allocate(bytes+32),*snapshot=a->allocate(bytes?bytes:1);
        uint32_t *batches=a->allocate(writes?8*writes:8);struct event *expected=a->allocate(events?events*sizeof(*expected):sizeof(*expected));
        if(!raw || !snapshot || !batches || !expected)return 4;
        fill(raw,0xa5,bytes+32);if(!a->read(raw+16,bytes))return 5;copy(snapshot,raw+16,bytes);
        for(uint32_t i=0;i<writes*2;i++)if(!word(a,&batches[i]))return 6;
        for(uint32_t i=0;i<events;i++) {
            struct event *e=&expected[i];
            if(!word(a,&e->stage) || !word(a,&e->is_null) || !word(a,&e->bytes) || e->is_null>1 || e->bytes>16u*1024*1024)return 7;
            e->data=a->allocate(e->bytes?e->bytes:1);if(!e->data || !a->read(e->data,e->bytes))return 8;
        }
        struct observer o={expected,events,0,0,0,r};
        void *session=(ex?a->extended:a->start)(bih,(int32_t)tx,observe,&o);
        if((session!=NULL)!=accepted)return 1000+index;
        if(session) {
            uint32_t offset=0;
            for(uint32_t i=0;i<writes;i++) {
                uint32_t rows=batches[2*i];o.stage=i+1;
                if(a->write(session,raw+16+offset,stride,rows)!=batches[2*i+1])return 2000+index;
                if(batches[2*i+1] && (int32_t)rows>0) {
                    uint64_t n=(uint64_t)rows*stride;if(n>bytes-offset)return 9;offset+=(uint32_t)n;
                }
                r->writes++;
            }
            o.stage=UINT32_MAX;if(a->end(session))return 3000+index;
        } else r->rejected++;
        if(o.bad || o.seen!=o.count)return 4000+index;
        if(!same(bih,saved,24) || !same(raw+16,snapshot,bytes))return 5000+index;
        for(unsigned i=0;i<16;i++)if(raw[i]!=0xa5 || raw[16+bytes+i]!=0xa5)return 6000+index;
        for(uint32_t i=0;i<events;i++)if(!a->release(expected[i].data))return 10;
        if(!a->release(expected) || !a->release(batches) || !a->release(snapshot) || !a->release(raw))return 11;
        r->cases++;
    }
    return 0;
}
