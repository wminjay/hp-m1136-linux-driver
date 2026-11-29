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
const struct ifc_guid ifc_format_bmp={0xb96b3cab,0x0728,0x11d3,{0x9d,0x7b,0,0,0xf8,0x1e,0xf3,0x2e}};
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
static unsigned gray_sample(unsigned depth,unsigned x,unsigned y) {
    return depth==1?255u*((x+2*y)%3==0):31+y*23+x*25;
}
static int scan_pixels(int raw,unsigned datatype,unsigned line_order,unsigned depth,unsigned photo,int brightness) {
    unsigned char source[1102],output[1103];
    unsigned width=depth==24?3:9;
    unsigned stride=((width*depth+31)/32)*4;
    unsigned colors=!raw && depth<24?1u<<depth:0;
    unsigned offset=raw?80:54+4*colors,used=(width*depth+7)/8,size=offset+2*stride;
    clear(source,sizeof(source));
    if(raw) {
        put32(source,0x57415257);put32(source+4,0x10000);put32(source+8,80);
        put32(source+12,300);put32(source+16,150);
        put32(source+20,width);put32(source+24,2);put32(source+28,stride);put32(source+32,depth);
        put32(source+36,depth==24?3:1);put32(source+40,datatype);
        put32(source+44,depth==24?0x00080808:depth);put32(source+56,photo);
        put32(source+60,line_order);put32(source+64,80);put32(source+68,2*stride);
    } else {
        source[0]='B';source[1]='M';put32(source+2,size);put32(source+10,offset);put32(source+14,40);
        put32(source+18,width);put32(source+22,line_order==1?0u-2:2);
        source[26]=1;source[28]=(unsigned char)depth;put32(source+34,2*stride);
        put32(source+38,11811);put32(source+42,5905);put32(source+46,colors);
        for(unsigned i=0;i<colors;i++)
            source[54+i*4]=source[55+i*4]=source[56+i*4]=(unsigned char)((depth==1?i*255:i)^(photo?255:0));
    }
    for(unsigned y=0;y<2;y++) {
        unsigned char *row=source+offset+y*stride;
        if(depth==24)for(unsigned x=0;x<9;x++)row[x]=(unsigned char)(31+y*23+x*9);
        if(depth==8)for(unsigned x=0;x<width;x++)row[x]=(unsigned char)(gray_sample(8,x,y)^(photo?255:0));
        if(depth==1) {
            for(unsigned x=0;x<width;x++)row[x/8]|=(unsigned char)(((gray_sample(1,x,y)!=0)^photo)<<(7-x%8));
            row[1]|=0x7f;
        }
        row[used]=0xb7;
    }
    struct ifc_services services={.context=GetProcessHeap(),.max_bytes=size,.allocate=allocate,
        .deallocate=deallocate,.new_stream=stream_new,.scan_formats=1};
    struct ifc_job job;clear(&job,sizeof(job));
    struct imf_request request={.brightness=brightness,.max_output_bytes=size};
    struct imf_stream *in=NULL,*out=NULL;
    uint32_t count=0;
    int32_t hr=stream_new(NULL,&in);
    if(hr==0)hr=stream_new(NULL,&out);
    if(hr==0)hr=in->vt->write(in,source,size,&count);
    if(hr==0 && count!=size)hr=IMF_UNEXPECTED;
    if(hr==0)hr=ifc_process_job(&services,&job,&request,raw?&ifc_format_raw:&ifc_format_bmp,in,out);
    if(hr==0)hr=out->vt->seek(out,0,0,NULL);
    if(hr==0) {hr=out->vt->read(out,output,sizeof(output),&count);if(hr==1)hr=0;}
    if(in)in->vt->release(in);
    if(out)out->vt->release(out);
    if(hr || job.blocked || job.written!=size || count!=size)return 0;
    for(unsigned i=0;i<offset;i++)if(output[i]!=source[i])return 0;
    for(unsigned y=0;y<2;y++) {
        unsigned char *row=output+offset+y*stride;
        for(unsigned x=0;x<used;x++) {
            unsigned expected=source[offset+y*stride+x];
            if(depth==1 && x==1)expected&=0x80;
            if(depth==8 && brightness) {
                unsigned lit=gray_sample(8,x,y)+64;
                expected=(lit>255?255:lit)^(photo?255:0);
            }
            if(row[x]!=expected)return 0;
        }
        for(unsigned x=used;x<stride;x++)if(row[x])return 0;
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
    int rgb=scan_pixels(1,6,1,24,0,0),bgr=scan_pixels(1,7,2,24,0,0);
    int gray=scan_pixels(1,2,2,8,1,500),mono=scan_pixels(1,2,1,1,0,0) && scan_pixels(1,2,2,1,1,0);
    log_text(rgb?"PASS RGB RAW top-down, 300x150 DPI\r\n":"FAIL RGB RAW top-down, 300x150 DPI\r\n");
    log_text(bgr?"PASS BGR RAW bottom-up, 300x150 DPI\r\n":"FAIL BGR RAW bottom-up, 300x150 DPI\r\n");
    log_text(gray?"PASS Gray8 white-zero brightness\r\n":"FAIL Gray8 white-zero brightness\r\n");
    log_text(mono?"PASS mono 9 pixels, both polarities\r\n":"FAIL mono 9 pixels, both polarities\r\n");
    int bmp_gray=scan_pixels(0,2,2,8,0,500),bmp_mono=scan_pixels(0,2,1,1,1,0);
    int bmp_color=scan_pixels(0,7,2,24,0,0);
    log_text(bmp_gray?"PASS BMP Gray8 brightness, palette and density\r\n":"FAIL BMP Gray8 brightness, palette and density\r\n");
    log_text(bmp_mono?"PASS BMP mono inverse palette and padding\r\n":"FAIL BMP mono inverse palette and padding\r\n");
    log_text(bmp_color?"PASS BMP BGR24 pixels and density\r\n":"FAIL BMP BGR24 pixels and density\r\n");
    ExitProcess(rgb && bgr && gray && mono && bmp_gray && bmp_mono && bmp_color?0:5);
}
