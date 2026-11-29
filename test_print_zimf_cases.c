/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic fixture/ownership tests. */
#include "test_print_zimf_cases.h"
#include "print_ddi_internal.h"
#include "print_sha256.h"
#define T(x) do {if(!(x))return __LINE__;} while(0)
#define C(x) do {if(!(x)){state.error=__LINE__;return 0;}} while(0)
static const struct fz_api *api;static struct fz_result result;
static uint32_t word(const unsigned char *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static void put(unsigned char *p,uint32_t v) {for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(v>>(8*i));}
static void zero(void *p,uint32_t n) {unsigned char *b=p;for(uint32_t i=0;i<n;i++)b[i]=0;}
static void copy(void *d,const void *s,uint32_t n) {unsigned char *a=d;const unsigned char *b=s;for(uint32_t i=0;i<n;i++)a[i]=b[i];}
static int same(const void *a,const void *b,uint32_t n) {const unsigned char *x=a,*y=b;for(uint32_t i=0;i<n;i++)if(x[i]!=y[i])return 0;return 1;}
static int hash(const unsigned char *p,uint32_t n,const unsigned char *wanted) {unsigned char value[32];return !pu_job_sha256(p,n,value)&&same(value,wanted,32);}
struct memory {unsigned char *raw,*p;uint32_t n;};
static struct memory memory[32];static uint32_t allocations,allocation_fail,guard_error;
static void *allocate(void *context,uint32_t n) {
    (void)context;allocations++;if(allocations==allocation_fail)return NULL;
    if(n>4*1024*1024)return NULL;
    for(unsigned i=0;i<32;i++)if(!memory[i].raw) {
        unsigned char *p=api->allocate(n+64);if(!p)return NULL;
        for(unsigned j=0;j<32;j++){p[j]=0xa5;p[32+n+j]=0x5a;}
        memory[i]=(struct memory){p,p+32,n};return p+32;
    }
    guard_error=__LINE__;return NULL;
}
static void release(void *context,void *p) {
    (void)context;
    for(unsigned i=0;i<32;i++)if(memory[i].raw&&memory[i].p==p) {
        for(unsigned j=0;j<32;j++)if(memory[i].raw[j]!=0xa5||memory[i].p[memory[i].n+j]!=0x5a)guard_error=__LINE__;
        result.guards++;api->release(memory[i].raw);zero(&memory[i],sizeof(memory[i]));return;
    }
    guard_error=__LINE__;
}
static uint32_t empty(void) {T(!guard_error);for(unsigned i=0;i<32;i++)T(!memory[i].raw);return 0;}
static struct {
    const unsigned char *expected;uint32_t count,index,received,error,permissive;
    uint32_t begins,datas,ends,fail_begin,fail_data,fail_end;
    struct pz_decoder *decoder;
    unsigned char pixels[1024*1024];
} state;
static uint32_t begin(void *context,const struct pz_record *record) {
    (void)context;state.begins++;if(state.begins==state.fail_begin)return 0;
    state.received=0;
    if(state.permissive)return 1;
    C(state.index<state.count);const unsigned char *expected=state.expected+state.index*80;
    C(record->metadata_bytes==word(expected)&&record->external==word(expected+4)&&record->kind==word(expected+8)&&record->flags==word(expected+12));
    C(hash(record->metadata,record->metadata_bytes,expected+16));
    uint32_t used=777;C(api->write(state.decoder,NULL,0,&used)==PZ_BUSY&&!used);C(api->finish(state.decoder)==PZ_BUSY&&api->abort(state.decoder)==PZ_BUSY);
    if(record->kind==9) {
        struct pz_raster bitmap;C(!api->raster(record,&bitmap));
        C(bitmap.bitmap_width&&bitmap.bitmap_height&&bitmap.pixel_bytes==record->external&&bitmap.rop==0xcc0000);
        C(bitmap.width==bitmap.bitmap_width&&bitmap.height==bitmap.bitmap_height);result.rasters++;
    }
    if(record->kind==1||record->kind==5||record->kind==12||record->kind==13) {
        const unsigned char *tags;uint32_t bytes;C(!api->vector(record,0,&tags,&bytes));
        struct pz_tag tag;uint32_t n=0,block=0;C(!api->next(tags,bytes,&n,&tag));C(!tag.id&&!api->uint_value(&tag,&block));
        C(block==(record->kind==1?1:record->kind==5?4:record->kind==12?2:3));
        while(n<bytes)C(!api->next(tags,bytes,&n,&tag));
    }
    return 1;
}
static uint32_t data(void *context,uint32_t offset,const unsigned char *p,uint32_t n) {
    (void)context;state.datas++;if(state.datas==state.fail_data)return 0;
    C(offset==state.received&&n&&n<=65536&&n<=sizeof(state.pixels)-offset);
    copy(state.pixels+offset,p,n);state.received+=n;return 1;
}
static uint32_t end(void *context) {
    (void)context;state.ends++;if(state.ends==state.fail_end)return 0;
    if(!state.permissive) {
        C(state.index<state.count);const unsigned char *expected=state.expected+state.index*80;
        C(state.received==word(expected+4)&&hash(state.pixels,state.received,expected+48));
    }
    state.index++;result.records++;return 1;
}
static struct pz_decoder *create(const unsigned char *expected,uint32_t count,uint32_t permissive) {
    zero(&state,sizeof(state));state.expected=expected;state.count=count;state.permissive=permissive;
    struct pz_allocator a={NULL,allocate,release};struct pz_callbacks c={NULL,begin,data,end};
    state.decoder=api->create(&a,&c,(struct pz_limits){1024*1024,4*1024*1024});return state.decoder;
}
static uint32_t success(const unsigned char *wire,uint32_t bytes,const unsigned char *expected,uint32_t count,uint32_t mode) {
    struct pz_decoder *d=create(expected,count,0);T(d);uint32_t position=0,step=0;
    static const uint32_t sizes[]={1,2,3,5,7,31,32,33,63,127,4096};
    while(position<bytes) {
        uint32_t n=mode==0?bytes:mode==1?sizes[step++%11]:mode==2?65536:mode==3?131:1;if(n>bytes-position)n=bytes-position;
        uint32_t used=0;T(!api->write(d,wire+position,n,&used));T(used==n);position+=n;T(!state.error);
    }
    T(!api->finish(d)&&!api->finish(d)&&!api->status(d)&&state.index==count&&!state.error);
    uint32_t used=8;T(api->write(d,NULL,0,&used)==PZ_STATE&&!used);api->destroy(d);T(!empty());result.streams++;return 0;
}
static uint32_t bridge_write(void *context,void *printer,const unsigned char *p,uint32_t n,uint32_t *done) {
    (void)context;if(printer!=(void *)(uintptr_t)0x1136)return 0;return api->write(state.decoder,p,n,done)==PZ_OK;
}
static uint32_t bridge(const unsigned char *wire,uint32_t bytes,const unsigned char *expected,uint32_t count) {
    const unsigned char *mode=NULL;uint32_t mode_bytes=0;const uint16_t *title=NULL,*address=NULL;uint16_t inline_title[1]={0};
    for(uint32_t position=4;position<bytes;) {
        uint32_t n=word(wire+position+4),external=word(wire+position+8);
        if(word(wire+position+16)==1) {
            struct pz_record record={wire+position,n-external,n,external,word(wire+position+12),1,0,1};
            const unsigned char *tags;uint32_t tn;struct pz_tag tag;
            T(!api->vector(&record,0,&tags,&tn));T(!api->find(tags,tn,3,&tag));mode=tag.data;mode_bytes=tag.bytes;
            T(!api->find(tags,tn,2,&tag));address=(const uint16_t *)tag.data;
            uint32_t rc=api->find(tags,tn,1,&tag);T(rc==PZ_OK||rc==PZ_END);
            if(!rc)title=tag.inline_value?inline_title:(const uint16_t *)tag.data;
            break;
        }
        position+=n;
    }
    T(mode&&mode_bytes&&address);struct pz_decoder *d=create(expected,count,0);T(d);
    struct pd_services services={0};services.allocate=allocate;services.release=release;services.write=bridge_write;
    struct pd_surface surface;zero(&surface,sizeof(surface));
    struct pd_document *document=pd_doc_start(&services,(void *)(uintptr_t)0x1136,mode,mode_bytes,address,title,&surface);T(document&&pd_doc_ready(document));
    for(uint32_t position=4;position<bytes;) {
        uint32_t n=word(wire+position+4),external=word(wire+position+8);
        if(word(wire+position+16)==9) {
            struct pz_record record={wire+position,n-external,n,external,word(wire+position+12),9,0,3};struct pz_raster bitmap;
            T(!api->raster(&record,&bitmap));unsigned char *pixels=allocate(NULL,external);T(pixels);
            surface.sizlBitmap=(struct pd_size){(int32_t)bitmap.bitmap_width,(int32_t)bitmap.bitmap_height};surface.iBitmapFormat=5;surface.cjBits=external;surface.pvBits=pixels;
            uint32_t negative=bitmap.flags&16;surface.lDelta=negative?-(int32_t)bitmap.stride:(int32_t)bitmap.stride;
            surface.pvScan0=pixels+(negative?bitmap.stride*(bitmap.bitmap_height-1):0);
            T(pd_doc_page_start(document,&surface));copy(pixels,wire+position+n-external,external);T(pd_doc_send(document,&surface));release(NULL,pixels);result.bridge_pages++;
        }
        position+=n;
    }
    T(pd_doc_finish(document,0,&surface));pd_doc_delete(document);T(!api->finish(d)&&state.index==count&&!state.error);api->destroy(d);T(!empty());result.bridges++;return 0;
}
static uint32_t rejected(const unsigned char *wire,uint32_t bytes,uint32_t wanted) {
    struct pz_decoder *d=create(NULL,0,1);T(d);uint32_t used=0,rc=api->write(d,wire,bytes,&used);if(!rc)rc=api->finish(d);
    T(rc==wanted&&api->status(d)==wanted);uint32_t calls=state.begins+state.datas+state.ends;
    T(api->write(d,wire,bytes,&used)==wanted&&!used&&api->finish(d)==wanted);T(calls==state.begins+state.datas+state.ends);
    api->destroy(d);T(!empty());result.rejections++;return 0;
}
static uint32_t negatives(const unsigned char *wire,uint32_t bytes) {
    for(uint32_t cut=0;cut<bytes;cut++)T(!rejected(wire,cut,PZ_TRUNCATED));
    unsigned char bad[128];zero(bad,sizeof(bad));copy(bad,wire,36);bad[0]^=1;T(!rejected(bad,36,PZ_FORMAT));bad[0]^=1;
    bad[4]^=1;T(!rejected(bad,36,PZ_FORMAT));bad[4]^=1;
    put(bad+8,31);T(!rejected(bad,36,PZ_FORMAT));put(bad+8,32);put(bad+12,1);T(!rejected(bad,36,PZ_FORMAT));put(bad+12,0);
    put(bad+16,1);T(!rejected(bad,36,PZ_FORMAT));put(bad+16,0);
    put(bad+32,UINT32_MAX);T(!rejected(bad,36,PZ_FORMAT));put(bad+32,0);
    put(bad+8,40);put(bad+32,1);put(bad+36,39);put(bad+40,40);T(!rejected(bad,44,PZ_FORMAT));
    struct pz_decoder *d=create(NULL,0,1);T(d);uint32_t used=9;T(!api->write(d,wire,2,&used)&&used==2);T(api->abort(d)==PZ_ABORTED);T(api->write(d,wire,bytes,&used)==PZ_ABORTED&&!used);api->destroy(d);T(!empty());result.rejections++;
    for(unsigned which=0;which<2;which++) {
        d=create(NULL,0,1);T(d);if(which)state.fail_end=1;else state.fail_begin=1;
        T(api->write(d,wire,bytes,&used)==PZ_CALLBACK&&api->finish(d)==PZ_CALLBACK);T(!state.error);api->destroy(d);T(!empty());result.rejections++;
    }
    uint32_t next=allocations+1;allocation_fail=next;T(!create(NULL,0,1));allocation_fail=0;T(!empty());result.rejections++;
    d=create(NULL,0,1);T(d);allocation_fail=allocations+1;T(api->write(d,wire,bytes,&used)==PZ_MEMORY);allocation_fail=0;api->destroy(d);T(!empty());result.rejections++;
    return 0;
}
static uint32_t contracts(const unsigned char *wire,uint32_t bytes) {
    uint32_t position=4;
    while(position<bytes&&word(wire+position+16)!=9)position+=word(wire+position+4);
    T(position<bytes);uint32_t external=word(wire+position+8),metadata=word(wire+position+4)-external;
    T(metadata==228&&external>1);struct pz_decoder *d=create(NULL,0,1);T(d);state.fail_data=1;
    uint32_t used=0;T(api->write(d,wire,bytes,&used)==PZ_CALLBACK);T(api->status(d)==PZ_CALLBACK&&!state.error);
    uint32_t callbacks=state.begins+state.datas+state.ends;T(api->write(d,wire,bytes,&used)==PZ_CALLBACK&&!used);
    T(callbacks==state.begins+state.datas+state.ends);api->destroy(d);T(!empty());result.contracts++;
    d=create(NULL,0,1);T(d);T(!api->write(d,wire,position+metadata+1,&used));T(state.received==1);
    uint32_t ended=state.ends;T(api->abort(d)==PZ_ABORTED&&api->finish(d)==PZ_ABORTED);T(state.ends==ended);api->destroy(d);T(!empty());result.contracts++;
    struct pz_allocator a={NULL,allocate,release};struct pz_callbacks c={NULL,begin,data,end};
    for(unsigned i=0;i<2;i++) {
        zero(&state,sizeof(state));state.permissive=1;
        d=api->create(&a,&c,(struct pz_limits){i?32:1024*1024,i?4*1024*1024:0});T(d);state.decoder=d;
        T(api->write(d,wire,bytes,&used)==PZ_LIMIT);api->destroy(d);T(!empty());result.contracts++;
    }
    T(!api->create(&a,&c,(struct pz_limits){31,0}));result.contracts++;
    unsigned char *extra=api->allocate(bytes+1);T(extra);copy(extra,wire,bytes);extra[bytes]=0;T(!rejected(extra,bytes+1,PZ_FORMAT));api->release(extra);
    unsigned char record_bytes[228];copy(record_bytes,wire+position,228);
    struct pz_record record={record_bytes,228,228+external,external,word(record_bytes+12),9,0,3};
    for(unsigned bad=0;bad<9;bad++) {
        copy(record_bytes,wire+position,228);struct pz_raster raster,before;
        unsigned char *raw=(unsigned char *)&raster;for(uint32_t j=0;j<sizeof(raster);j++)raw[j]=0x55;before=raster;
        if(bad==0)put(record_bytes+104+68,UINT32_MAX);
        if(bad==1)put(record_bytes+104+52,external+1);
        if(bad==2)put(record_bytes+104+48,UINT32_MAX);
        if(bad==3)put(record_bytes+104,123);
        if(bad==4)put(record_bytes+48,7);
        if(bad==5)put(record_bytes+104+56,1);
        if(bad==6)put(record_bytes+104+80,0x200001);
        if(bad==7)put(record_bytes+104+8,0);
        if(bad==8)put(record_bytes+88,1);
        uint32_t wanted=(bad<3||bad==8)?PZ_FORMAT:PZ_UNSUPPORTED;
        T(api->raster(&record,&raster)==wanted&&same(&raster,&before,sizeof(raster)));result.contracts++;
    }
    copy(record_bytes,wire+position,228);put(record_bytes+32,47);const unsigned char *p=(const unsigned char *)(uintptr_t)1;uint32_t n=77;
    T(api->vector(&record,0,&p,&n)==PZ_FORMAT&&p==(const unsigned char *)(uintptr_t)1&&n==77);result.contracts++;
    unsigned char malformed[12]={0};struct pz_tag tag,before;unsigned char *tp=(unsigned char *)&tag;for(uint32_t j=0;j<sizeof(tag);j++)tp[j]=0x55;before=tag;
    for(unsigned bad=0;bad<3;bad++) {
        zero(malformed,sizeof(malformed));if(bad==0)put(malformed,0x80000005u);
        if(bad==1)put(malformed,2);
        if(bad==2) {put(malformed,3);put(malformed+4,UINT32_MAX);}
        uint32_t offset=0;T(api->next(malformed,bad==0?4:12,&offset,&tag)==PZ_FORMAT&&!offset&&same(&tag,&before,sizeof(tag)));result.contracts++;
    }
    unsigned char duplicate[8];put(duplicate,0xd2010001u);put(duplicate+4,0xd2010002u);T(!api->find(duplicate,8,1,&tag));
    uint32_t value=0;T(!api->uint_value(&tag,&value)&&value==1);result.contracts++;
    _Alignas(uint32_t) unsigned char unknown[68]={0};copy(unknown,"ZIMF",4);
    put(unknown+4,0xdca99acd);put(unknown+8,32);put(unknown+20,0xface1234);put(unknown+24,17);
    put(unknown+36,0xdca99acd);put(unknown+40,32);put(unknown+48,32);put(unknown+56,UINT32_MAX);
    d=create(NULL,0,1);T(d);T(api->write(d,unknown,sizeof(unknown),(uint32_t *)unknown)==PZ_ARGUMENT&&!api->status(d));
    T(!api->write(d,unknown,sizeof(unknown),&used)&&used==sizeof(unknown));T(state.index==2&&!api->finish(d));api->destroy(d);T(!empty());result.contracts++;
    return 0;
}
uint32_t fz_cases(const struct fz_api *functions,struct fz_result *out) {
    api=functions;zero(&result,sizeof(result));unsigned char h[60];T(api->read(h,16)&&same(h,"PZREF01\0",8));
    uint32_t documents=word(h+8),tags=word(h+12);T(documents==10&&tags==46);
    for(uint32_t i=0;i<documents;i++) {
        T(api->read(h,12));uint32_t bytes=word(h+4),count=word(h+8);T(word(h)==i&&bytes<=2*1024*1024&&count<=1024);
        unsigned char *wire=api->allocate(bytes),*expected=api->allocate(count*80);T(wire&&expected&&api->read(wire,bytes)&&api->read(expected,count*80));
        for(uint32_t mode=0;mode<5;mode++)if(mode!=4||bytes<65536)T(!success(wire,bytes,expected,count,mode));
        if(i<7)T(!bridge(wire,bytes,expected,count));
        if(!i)T(!negatives(wire,bytes));
        if(i==1)T(!contracts(wire,bytes));
        api->release(wire);api->release(expected);result.documents++;
    }
    for(uint32_t i=0;i<tags;i++) {
        T(api->read(h,60));uint32_t bytes=word(h+12);T(bytes<=100000);unsigned char *raw=api->allocate(bytes);T(raw&&api->read(raw,bytes));
        uint32_t offset=0;struct pz_tag tag;T(!api->next(raw,bytes,&offset,&tag)&&offset==bytes);T(tag.id==word(h)&&tag.type==word(h+4)&&tag.unit==word(h+8)&&tag.bytes==word(h+16));
        unsigned char scalar[8]={0};if(tag.inline_value)for(uint32_t j=0;j<tag.unit;j++)scalar[j]=(unsigned char)(j<4?tag.scalar>>(8*j):0);
        T(hash(tag.inline_value?scalar:tag.data,tag.bytes,h+28));uint32_t u=0xa1b2c3d4;int32_t s=-123456789;
        uint32_t ur=api->uint_value(&tag,&u),sr=api->int_value(&tag,&s);T((ur==PZ_OK)==(tag.type==1&&tag.unit<=4));T((sr==PZ_OK)==(!tag.type&&tag.unit<=4));
        T(u==word(h+20)&&(uint32_t)s==word(h+24));T(api->next(raw,bytes,&offset,&tag)==PZ_END);T(!api->find(raw,bytes,word(h),&tag));
        api->release(raw);result.tags++;
    }
    T(!empty());*out=result;return 0;
}
