/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic images through native GDI+. */
#include "image_filter_win32.h"
int _fltused=0;
__declspec(dllimport) void *IMF_CALL LoadLibraryW(const uint16_t *);
__declspec(dllimport) void *IMF_CALL GetProcAddress(void *,const char *);
__declspec(dllimport) int IMF_CALL FreeLibrary(void *);
__declspec(dllimport) void IMF_CALL ExitProcess(uint32_t);
__declspec(dllimport) void *IMF_CALL GetStdHandle(uint32_t);
__declspec(dllimport) int IMF_CALL WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
__declspec(dllimport) uint32_t IMF_CALL GetLastError(void);
__declspec(dllimport) int32_t IMF_CALL CreateStreamOnHGlobal(void *,int32_t,struct imf_stream **);
typedef int32_t (__cdecl *tone_entry)(uint32_t,int32_t,int32_t,struct imf_tone *);
typedef int32_t (__cdecl *geometry_entry)(const struct imf_request *,uint32_t,uint32_t,struct imf_geometry *);
typedef int32_t (IMF_CALL *process_entry)(struct imf_state *,const struct imf_request *,struct imf_stream *,struct imf_stream *,uint64_t *);
typedef int32_t (IMF_CALL *close_entry)(struct imf_state *);

static void out(const char *message) {
    uint32_t n=0,written=0;while(message[n])n++;
    if(!WriteFile(GetStdHandle((uint32_t)-11),message,n,&written,NULL) || written!=n)ExitProcess(4);
}
static void hex(uint32_t value) {
    const char digits[]="0123456789abcdef";char encoded[11]="0x00000000";
    for(unsigned i=0;i<8;i++)encoded[9-i]=digits[(value>>(4*i))&15];
    out(encoded);
}
static void clear(void *value,unsigned count) {
    unsigned char *bytes=value;
    for(unsigned i=0;i<count;i++)bytes[i]=0;
}
static void le32(unsigned char *p,uint32_t n) {
    for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(n>>(8*i));
}
static uint32_t read32(const unsigned char *p) {
    return p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
enum {SOURCE_WIDTH=5,SOURCE_HEIGHT=4,SOURCE_STRIDE=16,HEADER=54};
static unsigned sample(unsigned x,unsigned y,unsigned channel) {
    return 19+29*x+16*y+31*channel;
}
static void make_source(unsigned char *bmp) {
    clear(bmp,HEADER+SOURCE_STRIDE*SOURCE_HEIGHT);
    bmp[0]='B';bmp[1]='M';le32(bmp+2,HEADER+SOURCE_STRIDE*SOURCE_HEIGHT);
    le32(bmp+10,HEADER);le32(bmp+14,40);le32(bmp+18,SOURCE_WIDTH);le32(bmp+22,SOURCE_HEIGHT);
    bmp[26]=1;bmp[28]=24;le32(bmp+34,SOURCE_STRIDE*SOURCE_HEIGHT);
    for(unsigned y=0;y<SOURCE_HEIGHT;y++)for(unsigned x=0;x<SOURCE_WIDTH;x++)
        for(unsigned c=0;c<3;c++)bmp[HEADER+(SOURCE_HEIGHT-1-y)*SOURCE_STRIDE+x*3+c]=(unsigned char)sample(x,y,c);
}
static int test_pixels(process_entry process,close_entry close,unsigned mode) {
    static const char *const cases[]={"identity","brightness","contrast","crop","rotate"};
    unsigned char input_bytes[HEADER+SOURCE_STRIDE*SOURCE_HEIGHT],output_bytes[129];
    struct imf_state state;clear(&state,sizeof(state));make_source(input_bytes);
    struct imf_request request={0,0,0,0,0,0,0,0,0,sizeof(output_bytes)};
    unsigned width=SOURCE_WIDTH,height=SOURCE_HEIGHT;
    if(mode==1)request.brightness=500;
    if(mode==2)request.contrast=500;
    if(mode==3) {request.left=1;request.top=1;request.width=3;request.height=2;width=3;height=2;}
    if(mode==4) {request.rotation=3;width=SOURCE_HEIGHT;height=SOURCE_WIDTH;}
    uint32_t stride=(3*width+3)&~3u,expected_size=HEADER+stride*height;
    uint64_t written=0;
    uint32_t count=0;
    struct imf_stream *input=NULL,*output=NULL;
    int32_t hr=CreateStreamOnHGlobal(NULL,1,&input);
    if(hr==0)hr=CreateStreamOnHGlobal(NULL,1,&output);
    if(hr==0)hr=input->vt->write(input,input_bytes,sizeof(input_bytes),&count);
    if(hr==0 && count!=sizeof(input_bytes))hr=IMF_UNEXPECTED;
    if(hr==0)hr=input->vt->seek(input,0,0,NULL);
    if(hr==0)hr=process(&state,&request,input,output,&written);
    if(hr==0)hr=output->vt->seek(output,0,0,NULL);
    if(hr==0) {
        hr=output->vt->read(output,output_bytes,sizeof(output_bytes),&count);
        if(hr==1)hr=0; /* Reading past EOF can return S_FALSE. */
    }
    int clean=close(&state)==0;
    if(output)output->vt->release(output);
    if(input)input->vt->release(input);
    int pass=hr==0 && clean && count==expected_size && written==expected_size &&
        output_bytes[0]=='B' && output_bytes[1]=='M' && read32(output_bytes+2)==expected_size &&
        read32(output_bytes+10)==HEADER && read32(output_bytes+14)==40 &&
        read32(output_bytes+18)==width && read32(output_bytes+22)==height &&
        output_bytes[26]==1 && output_bytes[28]==24 && !read32(output_bytes+30) &&
        read32(output_bytes+34)==stride*height;
    unsigned max_error=0;
    if(pass)for(unsigned y=0;y<height;y++)for(unsigned x=0;x<width;x++)for(unsigned c=0;c<3;c++) {
        unsigned sx=x,sy=y;
        if(mode==3) {sx++;sy++;}
        if(mode==4) {sx=y;sy=SOURCE_HEIGHT-1-x;}
        int expected=(int)sample(sx,sy,c);
        if(mode==1)expected+=64;           /* 255 * 0.25 rounded */
        if(mode==2)expected=2*expected-128; /* scale 2 and offset -0.5 */
        if(expected<0)expected=0;
        if(expected>255)expected=255;
        int actual=output_bytes[HEADER+(height-1-y)*stride+x*3+c];
        unsigned error=(unsigned)(actual>expected?actual-expected:expected-actual);
        if(error>max_error)max_error=error;
    }
    if(max_error>(mode==1 || mode==2?1u:0u))pass=0;
    out(pass?"PASS ":"FAIL ");out(cases[mode]);out(" HRESULT=");hex((uint32_t)hr);
    out(" bytes=");hex((uint32_t)written);out(" max-channel-error=");hex(max_error);out("\r\n");
    return pass;
}

void imf_probe_main(void) {
    void *module=LoadLibraryW(L"m1136_image_filter_core_partial.dll");if(!module) {
        uint32_t error=GetLastError();out("FAIL LoadLibraryW ");hex(error);out("\r\n");ExitProcess(2);return;
    }
    tone_entry tone=(tone_entry)GetProcAddress(module,"M1136FilterTone");geometry_entry geometry=(geometry_entry)GetProcAddress(module,"M1136FilterGeometry");
    process_entry process=(process_entry)GetProcAddress(module,"M1136FilterProcess");close_entry close=(close_entry)GetProcAddress(module,"M1136FilterClose");
    int pass=tone && geometry && process && close;
    struct imf_tone value;struct imf_request request={0,0,0,0,0,0,0,0,0,1024};struct imf_geometry plan;
    struct imf_state state;unsigned char *bytes=(void *)&state;for(size_t i=0;i<sizeof(state);i++)bytes[i]=0;
    uint64_t written=99;
    if(pass) {
        pass=tone(IMF_X86,0,0,&value)==0 && value.scale==1 && value.offset==0;
        pass=pass && tone(IMF_X64,0,0,&value)==0 && value.matrix[0]==1 && value.matrix[20]==0;
        pass=pass && tone(IMF_X64,1001,0,&value)==IMF_INVALIDARG;
        pass=pass && geometry(&request,3,2,&plan)==0 && plan.width==3 && plan.height==2 && !plan.translate_x && !plan.translate_y;
        pass=pass && process(&state,&request,NULL,NULL,&written)==IMF_INVALIDARG && written==99 && close(&state)==0;
    }
    if(pass) {
        for(unsigned mode=0;mode<5;mode++)if(!test_pixels(process,close,mode))pass=0;
    } else out("FAIL core ABI\r\n");
    if(!FreeLibrary(module)) {ExitProcess(3);return;}
    if(!pass) {ExitProcess(1);return;}
    out("{\"result\":\"passed\",\"profile\":\"native-GDI-plus-image-filter\"}\r\n");
    ExitProcess(0);
}
