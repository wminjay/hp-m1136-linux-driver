/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_acquire_win32.h"
#include "image_filter_win32.h"

WA_IMPORT int32_t WA_CALL CreateStreamOnHGlobal(void *,int32_t,struct imf_stream **);
WA_IMPORT void *WA_CALL CreateFileW(const uint16_t *,uint32_t,uint32_t,void *,uint32_t,uint32_t,void *);
WA_IMPORT void *WA_CALL CreateEventW(void *,int32_t,int32_t,const uint16_t *);
WA_IMPORT int32_t WA_CALL CloseHandle(void *);
WA_IMPORT uint32_t WA_CALL GetLastError(void);
WA_IMPORT int32_t WA_CALL SetEvent(void *);
WA_IMPORT uint32_t WA_CALL WaitForSingleObject(void *,uint32_t);

enum callback_case { SKIP, CANCEL, BMP, RAW, RAW_MONO, RAW_GRAY };
static const uint16_t ready_name[]=u"Local\\M1136-WinPE-Scan-Ready";
static const uint16_t resume_name[]=u"Local\\M1136-WinPE-Scan-Resume";
static const uint16_t done_name[]=u"Local\\M1136-WinPE-Scan-Done";
static void *ready_event,*resume_event;
static uint32_t contention_wait;
static struct {
    struct imf_stream *stream;
    uint32_t refs,calls,percent,bytes,depth,datatype,item_depth;
    enum callback_case test;
} probe;
static unsigned item;

static int32_t WA_CALL category(void *context,uint32_t id,struct wa_guid *out,
                                struct wa_property_context *previous,int32_t required)
{
    if(context!=&item || id!=0x101d || previous || required!=1)return WA_INVALIDARG;
    *out=wa_category_flatbed;
    return 0;
}

static int32_t WA_CALL properties(void *context,uint32_t count,const struct wa_propspec *specs,
                                  struct wa_variant *values,struct wa_variant *previous)
{
    static const uint32_t ids[]={0x1803,0x1804,0x1805,0x1806,0x1807,0x1808,0x1007,0x180a,0x180b};
    const int32_t expected[]={150,150,0,0,3,2,(int32_t)probe.datatype,0,0};
    if(context!=&item || count!=sizeof(ids)/sizeof(*ids) || previous)return WA_INVALIDARG;
    for(unsigned i=0;i<count;i++) {
        if(specs[i].kind!=1 || specs[i].value.id!=ids[i] || values[i].type!=3)return WA_INVALIDARG;
        values[i].value.integer=expected[i];
    }
    return 0;
}

static int32_t WA_CALL read_long(void *context,uint32_t id,int32_t *out,
                                struct wa_property_context *previous,int32_t required)
{
    if(context!=&item || previous || required!=1)return WA_INVALIDARG;
    if(id==0x180d)*out=0;
    else if(id==0x1008 && probe.datatype==2)*out=(int32_t)probe.item_depth;
    else if(id==0x180f && probe.item_depth==1)*out=128;
    else return WA_INVALIDARG;
    return 0;
}

static int32_t WA_CALL depth(void *context,uint32_t id,int32_t value)
{
    if(context!=&item || id!=0x1008 || value!=24)return WA_INVALIDARG;
    probe.depth=(uint32_t)value;
    return 0;
}

static int32_t WA_CALL name(void *context,uint32_t id,uint16_t **out,
                            struct wa_property_context *previous,int32_t required)
{
    if(context!=&item || (id!=0x1002 && id!=0x1003) || *out || previous || required!=1)
        return WA_INVALIDARG;
    *out=SysAllocString(id==0x1002?u"Flatbed":u"Fixture\\Flatbed");
    return *out?0:WA_OUTOFMEMORY;
}

/* This executable substitutes only the unavailable WIA service property API. */
#ifdef _M_IX86
#define WIA_IMPORT(name, bytes) __asm__("__imp__" #name "@" #bytes)
#else
#define WIA_IMPORT(name, bytes) __asm__("__imp_" #name)
#endif
int32_t (WA_CALL *const category_import)(void *,uint32_t,struct wa_guid *,struct wa_property_context *,int32_t)
    WIA_IMPORT(wiasReadPropGuid,20)=category;
int32_t (WA_CALL *const properties_import)(void *,uint32_t,const struct wa_propspec *,struct wa_variant *,struct wa_variant *)
    WIA_IMPORT(wiasReadMultiple,20)=properties;
int32_t (WA_CALL *const read_long_import)(void *,uint32_t,int32_t *,struct wa_property_context *,int32_t)
    WIA_IMPORT(wiasReadPropLong,20)=read_long;
int32_t (WA_CALL *const depth_import)(void *,uint32_t,int32_t) WIA_IMPORT(wiasWritePropLong,12)=depth;
int32_t (WA_CALL *const name_import)(void *,uint32_t,uint16_t **,struct wa_property_context *,int32_t)
    WIA_IMPORT(wiasReadPropStr,20)=name;

static int text_equal(const uint16_t *a,const uint16_t *b)
{
    if(!a)return 0;
    while(*a && *a==*b) {a++;b++;}
    return *a==*b;
}

static uint32_t WA_CALL callback_add(void *self)
{
    (void)self;
    return ++probe.refs;
}

static uint32_t WA_CALL callback_release(void *self)
{
    (void)self;
    return --probe.refs;
}

static int32_t WA_CALL callback_query(void *self,const struct wa_guid *id,void **out)
{
    if(!wa_guid_equal(id,&wq_callback_iid) || *out)return WA_INVALIDARG;
    callback_add(self);
    *out=self;
    return 0;
}

static int32_t WA_CALL next(void *self,int32_t flags,const uint16_t *leaf,const uint16_t *full,void **out)
{
    (void)self;
    if(flags || !text_equal(leaf,u"Flatbed") || !text_equal(full,u"Fixture\\Flatbed") || *out)
        return WA_INVALIDARG;
    if(probe.test==SKIP)return (int32_t)0x00210009u; /* WIA_STATUS_SKIP_ITEM */
    probe.stream->vt->add_ref(probe.stream);
    *out=probe.stream;
    return 0;
}

static int32_t WA_CALL progress(void *self,int32_t flags,const struct wq_params *status)
{
    (void)self;
    if(flags || status->message!=1 || status->percent<(int32_t)probe.percent ||
       status->percent>100 || status->error || status->transferred<probe.bytes ||
       status->transferred>104)return WA_INVALIDARG;
    probe.calls++;
    probe.percent=(uint32_t)status->percent;
    probe.bytes=(uint32_t)status->transferred;
    if(probe.test==CANCEL && probe.calls==2) {
        if(ready_event)
            contention_wait=SetEvent(ready_event)?WaitForSingleObject(resume_event,30000):GetLastError();
        return 1; /* S_FALSE */
    }
    return 0;
}

static const struct wq_callback_vtable callback_vt={{callback_query,callback_add,callback_release},next,progress};
static struct wq_callback callback={&callback_vt};

static uint32_t le32(const unsigned char *p)
{
    return p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}

static int stream_matches(int raw,uint32_t row_width,uint32_t expected_bytes)
{
    static const unsigned char bmp_pixels[]={71,41,11,81,51,21,91,61,31,0,0,0,70,40,10,80,50,20,90,60,30,0,0,0};
    static const unsigned char raw_pixels[]={10,40,70,20,50,80,30,60,90,0,0,0,11,41,71,21,51,81,31,61,91,0,0,0};
    static const unsigned char gray_pixels[]={0,127,128,0,255,200,15,0};
    static const unsigned char mono_pixels[]={0x20,0,0,0,0xc0,0,0,0};
    unsigned char pixels[105];
    struct imf_stream *stream=probe.stream;
    uint32_t bytes=0;
    if(stream->vt->seek(stream,0,0,NULL) || stream->vt->read(stream,pixels,sizeof(pixels),&bytes)<0 ||
       bytes!=expected_bytes)return 0;
    if(raw) {
        if(le32(pixels)!=0x57415257 || le32(pixels+4)!=0x10000 || le32(pixels+8)!=80 ||
           le32(pixels+12)!=150 || le32(pixels+16)!=150 || le32(pixels+20)!=3 ||
           le32(pixels+24)!=2 || le32(pixels+28)!=row_width || le32(pixels+32)!=probe.item_depth ||
           le32(pixels+36)!=(probe.datatype==2?1u:3u) || le32(pixels+40)!=probe.datatype ||
           pixels[44]!=(probe.datatype==2?probe.item_depth:8u) || le32(pixels+68)!=row_width*2)return 0;
    } else if(pixels[0]!='B' || pixels[1]!='M' || le32(pixels+2)!=78 ||
              le32(pixels+10)!=54 || le32(pixels+14)!=40 || le32(pixels+18)!=3 ||
              le32(pixels+22)!=2 || le32(pixels+26)!=0x180001 || le32(pixels+34)!=24 ||
              le32(pixels+38)!=5906 || le32(pixels+42)!=5906)return 0;
    const unsigned char *expected=raw?raw_pixels:bmp_pixels;
    if(probe.datatype==2)expected=probe.item_depth==1?mono_pixels:gray_pixels;
    for(unsigned i=0;i<row_width*2;i++)
        if(pixels[(raw?80:54)+i]!=expected[i])return 0;
    return 1;
}

static int stream_empty(void)
{
    unsigned char byte=0xa5;
    uint32_t bytes=1;
    uint64_t end=UINT64_MAX;
    struct imf_stream *stream=probe.stream;
    return !stream->vt->seek(stream,0,2,&end) && !end &&
           stream->vt->read(stream,&byte,1,&bytes)>=0 && !bytes && byte==0xa5;
}

static uint32_t scan(const uint16_t *path,void (*report)(const char *,uint32_t))
{
    static struct wh_state hardware;
    static struct wq_state state;
    hardware.file=CreateFileW(path,0xc0000000u,1,NULL,3,0x40000000u,NULL);
    if((intptr_t)hardware.file==-1)return GetLastError();
    hardware.events[0]=CreateEventW(NULL,1,0,NULL);
    if(!hardware.events[0]) {
        uint32_t error=GetLastError();
        CloseHandle(hardware.file);
        return error;
    }
    hardware.ready=1;
    wq_win32_configure(&state);
    uint32_t status=0;
    static const char *const result_labels[]={
        "WIA skip result ","WIA cancel result ","WIA BMP acquisition result ","WIA RAW acquisition result ",
        "WIA RAW line art result ","WIA RAW grayscale result "
    };
    for(unsigned step=SKIP;step<=RAW_GRAY && !status;step++) {
        int raw=step>=RAW,gray=step>=RAW_MONO;
        probe.test=(enum callback_case)step;
        probe.refs=1;
        probe.calls=probe.percent=probe.bytes=probe.depth=0;
        probe.datatype=gray?2:raw?6:3;
        probe.item_depth=gray?(step==RAW_MONO?1:8):24;
        uint32_t row_width=gray?4:12,expected_bytes=(raw?80:54)+row_width*2;
        int32_t hr=CreateStreamOnHGlobal(NULL,1,&probe.stream);
        if(hr) {status=(uint32_t)hr;break;}
        struct wq_transfer transfer={.size=sizeof(transfer),.depth=step==RAW_GRAY?1:8,
            .format=raw?wa_format_raw:wa_format_bmp,.tymed=2,.callback=&callback};
        int32_t error=1;
        hr=wq_acquire(&state,&hardware,&item,2,&transfer,&error);
        report(result_labels[step],(uint32_t)hr);
        report("WIA callback progress calls ",probe.calls);
        report("WIA callback progress percent ",probe.percent);
        report("WIA stream bytes ",probe.bytes);
        if(state.blocked || hardware.blocked || hardware.acquiring || state.work)
            return (uint32_t)WA_UNEXPECTED;
        if(error || probe.refs!=1 || probe.depth!=(gray?0u:24u))status=13;
        else if(step==SKIP || step==CANCEL) {
            unsigned cancelled=step==CANCEL;
            int empty=stream_empty();
            report("WIA output stream empty ",empty);
            if(hr!=(int32_t)cancelled || probe.calls!=(cancelled?2u:0u) || probe.percent ||
               probe.bytes || transfer.item_size || !empty)status=13;
        } else if(hr || !probe.calls || probe.percent!=100 || probe.bytes!=expected_bytes ||
                  transfer.width!=3 || transfer.lines!=2 || transfer.depth!=(int32_t)probe.item_depth || transfer.xres!=150 ||
                  transfer.yres!=150 || transfer.row_bytes!=(int32_t)row_width || transfer.item_size!=(int32_t)probe.bytes ||
                  !stream_matches(raw,row_width,expected_bytes))status=hr?(uint32_t)hr:13;
        if(probe.stream->vt->release(probe.stream) && !status)status=13;
        probe.stream=NULL;
    }
    if(wq_close(&state) && !status)status=13;
    if(!CloseHandle(hardware.events[0]) && !status)status=GetLastError();
    if(!CloseHandle(hardware.file) && !status)status=GetLastError();
    return status;
}

uint32_t exercise_wia_usb(const uint16_t *path,void (*report)(const char *,uint32_t),int owner)
{
    if(!owner)return scan(path,report);
    ready_event=CreateEventW(NULL,1,0,ready_name);
    resume_event=CreateEventW(NULL,1,0,resume_name);
    void *done=CreateEventW(NULL,1,0,done_name);
    uint32_t result=13;
    if(ready_event && resume_event && done) {
        contention_wait=13;
        result=scan(path,report);
        report("WIA contention release wait ",contention_wait);
        if(!result)result=contention_wait;
        if(!SetEvent(done) && !result)result=GetLastError();
    }
    if(ready_event)CloseHandle(ready_event);
    if(resume_event)CloseHandle(resume_event);
    if(done)CloseHandle(done);
    return result;
}

uint32_t exercise_wia_contention(const uint16_t *path,void (*report)(const char *,uint32_t),int release)
{
    if(release) {
        void *resume=CreateEventW(NULL,1,0,resume_name),*done=CreateEventW(NULL,1,0,done_name);
        uint32_t result=resume && done && SetEvent(resume)?WaitForSingleObject(done,15000):13;
        if(resume)CloseHandle(resume);
        if(done)CloseHandle(done);
        report("WIA owner completion wait ",result);
        return result;
    }
    void *ready=CreateEventW(NULL,1,0,ready_name);
    if(!ready)return GetLastError();
    uint32_t result=WaitForSingleObject(ready,10000);
    CloseHandle(ready);
    if(result)return result;
    void *file=CreateFileW(path,0xc0000000u,1,NULL,3,0x40000000u,NULL);
    result=(intptr_t)file==-1?GetLastError():0;
    if(!result)CloseHandle(file);
    report("Competing USBSCAN open error ",result);
    return result==0 || result==32?0:13;
}
