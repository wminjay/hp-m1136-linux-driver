/* SPDX-License-Identifier: GPL-2.0-or-later. Native ABI and synthetic RAW images. */
#include "image_filter_com_win32.h"
#include "image_filter_api.h"
__declspec(dllimport) void *IMF_CALL LoadLibraryW(const uint16_t *);
__declspec(dllimport) void *IMF_CALL GetProcAddress(void *,const char *);
__declspec(dllimport) int IMF_CALL FreeLibrary(void *);
__declspec(dllimport) void IMF_CALL ExitProcess(uint32_t);
__declspec(dllimport) void *IMF_CALL GetStdHandle(uint32_t);
__declspec(dllimport) int IMF_CALL WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
typedef int32_t (IMF_CALL *get_entry)(const struct ifc_guid *,const struct ifc_guid *,void **);
typedef int32_t (IMF_CALL *empty_entry)(void);
static const struct ifc_guid clsid={0xae169625,0x6478,0x4a84,{0xa4,0x25,0x71,0x52,0x16,0x09,0xec,0x5b}};
static const struct ifc_guid scan_clsid={0x0820fcb8,0x4b73,0x4d18,{0xb7,0x3c,0xc6,0x2f,0x6b,0x54,0x10,0xec}};
static const struct ifc_guid factory_iid={1,0,0,{0xc0,0,0,0,0,0,0,0x46}};
static const struct ifc_guid filter_iid={0xa8a79ffa,0x450b,0x41f1,{0x8f,0x87,0x84,0x9c,0xcd,0x94,0xeb,0xf6}};
static const struct ifc_guid callback_iid={0x27d4eaaf,0x28a6,0x4ca5,{0x9a,0xab,0xe6,0x78,0x16,0x8b,0x95,0x27}};
static const struct ifc_guid unknown_iid={0,0,0,{0xc0,0,0,0,0,0,0,0x46}};
const struct ifc_guid ifc_format_raw={0x6f120719,0xf1a8,0x4e07,{0x9a,0xde,0x9b,0x64,0xc6,0x3a,0x3d,0xcc}};

static void clear(void *value,size_t n) {
    unsigned char *bytes=value;
    for(size_t i=0;i<n;i++)bytes[i]=0;
}
static void put32(unsigned char *p,uint32_t n) {
    for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(n>>(8*i));
}
static void log_text(const char *message) {
    uint32_t n=0,done=0;while(message[n])n++;
    if(!WriteFile(GetStdHandle((uint32_t)-11),message,n,&done,NULL) || done!=n)ExitProcess(4);
}
static void *allocate(void *context,uint32_t bytes) {return HeapAlloc(context,0,bytes);}
static int deallocate(void *context,void *memory) {return !HeapFree(context,0,memory);}
static int32_t stream_new(void *context,struct imf_stream **out) {
    (void)context;return CreateStreamOnHGlobal(NULL,1,out);
}
static int raw_pixels(unsigned datatype,unsigned line_order) {
    unsigned char source[104],output[105];
    clear(source,sizeof(source));
    put32(source,0x57415257);put32(source+4,0x10000);put32(source+8,80);put32(source+12,300);put32(source+16,150);
    put32(source+20,3);put32(source+24,2);put32(source+28,12);put32(source+32,24);put32(source+36,3);
    put32(source+40,datatype);put32(source+44,0x00080808);put32(source+60,line_order);
    put32(source+64,80);put32(source+68,24);
    for(unsigned y=0;y<2;y++)for(unsigned x=0;x<9;x++)source[80+y*12+x]=(unsigned char)(31+y*23+x*9);
    /* The bridge clears the unused bytes of each output scan line. */
    for(unsigned y=0;y<2;y++)source[80+y*12+9]=0xb7;
    struct ifc_services services={.context=GetProcessHeap(),.max_bytes=256,.allocate=allocate,
        .deallocate=deallocate,.new_stream=stream_new,.scan_raw=1};
    struct ifc_job job;clear(&job,sizeof(job));
    struct imf_request request={.max_output_bytes=256};
    struct imf_stream *in=NULL,*out=NULL;
    uint32_t count=0;
    int32_t hr=stream_new(NULL,&in);
    if(hr==0)hr=stream_new(NULL,&out);
    if(hr==0)hr=in->vt->write(in,source,sizeof(source),&count);
    if(hr==0 && count!=sizeof(source))hr=IMF_UNEXPECTED;
    if(hr==0)hr=ifc_process_job(&services,&job,&request,&ifc_format_raw,in,out);
    if(hr==0)hr=out->vt->seek(out,0,0,NULL);
    if(hr==0) {hr=out->vt->read(out,output,sizeof(output),&count);if(hr==1)hr=0;}
    if(in)in->vt->release(in);
    if(out)out->vt->release(out);
    if(hr || job.blocked || job.written!=sizeof(source) || count!=sizeof(source))return 0;
    for(unsigned i=0;i<sizeof(source);i++) {
        unsigned expected=(i>=80 && (i-80)%12>=9)?0:source[i];
        if(output[i]!=expected)return 0;
    }
    return 1;
}
void ifw_probe_main(void) {
    void *module=LoadLibraryW(L"m1136_image_filter_partial.dll");if(!module) {ExitProcess(2);return;}
    get_entry get=(get_entry)GetProcAddress(module,"DllGetClassObject");empty_entry unload=(empty_entry)GetProcAddress(module,"DllCanUnloadNow");
    empty_entry reg=(empty_entry)GetProcAddress(module,"DllRegisterServer"),unreg=(empty_entry)GetProcAddress(module,"DllUnregisterServer");
    int pass=get && unload && reg && unreg;struct ifc_factory *factory=NULL;struct ifc_filter *filter=NULL;struct ifc_callback *callback=NULL;void *identity=NULL;
    if(pass) {
        pass=unload()==0 && reg()==0 && unreg()==0;
        pass=pass && get(&unknown_iid,&factory_iid,&identity)==IFC_NOCLASS && !identity;
        pass=pass && get(&clsid,&factory_iid,(void **)&factory)==0 && factory && unload()==1;
        if(factory) {
            pass=pass && factory->vt->create(factory,NULL,&filter_iid,(void **)&filter)==0 && filter;
            if(filter) {
                struct ifc_rect extent={0,0,3,2};pass=pass && filter->vt->initialize(filter,NULL,NULL)==IMF_INVALIDARG;
                pass=pass && filter->vt->set_callback(filter,NULL)==0 && filter->vt->apply(filter,NULL)==IMF_INVALIDARG;
                pass=pass && filter->vt->preview(filter,0,NULL,extent,NULL)==IMF_INVALIDARG;
                pass=pass && filter->vt->unknown.query(filter,&callback_iid,(void **)&callback)==0 && callback;
                if(callback) {
                    pass=pass && callback->vt->unknown.query(callback,&unknown_iid,&identity)==0 && identity==filter;
                    if(identity)pass=filter->vt->unknown.release(identity)==2 && pass;
                    pass=callback->vt->unknown.release(callback)==1 && pass;
                }
                pass=filter->vt->unknown.release(filter)==0 && pass;
            }
            pass=factory->vt->unknown.release(factory)==1 && pass;
        }
        pass=pass && unload()==0;
    }
    if(pass) {
        factory=NULL;
        pass=get(&scan_clsid,&factory_iid,(void **)&factory)==0 && factory && unload()==1;
        if(factory)pass=factory->vt->unknown.release(factory)==1 && pass;
        pass=pass && unload()==0;
    }
    if(!FreeLibrary(module)) {ExitProcess(3);return;}
    if(!pass) {ExitProcess(1);return;}
    log_text("PASS default and scan filter COM classes\r\n");
    int rgb=raw_pixels(6,1),bgr=raw_pixels(7,2);
    log_text(rgb?"PASS RGB RAW top-down, 300x150 DPI\r\n":"FAIL RGB RAW top-down, 300x150 DPI\r\n");
    log_text(bgr?"PASS BGR RAW bottom-up, 300x150 DPI\r\n":"FAIL BGR RAW bottom-up, 300x150 DPI\r\n");
    ExitProcess(rgb && bgr?0:5);
}
