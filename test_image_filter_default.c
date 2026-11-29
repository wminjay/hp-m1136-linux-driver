/* SPDX-License-Identifier: GPL-2.0-or-later. Real adapters; fake Win32/GDI/WIA. */
#include "driver_reimplementation/native/image_filter_api.h"
#define main unused_gdi_fixture_main
#define f gdif
#define input unused_input
#define output unused_output
#define HeapAlloc unused_HeapAlloc
#define HeapFree unused_HeapFree
#define GdipCreateBitmapFromStreamICM fixture_decode
#include "test_image_filter.c"
#undef main
#undef f
#undef input
#undef output
#undef HeapAlloc
#undef HeapFree
#undef GdipCreateBitmapFromStreamICM
#include "driver_reimplementation/native/image_filter_com_win32.h"
#define ERR ((int32_t)0x80004005u)
struct memory {struct imf_stream iface;unsigned refs,id;uint32_t pos,size;unsigned char data[210000];};
struct item {struct ifw_item iface;unsigned refs;};
struct property {struct ifw_property iface;unsigned refs;};
struct callback {struct ifc_callback iface;unsigned refs;};
static struct {
    unsigned raw,preview,heap_calls,heap_fail,heap_frees,heap_free_fail,live,stream_calls,stream_fail,stream_dirty;
    unsigned scan,rgb,bottom,rotation,gray_depth,photo;
    unsigned reads,read_fail,read_dirty,query_fail,query_dirty,clears,clear_fail,wrong_type,string_fail,read_false,guid_null,empty_dirty;
    unsigned bstr_allocs,bstr_frees,variants_allocated,variants_freed,app_writes,write_fail,short_write,over_write;
    unsigned messages,decode,apply,property_ids[32],cache_read_fail,payload,tail_fail,nexts,next_dirty;
    int32_t next_hr;
    uint64_t notified;void *allocations[16];struct ifc_hold hold;
    struct memory streams[4],app,input;struct item root,child;struct property properties;struct callback app_callback;
    struct ifc_filter *filter;struct ifc_callback *callback;
} w;
static const uint16_t name[]={97,0};
static const struct ifc_guid category_guid={123,0,0,{0}};
static int same_guid(const struct ifc_guid *a,const struct ifc_guid *b) {return !memcmp(a,b,16);}
static uint32_t get32(const unsigned char *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static void put32(unsigned char *p,uint32_t n) {for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(n>>(8*i));}
static uint16_t *new_bstr(const uint16_t *s) {size_t n=0;while(s[n])n++;uint16_t *p=malloc((n+1)*2);assert(p);memcpy(p,s,(n+1)*2);w.bstr_allocs++;return p;}
uint16_t *SysAllocString(const uint16_t *s) {return w.string_fail?NULL:new_bstr(s);}
void SysFreeString(uint16_t *p) {assert(p);w.bstr_frees++;free(p);}
void *HeapAlloc(void *heap,uint32_t flags,size_t n) {
    assert(heap==handle(10) && !flags);w.heap_calls++;if(w.heap_calls==w.heap_fail)return NULL;
    void *p=calloc(1,n);assert(p && w.heap_calls<=16);w.allocations[w.heap_calls-1]=p;w.live++;
    if(n==sizeof(struct imf_codec)) {assert(!gdif.allocation);gdif.allocation=p;}return p;
}
int HeapFree(void *heap,uint32_t flags,void *p) {
    assert(heap==handle(10) && !flags && p);w.heap_frees++;if(w.heap_frees==w.heap_free_fail)return 0;
    unsigned found=0;for(unsigned i=0;i<16;i++)if(w.allocations[i]==p) {w.allocations[i]=NULL;found++;}
    assert(found==1 && w.live);w.live--;if(p==gdif.allocation)gdif.allocation=NULL;free(p);return 1;
}
static uint32_t mem_add(struct imf_stream *p) {return ++((struct memory *)p)->refs;}
static uint32_t mem_release(struct imf_stream *p) {struct memory *m=(void *)p;assert(m->refs);return --m->refs;}
static int32_t mem_query(struct imf_stream *p,const void *iid,void **out) {(void)iid;*out=p;mem_add(p);return 0;}
static int32_t mem_read(struct imf_stream *p,void *out,uint32_t n,uint32_t *done) {
    struct memory *m=(void *)p;assert(m->refs);*done=0;
    if(m->id==1 && w.cache_read_fail)return ERR;
    uint32_t available=m->pos<m->size?m->size-m->pos:0,actual=n<available?n:available;
    if(actual)memcpy(out,m->data+m->pos,actual);
    m->pos+=actual;*done=actual;return actual==n?0:1;
}
static int32_t mem_write(struct imf_stream *p,const void *data,uint32_t n,uint32_t *done) {
    struct memory *m=(void *)p;assert(m->refs && n<=sizeof(m->data)-m->pos);*done=0;
    if(m==&w.app) {
        w.app_writes++;if(w.app_writes==w.write_fail) {*done=999;return ERR;}
        if(w.app_writes==w.over_write) {*done=n+1;return 0;}
        if(w.app_writes==w.short_write && n)n--;
    } else if(m->id==2 && w.tail_fail)return ERR;
    if(n)memcpy(m->data+m->pos,data,n);
    m->pos+=n;if(m->size<m->pos)m->size=m->pos;*done=n;return 0;
}
static int32_t mem_seek(struct imf_stream *p,int64_t move,uint32_t origin,uint64_t *out) {
    struct memory *m=(void *)p;assert(m->refs && origin<=2);int64_t base=origin==0?0:origin==1?m->pos:m->size;
    if(move< -base || move>(int64_t)sizeof(m->data)-base)return ERR;
    m->pos=(uint32_t)(base+move);if(out)*out=m->pos;return 0;
}
static int32_t mem_size(struct imf_stream *p,uint64_t n) {struct memory *m=(void *)p;if(n>sizeof(m->data))return IMF_NOMEM;m->size=(uint32_t)n;return 0;}
static const struct imf_stream_vtable memory_vt={mem_query,mem_add,mem_release,mem_read,mem_write,mem_seek,mem_size,NULL,NULL,NULL,NULL,NULL,NULL,NULL};
int32_t CreateStreamOnHGlobal(void *global,int32_t free_global,struct imf_stream **out) {
    assert(!global && free_global==1 && !*out);unsigned at=w.stream_calls++;assert(at<4);
    if(w.stream_calls==w.stream_fail && !w.stream_dirty)return ERR;
    struct memory *m=&w.streams[at];assert(!m->refs);m->iface.vt=&memory_vt;m->refs=1;m->id=at+1;*out=&m->iface;
    return w.stream_calls==w.stream_fail?ERR:0;
}
static void source_bmp(unsigned char *p,uint32_t payload) {
    memset(p,0,54+payload);p[0]='B';p[1]='M';put32(p+2,54+payload);put32(p+10,54);put32(p+14,40);put32(p+18,3);put32(p+22,2);p[26]=1;p[28]=24;put32(p+34,payload);put32(p+38,11811);put32(p+42,5905);
    for(uint32_t i=0;i<payload;i++)p[54+i]=(unsigned char)(i*13+7);
}
static void source_raw(unsigned char *p,uint32_t payload) {
    memset(p,0,80+payload);put32(p,0x57415257);put32(p+4,0x10000);put32(p+8,80);put32(p+12,300);put32(p+16,150);put32(p+20,3);put32(p+24,2);put32(p+28,123);put32(p+32,24);put32(p+36,3);put32(p+40,7);p[44]=p[45]=p[46]=8;put32(p+60,2);put32(p+64,999);put32(p+68,payload);
    for(uint32_t i=0;i<payload;i++)p[80+i]=(unsigned char)(i*13+7);
}
static uint32_t scan_source(unsigned char *p,const char *test) {
    if(!w.raw) {
        uint32_t colors=w.gray_depth?1u<<w.gray_depth:0;
        uint32_t offset=54+colors*4;
        source_bmp(p,w.payload+colors*4);
        put32(p+10,offset);put32(p+34,w.payload);
        put32(p+22,w.bottom?2:UINT32_MAX-1);
        if(w.gray_depth)p[28]=(unsigned char)w.gray_depth;
        put32(p+46,colors);
        for(uint32_t i=0;i<colors;i++) {
            unsigned char value=(unsigned char)((colors==2?i*255:i)^(w.photo?255:0));
            p[54+4*i]=p[55+4*i]=p[56+4*i]=value;p[57+4*i]=0;
        }
        for(uint32_t i=0;i<w.payload;i++)p[offset+i]=(unsigned char)(i*13+7);
        if(strstr(test,"invalid-palette"))p[55]^=1;
        if(strstr(test,"invalid-bmp-size"))put32(p+2,offset+w.payload+1);
        return offset+w.payload;
    }
    put32(p+28,12);put32(p+40,w.rgb?6:7);put32(p+60,w.bottom?2:1);put32(p+64,80);
    if(w.gray_depth) {
        put32(p+28,4);put32(p+32,w.gray_depth);put32(p+36,1);put32(p+40,2);
        put32(p+44,w.gray_depth);put32(p+56,w.photo);put32(p+68,8);
        if(strstr(test,"invalid-photo"))put32(p+56,2);
        if(strstr(test,"invalid-bits"))put32(p+44,4);
        return 88;
    }
    if(strstr(test,"invalid-stride"))put32(p+28,9);
    if(strstr(test,"invalid-offset"))put32(p+64,84);
    if(strstr(test,"invalid-order"))put32(p+60,0);
    if(strstr(test,"invalid-dpi"))put32(p+16,0);
    if(strstr(test,"invalid-gray")) {p[32]=8;p[36]=1;p[40]=2;}
    if(strstr(test,"invalid-tail")) {p[104]=42;return 105;}
    return strstr(test,"invalid-short")?103:104;
}
uint32_t GdipCreateBitmapFromStreamICM(struct imf_stream *p,void **out) {
    struct memory *m=(void *)p;w.decode++;assert(m->refs && m->size==54+(w.scan?24:w.payload) && (!w.raw || m->pos==0));
    assert(m->data[0]=='B' && m->data[1]=='M' && get32(m->data+18)==3);
    assert(get32(m->data+22)==(w.scan && !w.bottom?UINT32_MAX-1:2));
    if(w.scan) {
        assert(get32(m->data+2)==78 && get32(m->data+34)==24 && get32(m->data+38)==11811 && get32(m->data+42)==(w.raw?5906:5905));
        for(uint32_t i=0;i<24;i++) {
            uint32_t c=i%3,at=w.rgb && i%12<9?i+2-2*c:i;
            unsigned expected=i%12<9?(unsigned char)(at*13+7):0;
            if(w.gray_depth && i%12<9) {
                unsigned x=(i%12)/3,source_offset=(i/12)*4+(w.gray_depth==8?x:0);
                expected=source_offset*13+7;
                if(w.gray_depth==1)expected=255*((expected>>(7-x))&1u);
                if(w.photo)expected=255-expected;
            }
            assert(m->data[54+i]==expected);
        }
    } else if(w.raw) {
        assert(get32(m->data+2)==14 && get32(m->data+34)==w.payload);
        assert(get32(m->data+38)==(sizeof(void *)==4?11810u:11811u));
    }
    if(!w.scan)for(uint32_t i=0;i<w.payload;i++)assert(m->data[54+i]==(unsigned char)(i*13+7));
    gdif.accepted_input=p;return fixture_decode(p,out);
}
static uint32_t item_add(void *self) {return ++((struct item *)self)->refs;}
static uint32_t item_release(void *self) {struct item *p=self;assert(p->refs);return --p->refs;}
static uint32_t property_add(void *self) {return ++((struct property *)self)->refs;}
static uint32_t property_release(void *self) {struct property *p=self;assert(p->refs);return --p->refs;}
static int32_t query(void *self,const struct ifc_guid *iid,void **out) {
    assert((self==&w.root || self==&w.child) && same_guid(iid,&ifc_iid_properties) && !*out);
    if(!w.query_fail || w.query_dirty) {property_add(&w.properties);*out=&w.properties;}return w.query_fail?ERR:0;
}
static int32_t find_item(void *self,int32_t flags,const uint16_t *full,void **out) {assert(self==&w.root && !flags && full && full[0]==97 && !*out);*out=&w.child;item_add(*out);return 0;}
static int32_t item_category(void *self,struct ifc_guid *out) {assert(self==&w.root);*out=category_guid;return 0;}
static int32_t read_properties(void *self,uint32_t count,const struct ifw_spec *spec,struct ifc_variant *out) {
    assert(self==&w.properties && count==1 && spec->kind==1 && !out->type);unsigned id=spec->value.id;w.reads++;assert(w.reads<=32);w.property_ids[w.reads-1]=id;
    if(w.read_false)return 1;
    if(w.empty_dirty) {out->value.pointer=&w;return ERR;}
    if(w.reads==w.read_fail && !w.read_dirty)return ERR;
    out->type=3;
    switch(id) {
    case 0x101d:case 0x100a:
        if(w.wrong_type) {out->value.integer=5;break;}
        if(w.guid_null) {out->type=72;break;}
        out->type=72;out->value.pointer=malloc(16);assert(out->value.pointer);w.variants_allocated++;
        *(struct ifc_guid *)out->value.pointer=id==0x101d?category_guid:w.raw?ifc_format_raw:ifc_format_bmp;break;
    case 0x180a:out->value.integer=-321;break;case 0x180b:out->value.integer=654;break;
    case 0x180d:out->value.integer=(int32_t)w.rotation;break;
    case 0x1812:case 0x1813:out->value.integer=0;break;
    case 0x1805:out->value.integer=10;break;case 0x1806:out->value.integer=20;break;
    case 0x1807:out->value.integer=3;break;case 0x1808:out->value.integer=2;break;case 0x1008:out->value.integer=24;break;
    case 0x1817:case 0x1818:out->value.integer=1;break;case 0x1815:case 0x1816:out->value.integer=100;break;
    case 0x1002:case 0x1003:out->type=8;out->value.pointer=new_bstr(name);break;
    default:assert(0);
    }
    return w.reads==w.read_fail?ERR:0;
}
int32_t PropVariantClear(struct ifc_variant *p) {
    w.clears++;if(w.clears==w.clear_fail)return ERR;
    if(p->type==72) {if(p->value.pointer) {w.variants_freed++;free(p->value.pointer);}}
    else if(p->type==8)SysFreeString(p->value.pointer);
    else assert(p->type==3);
    memset(p,0,sizeof(*p));return 0;
}
static int32_t write_properties(void *self,uint32_t count,const struct ifw_spec *spec,const struct ifc_variant *p,uint32_t first) {
    assert(self==&w.properties && count==1 && spec->kind==1 && spec->value.id==0x11803 && p->type==3 && p->value.integer==1 && first==0x1002);w.apply++;return 0;
}
static const struct ifw_property_vtable property_vt={{NULL,property_add,property_release},read_properties,write_properties};
static const struct ifw_item_vtable item_vt={{query,item_add,item_release},{NULL,NULL,NULL},find_item,item_category};
static uint32_t callback_add(void *self) {return ++((struct callback *)self)->refs;}
static uint32_t callback_release(void *self) {struct callback *c=self;assert(c->refs);return --c->refs;}
static int32_t app_message(void *self,int32_t flags,struct ifc_params *p) {assert(self==&w.app_callback && !flags);w.messages++;w.notified=p->transferred;return 0;}
static int32_t app_next(void *self,int32_t flags,const uint16_t *short_name,const uint16_t *full,struct imf_stream **out) {
    assert(self==&w.app_callback && !flags && short_name[0]==97 && full[0]==97 && !*out);w.nexts++;
    if(w.preview && w.raw)assert(w.stream_calls==1 && w.streams[0].size==54+(w.scan?24:w.payload) && !w.streams[0].pos && w.input.pos==80+w.payload);
    if(!w.next_hr || w.next_dirty) {*out=&w.app.iface;mem_add(*out);}return w.next_hr;
}
static const struct ifc_callback_vtable callback_vt={{NULL,callback_add,callback_release},app_message,app_next};
static void finish_default(int blocked) {
    assert(w.callback->vt->unknown.release(w.callback)==1 && w.filter->vt->unknown.release(w.filter)==0);
    if(blocked)assert(DllCanUnloadNow()==1);
    else {
        assert(DllCanUnloadNow()==0 && !w.live && w.root.refs==1 && w.child.refs==1 && w.app_callback.refs==1 && w.app.refs==1 && w.properties.refs==1);
        assert(w.bstr_allocs==w.bstr_frees && w.variants_allocated==w.variants_freed);
        for(unsigned i=0;i<4;i++)assert(!w.streams[i].refs);
    }
}
int main(int argc,char **argv) {
    assert(argc==2);const char *test=argv[1];w.raw=strstr(test,"raw")!=NULL;w.preview=strstr(test,"preview")!=NULL;w.payload=!strcmp(test,"raw-multichunk")?200005:24;
    w.scan=strstr(test,"scan-raw") || strstr(test,"scan-bmp");w.rgb=strstr(test,"rgb")!=NULL;w.bottom=strstr(test,"bottom")!=NULL;
    w.gray_depth=strstr(test,"gray8")?8:strstr(test,"mono")?1:0;
    w.photo=strstr(test,"inverted")!=NULL;
    if(w.gray_depth)w.payload=8;
    w.rotation=w.scan && strstr(test,"rotate")?1:0;
    w.root=(struct item){{&item_vt},1};w.child=w.root;w.properties=(struct property){{&property_vt},1};w.app_callback=(struct callback){{&callback_vt},1};w.app=(struct memory){{&memory_vt},1,0,0,0,{0}};
    unsigned output_offset=strstr(test,"output-offset")?(w.raw?5:7):0;
    if(output_offset) {memset(w.app.data,0x5a,7);w.app.size=7;w.app.pos=5;}
    gdif.source_width=3;gdif.source_height=2;gdif.request=(struct imf_request){-321,654,0,0,0,0,0,0,0,64u*1024*1024};
    if(w.preview)gdif.request.rotation=(int32_t)w.rotation;
    assert(imf_tone(sizeof(void *)==4?IMF_X86:IMF_X64,-321,654,&gdif.expected)==0);
    if(!strncmp(test,"read-fail-",10))w.read_fail=(unsigned)strtoul(test+10,NULL,10);
    if(!strcmp(test,"read-dirty")) {w.read_fail=1;w.read_dirty=1;}
    if(!strcmp(test,"read-false"))w.read_false=1;
    if(!strcmp(test,"read-empty-dirty"))w.empty_dirty=1;
    if(!strcmp(test,"guid-null"))w.guid_null=1;
    if(!strcmp(test,"query-fail") || !strcmp(test,"query-dirty")) {w.query_fail=1;w.query_dirty=!strcmp(test,"query-dirty");}
    if(!strcmp(test,"clear-fail"))w.clear_fail=1;
    if(!strcmp(test,"wrong-type"))w.wrong_type=1;
    if(!strcmp(test,"preview-string-fail"))w.string_fail=1;
    if(!strcmp(test,"preview-clear-string-fail"))w.clear_fail=10;
    if(!strcmp(test,"preview-raw-next-fail") || !strcmp(test,"preview-raw-next-dirty")) {w.next_hr=ERR;w.next_dirty=!strcmp(test,"preview-raw-next-dirty");}
    if(!strcmp(test,"preview-raw-next-cancel"))w.next_hr=1;
    if(!strcmp(test,"preview-scan-bmp-next-skip"))w.next_hr=IFC_SKIP_ITEM;
    if(!strncmp(test,"raw-new-fail-",13))w.stream_fail=(unsigned)strtoul(test+13,NULL,10);
    if(!strncmp(test,"raw-new-dirty-",14)) {w.stream_fail=(unsigned)strtoul(test+14,NULL,10);w.stream_dirty=1;}
    if(!strncmp(test,"raw-heap-fail-",14))w.heap_fail=(unsigned)strtoul(test+14,NULL,10);
    if(!strcmp(test,"raw-free-fail"))w.heap_free_fail=1;
    if(!strcmp(test,"raw-cache-read-fail"))w.cache_read_fail=1;
    if(!strcmp(test,"raw-temp-write-fail"))w.tail_fail=1;
    if(!strcmp(test,"raw-output-fail"))w.write_fail=1;
    if(!strcmp(test,"raw-output-tail-fail"))w.write_fail=2;
    if(!strcmp(test,"raw-output-short"))w.short_write=1;
    if(!strcmp(test,"raw-output-over"))w.over_write=1;
    int blocked=w.read_dirty||w.query_dirty||w.clear_fail||w.stream_dirty||w.heap_free_fail||w.empty_dirty||w.next_dirty;
    assert(DllCanUnloadNow()==0 && DllRegisterServer()==0 && DllUnregisterServer()==0);
    struct ifc_factory *factory=NULL;assert(DllGetClassObject(w.scan?&ifc_scan_clsid:&ifc_clsid,&ifc_iid_factory,(void **)&factory)==0 && factory);
    int32_t hr=factory->vt->create(factory,NULL,&ifc_iid_filter,(void **)&w.filter);assert(factory->vt->unknown.release(factory)==1);
    if(w.heap_fail==1) {assert(hr==IMF_NOMEM && !w.filter && DllCanUnloadNow()==0);goto done;}
    assert(hr==0 && w.filter->vt->unknown.query(w.filter,&ifc_iid_callback,(void **)&w.callback)==0);
    assert(w.filter->vt->initialize(w.filter,&w.root,&w.app_callback.iface)==0 && w.filter->vt->apply(w.filter,&w.properties)==0 && w.apply==1);
    if(w.preview) {
        w.input=(struct memory){{&memory_vt},1,99,0,w.payload+(w.raw?80:54),{0}};
        if(w.raw)source_raw(w.input.data,w.payload);else source_bmp(w.input.data,w.payload);
        if(w.scan)w.input.size=scan_source(w.input.data,test);
        if(!strcmp(test,"preview-raw-invalid"))w.input.data[44]=7;
        struct ifc_rect extent={10,20,13,22};hr=w.filter->vt->preview(w.filter,0,&w.child,extent,&w.input.iface);
        if(!strcmp(test,"preview-raw-invalid"))assert(!w.nexts && !w.decode && w.app.refs==1 && !w.app_writes);
        if(w.scan && strstr(test,"invalid"))assert(!w.nexts && !w.decode && !w.app_writes);
    } else {
        struct imf_stream *cache=NULL;hr=w.callback->vt->next(w.callback,0,name,name,&cache);
        if(hr>=0) {
            unsigned char source[210080];if(w.raw)source_raw(source,w.payload);else source_bmp(source,w.payload);
            if(!strcmp(test,"raw-invalid"))source[44]=7;
            if(!strcmp(test,"raw-dimension-overflow"))put32(source+20,0x80000000u);
            if(!strcmp(test,"raw-dpi-overflow"))put32(source+12,UINT32_MAX);
            uint32_t bytes=w.scan?scan_source(source,test):w.payload+(w.raw?80:54);
            uint32_t actual=0;assert(cache->vt->write(cache,source,bytes,&actual)==0 && actual==bytes);
            struct ifc_params progress={1,50,1234,0};assert(w.callback->vt->message(w.callback,0,&progress)==0 && !progress.transferred);
            progress.message=2;hr=w.callback->vt->message(w.callback,0,&progress);assert(progress.transferred==w.notified);cache->vt->release(cache);
            unsigned decodes=w.decode;assert(w.callback->vt->message(w.callback,0,&progress)==0 && w.decode==decodes);
        } else assert(!cache);
    }
    if(w.next_hr>0)assert(hr==w.next_hr && w.nexts==1 && !w.decode && !w.app_writes && !w.app.size);
    else if(strstr(test,"fail") || strstr(test,"dirty") || strstr(test,"short") || strstr(test,"over") || strstr(test,"invalid") || !strcmp(test,"wrong-type") || w.read_false || w.guid_null)assert(hr<0);
    else {
        unsigned pixels=w.gray_depth?(w.preview && w.rotation?12:8):24;
        unsigned colors=w.scan && !w.raw && w.gray_depth?1u<<w.gray_depth:0;
        unsigned header=w.raw?80u:54u+4*colors;
        assert(hr==0 && w.decode==1 && w.app.size==output_offset+header+pixels);
        for(unsigned i=0;i<output_offset;i++)assert(w.app.data[i]==0x5a);
        unsigned char *p=w.app.data+output_offset;
        if(w.scan && !w.raw) {
            int rotate=w.preview && w.rotation;
            uint32_t width=rotate?2:3,height=rotate?3:2,stride=pixels/height;
            assert(p[0]=='B' && p[1]=='M' && get32(p+2)==header+pixels && !get32(p+6));
            assert(get32(p+10)==header && get32(p+14)==40 && get32(p+18)==width);
            assert(get32(p+22)==(w.bottom?height:0u-height) && p[26]==1 && p[28]==(w.gray_depth?w.gray_depth:24));
            assert(get32(p+34)==pixels && get32(p+38)==(rotate?5905u:11811u) && get32(p+42)==(rotate?11811u:5905u));
            assert(get32(p+46)==colors && !get32(p+50));
            for(uint32_t i=0;i<colors;i++) {
                unsigned value=(colors==2?i*255:i)^(w.photo?255:0);
                assert(p[54+4*i]==value && p[55+4*i]==value && p[56+4*i]==value && !p[57+4*i]);
            }
            for(uint32_t y=0;y<height;y++) {
                const unsigned char *row=p+header+y*stride;
                unsigned used=(width*p[28]+7)/8;
                if(w.gray_depth==1)assert(row[0]==(w.photo?(width==3?224:192):0));
                else for(uint32_t x=0;x<width;x++) {
                    if(w.gray_depth==8)assert(row[x]==(w.photo?252-x:x+3));
                    else {
                        unsigned source_y=w.bottom?height-1-y:y;
                        assert(row[x*3]==x+3 && row[x*3+1]==source_y+7 && row[x*3+2]==x+source_y+11);
                    }
                }
                for(uint32_t x=used;x<stride;x++)assert(!row[x]);
            }
        } else if(w.gray_depth) {
            int rotate=w.preview && w.rotation;
            uint32_t width=rotate?2:3,height=rotate?3:2;
            assert(get32(p)==0x57415257 && get32(p+12)==(rotate?150u:300u) && get32(p+16)==(rotate?300u:150u));
            assert(get32(p+20)==width && get32(p+24)==height && get32(p+28)==4 && get32(p+32)==w.gray_depth);
            assert(get32(p+36)==1 && get32(p+40)==2 && get32(p+44)==w.gray_depth && get32(p+56)==w.photo);
            assert(get32(p+60)==(w.bottom?2u:1u) && get32(p+64)==80 && get32(p+68)==pixels);
            for(uint32_t y=0;y<height;y++) {
                const unsigned char *row=p+80+y*4;
                if(w.gray_depth==8) {
                    for(uint32_t x=0;x<width;x++)assert(row[x]==(w.photo?252-x:x+3));
                    for(uint32_t x=width;x<4;x++)assert(row[x]==0);
                } else {
                    assert(row[0]==(w.photo?(width==3?224:192):0));
                    assert(!row[1] && !row[2] && !row[3]);
                }
            }
        } else if(w.scan) {
            int rotate=w.preview && w.rotation;
            uint32_t width=rotate?2:3,height=rotate?3:2,stride=rotate?8:12;
            assert(get32(p)==0x57415257 && get32(p+12)==(rotate?150u:300u) && get32(p+16)==(rotate?300u:150u));
            assert(get32(p+20)==width && get32(p+24)==height && get32(p+28)==stride && get32(p+40)==(w.rgb?6u:7u));
            assert(get32(p+56)==0 && get32(p+60)==(w.bottom?2u:1u) && get32(p+64)==80 && get32(p+68)==24);
            for(uint32_t y=0;y<height;y++) {
                uint32_t source_y=w.bottom?height-1-y:y;
                const unsigned char *row=p+80+y*stride;
                for(uint32_t x=0;x<width;x++) {
                    assert(row[x*3]==(w.rgb?x+source_y+11:x+3));
                    assert(row[x*3+1]==source_y+7);
                    assert(row[x*3+2]==(w.rgb?x+3:x+source_y+11));
                }
                for(uint32_t x=width*3;x<stride;x++)assert(row[x]==0);
            }
        } else {
            if(w.raw)assert(get32(p)==0x57415257 && get32(p+28)==9 && get32(p+40)==6 && get32(p+56)==24 && get32(p+68)==24 && !get32(p+12) && !get32(p+16));
            else assert(p[0]=='B' && p[1]=='M' && get32(p+2)==78);
            static const unsigned char pixels[]={3,8,12,4,8,13,5,8,14,0xe7,0xe7,0xe7,3,7,11,4,7,12,5,7,13,0xe7,0xe7,0xe7};
            assert(!memcmp(p+(w.raw?80:54),pixels,sizeof(pixels)));
        }
    }
    if(w.write_fail==2)assert(w.notified==80);
    if(w.short_write)assert(w.notified==79);
    finish_default(blocked);
done:
    printf("%s default image filter passed; synthetic Windows/GDI/WIA only\n",test);return 0;
}
