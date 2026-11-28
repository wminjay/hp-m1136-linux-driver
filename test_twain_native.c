/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic snapshots only. */
#include "twain_core.h"
#include "twain_dib.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
struct allocation {unsigned char *data;uint32_t bytes;unsigned locked;};
static struct {
    struct allocation slots[8];unsigned allocated,freed,live,acquired,released,fail_alloc,fail_lock,fail_release;
    unsigned char pixels[24];
} f;
static void *allocate(void *c,uint32_t n) {
    (void)c;if(f.fail_alloc)return NULL;
    for(unsigned i=0;i<8;i++)if(!f.slots[i].data) {
        f.slots[i].data=malloc(n);assert(f.slots[i].data);memset(f.slots[i].data,0xa5,n);
        f.slots[i].bytes=n;f.slots[i].locked=0;f.allocated++;f.live++;return &f.slots[i];
    }
    abort();
}
static void *lock(void *c,void *h) {
    (void)c;for(unsigned i=0;i<8;i++)if(h==&f.slots[i]) {
        if(f.fail_lock)return NULL;
        assert(f.slots[i].data && !f.slots[i].locked);f.slots[i].locked=1;return f.slots[i].data;
    }
    return h; /* Application-owned input ONEVALUE. */
}
static void unlock(void *c,void *h) {
    (void)c;for(unsigned i=0;i<8;i++)if(h==&f.slots[i]) {assert(f.slots[i].locked);f.slots[i].locked=0;return;}
}
static void free_handle(void *c,void *h) {
    (void)c;struct allocation *a=h;assert(a->data && !a->locked && f.live);
    free(a->data);a->data=NULL;f.freed++;f.live--;
}
static uint16_t acquire(void *ctx,struct tw_page *p) {
    const struct tw_source *s=ctx;f.acquired++;
    unsigned components=s->profile.pixel_type==1?1:3,stride=3*components+2;
    memset(f.pixels,0xe7,sizeof(f.pixels));
    for(unsigned y=0;y<2;y++)for(unsigned x=0;x<3*components;x++)f.pixels[y*stride+x]=(unsigned char)('a'+y*3*components+x);
    const struct tw_page page={f.pixels,f.pixels,2*stride,3,2,stride,s->profile.x_dpi,s->profile.y_dpi,s->profile.pixel_type};
    *p=page;return 0;
}
static int release(void *c,const struct tw_page *p) {(void)c;assert(p->lease==f.pixels);f.released++;return f.fail_release?1:0;}
static int event(void *c,const void *p) {(void)c;return p==(void *)1;}
static struct tw_identity app={.id=42},identity={.id=77};
static uint16_t call(struct tw_source *s,uint32_t dg,uint16_t dat,uint16_t msg,void *p) {return tw_source_entry(s,&app,dg,dat,msg,p);}
static uint16_t condition(struct tw_source *s) {struct tw_status status;assert(call(s,1,8,1,&status)==0 && !status.reserved);return status.condition;}
static uint16_t set(struct tw_source *s,uint16_t cap,uint16_t item) {
    struct tw_onevalue v={4,item};struct tw_capability c={cap,5,&v};return call(s,1,1,TWC_SET,&c);
}
static uint32_t one(struct tw_source *s,uint16_t msg) {
    struct tw_capability c={0x103,0,NULL};assert(call(s,1,1,msg,&c)==0 && c.container==4);
    unsigned char *v=lock(NULL,c.handle);uint16_t type;uint32_t index,result=0;memcpy(&type,v,2);memcpy(&index,v+6,4);assert(type==1 && index<2);memcpy(&result,v+14+2*index,2);
    unlock(NULL,c.handle);free_handle(NULL,c.handle);return result;
}
static void open_source(struct tw_source *s,unsigned pixel) {
    assert(!f.live);memset(&f,0,sizeof(f));
    const struct tw_backend b={s,acquire,release,event,allocate,lock,unlock,free_handle};const struct tw_profile p={2,150,150};
    tw_source_initialize(s,&b,p);assert(tw_source_enable_scan_settings(s));assert(call(s,1,3,TWC_OPENDS,&identity)==0);
    assert(set(s,0x101,(uint16_t)pixel)==0);
}
static void ready(struct tw_source *s) {
    struct tw_ui ui={0};assert(call(s,1,9,TWC_ENABLEDS,&ui)==0 && s->state==5);
    struct tw_event e={(void *)1,0};assert(call(s,1,2,TWC_PROCESSEVENT,&e)==4 && e.message==TWC_XFERREADY && s->state==6);
}
static uint32_t le32(const unsigned char *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static void check_dib(void *handle,unsigned pixel) {
    struct allocation *a=handle;assert(a->data && !a->locked);unsigned char *p=lock(NULL,handle);
    assert(le32(p)==40 && le32(p+4)==3 && le32(p+8)==2 && p[12]==1 && p[13]==0 && p[14]==(pixel==1?8:24) && !p[15]);
    assert(!le32(p+16) && le32(p+24)==5906 && le32(p+28)==5906 && !le32(p+36));
    if(pixel==1) {
        assert(a->bytes==1072 && le32(p+20)==8 && le32(p+32)==256);
        for(unsigned i=0;i<256;i++)assert(p[40+4*i]==i && p[41+4*i]==i && p[42+4*i]==i && !p[43+4*i]);
        assert(!memcmp(p+1064,"def\0abc\0",8));
    } else {
        assert(a->bytes==64 && le32(p+20)==24 && !le32(p+32));
        const unsigned char expected[24]={'l','k','j','o','n','m','r','q','p',0,0,0,'c','b','a','f','e','d','i','h','g',0,0,0};
        assert(!memcmp(p+40,expected,sizeof(expected)));
    }
    unlock(NULL,handle);
}
int main(void) {
    unsigned groups=0;struct tw_source s;open_source(&s,2);
    assert(one(&s,TWC_GETCURRENT)==0 && one(&s,TWC_GETDEFAULT)==0);
    struct tw_capability c={0x103,0,NULL};assert(call(&s,1,1,TWC_GET,&c)==0 && c.container==4);
    unsigned char *p=lock(NULL,c.handle);assert(le32(p+2)==2 && !le32(p+6) && !le32(p+10) && !p[14] && p[16]==2);
    unlock(NULL,c.handle);free_handle(NULL,c.handle);
    assert(set(&s,0x103,2)==0 && one(&s,TWC_GETCURRENT)==2 && one(&s,TWC_GETDEFAULT)==2);
    assert(one(&s,TWC_RESET)==0 && s.xfer_mech==0);
    assert(set(&s,0x103,1)==1 && condition(&s)==10 && s.xfer_mech==0);groups++;
    void *handle=(void *)123;
    assert(call(&s,2,TWC_IMAGE_NATIVE,TWC_GET,&handle)==1 && condition(&s)==11 && handle==(void *)123 && !f.acquired);
    ready(&s);assert(call(&s,2,TWC_IMAGE_NATIVE,TWC_GET,NULL)==1 && condition(&s)==10 && s.state==6);
    assert(set(&s,0x103,2)==1 && condition(&s)==11);groups++;
    unsigned allocated=f.allocated;f.fail_alloc=1;
    assert(call(&s,2,TWC_IMAGE_NATIVE,TWC_GET,&handle)==1 && condition(&s)==2 && handle==(void *)123 && f.allocated==allocated);
    assert(s.state==6 && s.held && !s.done && f.acquired==1 && !f.released);f.fail_alloc=0;groups++;
    unsigned freed=f.freed;f.fail_lock=1;
    assert(call(&s,2,TWC_IMAGE_NATIVE,TWC_GET,&handle)==1 && condition(&s)==2 && handle==(void *)123 && f.freed==freed+1 && !f.live);
    assert(s.state==6 && s.held && f.acquired==1 && !f.released);f.fail_lock=0;groups++;
    struct {unsigned char before[8];void *handle;unsigned char after[8];} result;
    memset(&result,0xa5,sizeof(result));assert(call(&s,2,TWC_IMAGE_NATIVE,TWC_GET,&result.handle)==6);
    for(unsigned i=0;i<8;i++)assert(result.before[i]==0xa5 && result.after[i]==0xa5);
    handle=result.handle;assert(s.state==7 && s.done && s.held && f.live==1 && !f.released);check_dib(handle,2);
    void *other=(void *)456;assert(call(&s,2,TWC_IMAGE_NATIVE,TWC_GET,&other)==1 && condition(&s)==11 && other==(void *)456 && f.live==1);groups++;
    struct tw_pending pending={0};assert(call(&s,1,5,TWC_ENDXFER,&pending)==0 && s.state==6 && !s.held && f.released==1 && f.live==1);
    assert(call(&s,1,3,TWC_CLOSEDS,NULL)==0);check_dib(handle,2);free_handle(NULL,handle);assert(f.allocated==f.freed);groups++;
    open_source(&s,1);ready(&s);assert(call(&s,2,TWC_IMAGE_NATIVE,TWC_GET,&handle)==6);check_dib(handle,1);
    free_handle(NULL,handle);assert(!f.released && s.held);assert(call(&s,1,5,TWC_RESET,&pending)==0 && !f.released && s.reset_held && !f.live);
    assert(call(&s,1,3,TWC_CLOSEDS,NULL)==0 && f.released==1 && !s.reset_held);groups++;
    open_source(&s,1);assert(set(&s,0x103,2)==0);ready(&s);
    assert(call(&s,2,TWC_IMAGE_NATIVE,TWC_GET,&handle)==1 && condition(&s)==9 && !f.live && s.state==6);
    unsigned char bytes[16384];memset(bytes,0xa5,sizeof(bytes));struct tw_image_memory x={0};x.memory.flags=9;x.memory.length=sizeof(bytes);x.memory.data=bytes;
    assert(call(&s,2,TWC_IMAGE_MEMORY,TWC_GET,&x)==6 && x.bytes_written==8 && x.bytes_per_row==4 && !memcmp(bytes,"abc\xa5" "def\xa5",8));
    assert(call(&s,1,3,TWC_CLOSEDS,NULL)==0 && f.released==1);assert(call(&s,1,3,TWC_OPENDS,&identity)==0 && s.xfer_mech==0);groups++;
    open_source(&s,2);ready(&s);memset(bytes,0xa5,sizeof(bytes));
    assert(call(&s,2,TWC_IMAGE_MEMORY,TWC_GET,&x)==6 && x.bytes_written==24 && x.bytes_per_row==12 && s.state==7 && !f.live);
    assert(!memcmp(bytes,"abcdefghi\xa5\xa5\xa5" "jklmnopqr\xa5\xa5\xa5",24));
    assert(call(&s,1,5,TWC_RESET,&pending)==0 && !f.released && s.reset_held);
    assert(!call(&s,1,3,TWC_CLOSEDS,NULL) && f.released==1);groups++;
    open_source(&s,1);ready(&s);assert(call(&s,2,TWC_IMAGE_NATIVE,TWC_GET,&handle)==6);f.fail_release=1;
    assert(call(&s,1,3,TWC_CLOSEDS,NULL)==1 && s.uncertain && f.released==1 && f.live==1);check_dib(handle,1);
    assert(call(&s,1,3,TWC_CLOSEDS,NULL)==1 && f.released==1);free_handle(NULL,handle);groups++;
    struct tw_page page={f.pixels,f.pixels,10,3,2,5,150,150,1};uint32_t size=0;
    assert(tw_dib_size(&page,&size)==0 && size==1072);unsigned char output[1080];memset(output,0xa5,sizeof(output));
    assert(tw_dib_encode(&page,output,1071)==10 && output[0]==0xa5);
    assert(tw_dib_encode(&page,f.pixels,1072)==10 && tw_dib_encode(&page,NULL,1072)==10);
    page.width=0;assert(tw_dib_size(&page,&size)==10);page.width=3;page.stride=0;assert(tw_dib_size(&page,&size)==10);
    page.stride=5;page.bytes=9;assert(tw_dib_size(&page,&size)==10);page.bytes=10;page.pixel_type=0;assert(tw_dib_size(&page,&size)==10);groups++;
    page.pixel_type=1;page.width=16384;page.stride=16384;page.height=4096;page.bytes=64u*1024*1024;
    size=0xdeadbeef;assert(tw_dib_size(&page,&size)==2 && size==0xdeadbeef);
    page.height=4095;page.bytes=page.height*page.stride;assert(tw_dib_size(&page,&size)==0);
    /* Correct bound is source pixels plus the 1064-byte gray header. */
    assert(size==page.bytes+1064 && size<=TWC_MAX_PAGE);groups++;
    assert(groups==12 && !f.live);puts("12 TWAIN native DIB groups passed; synthetic snapshots only");return 0;
}
