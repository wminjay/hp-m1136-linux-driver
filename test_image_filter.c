/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic GDI+/IStream only. */
#include "image_filter_api.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct {
    unsigned op,fail,dirty,cleanup_fail,cleanups,starts,shutdowns,refs[2],adds[2],releases[2],writes,seeks;
    int negative,rotation,indexed;uint32_t width,height,source_width,source_height,row;
    unsigned short_at,fail_at,over_at,zero_at,false_at,reentrant,seek_fail,codec_missing,alloc_fail;
    void *allocation;struct imf_state *state;struct imf_request request;struct imf_tone expected;struct imf_stream *accepted_input;
    unsigned char pixels[32768],output[32768];uint32_t used;float tx,ty,degrees;
} f;
static struct imf_stream input,output;
static void *handle(uintptr_t value) {
#if UINTPTR_MAX > UINT32_MAX
    value|=UINT64_C(0x123400000000);
#endif
    return (void *)value;
}
static uint32_t operation(void) {return ++f.op==f.fail?2:0;}
static uint32_t cleanup(unsigned which) {f.cleanups++;return f.cleanup_fail==which?4:0;}
uint32_t GetLastError(void) {return 5;}
void *GetProcessHeap(void) {return handle(10);}
void *HeapAlloc(void *h,uint32_t flags,size_t n) {assert(h==handle(10) && !flags && !f.allocation);if(f.alloc_fail)return NULL;return f.allocation=calloc(1,n);}
int HeapFree(void *h,uint32_t flags,void *p) {assert(h==handle(10) && !flags && p==f.allocation);if(cleanup(6))return 0;free(p);f.allocation=NULL;return 1;}
uint32_t GdiplusStartup(uintptr_t *token,const struct imf_startup *p,void *out) {
    assert(p->version==1 && !p->debug_callback && !p->suppress_thread && !p->suppress_codecs && !out && !*token);f.starts++;
    uint32_t result=operation();if(!result || f.dirty)*token=(uintptr_t)handle(1);return result;
}
void GdiplusShutdown(uintptr_t token) {assert(token==(uintptr_t)handle(1));f.shutdowns++;}
uint32_t GdipCreateBitmapFromStreamICM(struct imf_stream *p,void **out) {assert(((f.accepted_input && p==f.accepted_input) || (p==&input && f.refs[0])) && !*out);uint32_t result=operation();if(!result || f.dirty)*out=handle(11);return result;}
uint32_t GdipGetImageRawFormat(void *p,struct imf_guid *g) {assert(p==handle(11));memset(g,0,sizeof(*g));g->a=123;return operation();}
uint32_t GdipGetImageEncodersSize(uint32_t *count,uint32_t *bytes) {*count=1;*bytes=sizeof(struct imf_codec);return operation();}
uint32_t GdipGetImageEncoders(uint32_t count,uint32_t bytes,struct imf_codec *out) {assert(count==1 && bytes==sizeof(*out) && out==f.allocation);out->format.a=f.codec_missing?456:123;return operation();}
uint32_t GdipGetImageWidth(void *p,uint32_t *out) {assert(p==handle(11) || p==handle(12));*out=p==handle(11)?f.source_width:f.width;return operation();}
uint32_t GdipGetImageHeight(void *p,uint32_t *out) {assert(p==handle(11) || p==handle(12));*out=p==handle(11)?f.source_height:f.height;return operation();}
uint32_t GdipGetImagePixelFormat(void *p,int32_t *out) {assert(p==handle(11));*out=f.indexed?0x30803:0x21808;return operation();}
uint32_t GdipCreateBitmapFromScan0(int32_t w,int32_t h,int32_t stride,int32_t format,void *data,void **out) {
    assert(w>0 && h>0 && !stride && format==(f.indexed?0x30803:0x21808) && !data && !*out);f.width=(uint32_t)w;f.height=(uint32_t)h;
    uint32_t result=operation();if(!result || f.dirty)*out=handle(12);return result;
}
uint32_t GdipGetImageGraphicsContext(void *p,void **out) {assert(p==handle(12) && !*out);uint32_t result=operation();if(f.indexed)return 2;if(!result || f.dirty)*out=handle(13);return result;}
uint32_t GdipCreateImageAttributes(void **out) {assert(!*out);uint32_t result=operation();if(!result || f.dirty)*out=handle(14);return result;}
uint32_t GdipTranslateWorldTransform(void *p,float x,float y,uint32_t order) {assert(p==handle(13) && order==0);f.tx=x;f.ty=y;return operation();}
uint32_t GdipRotateWorldTransform(void *p,float angle,uint32_t order) {assert(p==handle(13) && order==1);f.degrees=angle;return operation();}
uint32_t GdipSetImageAttributesColorMatrix(void *p,uint32_t type,int32_t enable,const float *matrix,const float *gray,uint32_t flags) {
    assert(p==handle(14) && !type && enable==1 && !gray && !flags && !memcmp(matrix,f.expected.matrix,100));return operation();
}
uint32_t GdipDrawImageRectRectI(void *g,void *p,int32_t x,int32_t y,int32_t w,int32_t h,int32_t sx,int32_t sy,int32_t sw,int32_t sh,uint32_t unit,void *a,void *callback,void *context) {
    assert(g==handle(13) && p==handle(11) && !x && !y && w==(int32_t)f.source_width && h==(int32_t)f.source_height && !sx && !sy && sw==w && sh==h && unit==2 && a==handle(14) && !callback && !context);return operation();
}
uint32_t GdipImageRotateFlip(void *p,uint32_t rotation) {assert(p==handle(12) && rotation==(uint32_t)(4-f.request.rotation));f.rotation=(int)rotation;if(rotation&1) {uint32_t n=f.width;f.width=f.height;f.height=n;}return operation();}
uint32_t GdipBitmapLockBits(void *p,const struct imf_rect *r,uint32_t flags,int32_t format,struct imf_bitmap_data *out) {
    assert(p==handle(12) && !r->x && !r->y && r->width==(int32_t)f.width && r->height==(int32_t)f.height && flags==1 && format==0x21808);
    uint32_t result=operation();if(result && !f.dirty)return result;
    f.row=(f.width*3+3)&~3u;uint32_t stride=f.row+4;assert(stride*f.height<=sizeof(f.pixels));memset(f.pixels,0xf1,sizeof(f.pixels));
    for(uint32_t y=0;y<f.height;y++) {
        uint32_t physical=f.negative?f.height-1-y:y;unsigned char *line=f.pixels+physical*stride;
        for(uint32_t x=0;x<f.width;x++) {line[3*x]=(unsigned char)(x+3);line[3*x+1]=(unsigned char)(y+7);line[3*x+2]=(unsigned char)(x+y+11);}
        for(uint32_t x=f.width*3;x<f.row;x++)line[x]=0xe7;
    }
    *out=(struct imf_bitmap_data){f.width,f.height,f.negative?-(int32_t)stride:(int32_t)stride,format,f.pixels+(f.negative?(f.height-1)*stride:0),0};return result;
}
uint32_t GdipBitmapUnlockBits(void *p,struct imf_bitmap_data *b) {assert(p==handle(12) && b->scan0);return cleanup(1);}
uint32_t GdipDeleteGraphics(void *p) {assert(p==handle(13));return cleanup(2);}
uint32_t GdipDisposeImageAttributes(void *p) {assert(p==handle(14));return cleanup(3);}
uint32_t GdipDisposeImage(void *p) {assert(p==handle(11) || p==handle(12));return cleanup(p==handle(12)?4:5);}
static uint32_t add_ref(struct imf_stream *p) {unsigned at=p==&input?0:1;assert(p==&input || p==&output);f.adds[at]++;return ++f.refs[at];}
static uint32_t release(struct imf_stream *p) {unsigned at=p==&input?0:1;assert(f.refs[at]);f.releases[at]++;return --f.refs[at];}
static int32_t write_stream(struct imf_stream *p,const void *data,uint32_t n,uint32_t *done) {
    assert(p==&output && f.refs[1] && n<=sizeof(f.output)-f.used);f.writes++;
    if(f.reentrant) {uint64_t ignored=99;assert(imf_process(f.state,&f.request,&input,&output,&ignored)==IMF_UNEXPECTED && ignored==99 && imf_close(f.state)==1);}
    if(f.writes==f.fail_at) {*done=123;return (int32_t)0x80004005u;}
    *done=f.writes==f.over_at?n+1:f.writes==f.zero_at?0:f.writes==f.short_at?n-1:n;
    if(*done<=n) {memcpy(f.output+f.used,data,*done);f.used+=*done;}
    return f.writes==f.false_at?1:0;
}
static int32_t seek_stream(struct imf_stream *p,int64_t move,uint32_t origin,uint64_t *position) {assert(p==&output && !move && origin==2 && !position);f.seeks++;return f.seek_fail?(int32_t)0x80004005u:0;}
static const struct imf_stream_vtable vt={NULL,add_ref,release,NULL,write_stream,seek_stream,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL};
static struct imf_stream input={&vt},output={&vt};
static uint32_t le32(const unsigned char *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static uint32_t digest(uint32_t h,float value) {union {float f;uint32_t u;} v;v.f=value;for(unsigned i=0;i<4;i++)h=(h^((v.u>>(8*i))&255))*16777619u;return h;}
int main(int argc,char **argv) {
    assert(argc==2 || argc==3);const char *name=argv[1];struct imf_state s={0};f.state=&s;f.source_width=3;f.source_height=2;
    f.request=(struct imf_request){0,0,0,0,0,0,0,0,0,64u*1024*1024};
    if(!strcmp(name,"numeric")) {
        uint32_t hashes[2]={2166136261u,2166136261u};struct imf_tone value;
        for(int32_t c= -1000;c<=1000;c+=2)for(int32_t b= -1000;b<=1000;b+=2)for(uint32_t mode=1;mode<=2;mode++) {
            assert(imf_tone(mode,b,c,&value)==0);hashes[mode-1]=digest(digest(hashes[mode-1],value.scale),value.offset);
        }
        printf("{\"pairs\":1002001,\"x86\":%u,\"x64\":%u}\n",hashes[0],hashes[1]);return 0;
    }
    if(!strcmp(name,"invalid")) {
        uint64_t written=99;assert(imf_process(NULL,&f.request,&input,&output,&written)==IMF_INVALIDARG && written==99);
        f.request.brightness=1001;assert(imf_process(&s,&f.request,&input,&output,&written)==IMF_INVALIDARG && !f.op && !f.adds[0] && !f.adds[1] && imf_close(&s)==0);
        puts("invalid image filter passed; synthetic GDI+/streams only");return 0;
    }
    int success=1;
    if(!strcmp(name,"negative"))f.negative=1;
    else if(!strncmp(name,"rotation-",9))f.request.rotation=name[9]-'0';
    else if(!strcmp(name,"crop")) {f.request.left=1;f.request.top=1;f.request.width=2;f.request.height=1;}
    else if(!strcmp(name,"deskew-x") || !strcmp(name,"deskew-y")) {f.source_width=f.source_height=100;f.request.deskew_x=name[7]=='x'?4:3;f.request.deskew_y=name[7]=='x'?3:4;}
    else if(!strcmp(name,"tone")) {f.request.brightness=-321;f.request.contrast=654;}
    else if(!strcmp(name,"reentrant"))f.reentrant=1;
    else if(!strcmp(name,"false-write"))f.false_at=1;
    else if(!strcmp(name,"seek-fail")) {f.seek_fail=1;success=0;}
    else if(!strcmp(name,"short")) {f.short_at=2;success=0;}
    else if(!strcmp(name,"write-fail")) {f.fail_at=3;success=0;}
    else if(!strcmp(name,"overcount")) {f.over_at=1;success=0;}
    else if(!strcmp(name,"zero")) {f.zero_at=2;success=0;}
    else if(!strcmp(name,"no-codec")) {f.codec_missing=1;success=0;}
    else if(!strcmp(name,"alloc-fail")) {f.alloc_fail=1;success=0;}
    else if(!strcmp(name,"indexed")) {f.indexed=1;success=0;}
    else if(!strncmp(name,"cleanup-",8)) {f.cleanup_fail=(unsigned)(name[8]-'0');success=0;}
    else if(!strncmp(name,"dirty-",6)) {f.fail=(unsigned)strtoul(name+6,NULL,10);f.dirty=1;success=0;}
    else if(!strncmp(name,"fail-",5)) {f.fail=(unsigned)strtoul(name+5,NULL,10);success=0;}
    else assert(!strcmp(name,"normal"));
    assert(imf_tone(sizeof(void *)==4?IMF_X86:IMF_X64,f.request.brightness,f.request.contrast,&f.expected)==0);
    uint64_t written=99;int32_t hr=imf_process(&s,&f.request,&input,&output,&written);
    assert(f.adds[0]==1 && f.adds[1]==1 && written==s.written);
    if(s.blocked) {unsigned calls=f.op+f.cleanups;assert(hr==IMF_UNEXPECTED && imf_close(&s)==1 && f.refs[0]==1 && f.refs[1]==1);assert(imf_process(&s,&f.request,&input,&output,&written)==IMF_UNEXPECTED && f.op+f.cleanups==calls);}
    else {assert(!f.refs[0] && !f.refs[1] && !f.allocation && f.releases[0]==1 && f.releases[1]==1 && f.shutdowns==(f.fail==1?0u:1u));assert(imf_close(&s)==0);}
    if(success) {
        assert(hr==0 && !s.blocked && written==54+f.row*f.height && f.used==written && f.output[0]=='B' && f.output[1]=='M');
        assert(le32(f.output+2)==written && le32(f.output+10)==54 && le32(f.output+18)==f.width && le32(f.output+22)==f.height && f.output[28]==24 && !le32(f.output+38) && !le32(f.output+42));
        if(argc==3) {FILE *file=fopen(argv[2],"wb");assert(file && fwrite(f.output,1,f.used,file)==f.used && fclose(file)==0);}
    } else assert(hr<0);
    if(f.fail_at || f.over_at)assert(s.output_uncertain);
    if(f.short_at || f.zero_at)assert(hr==(int32_t)0x8003001du && !s.output_uncertain);
    printf("%s image filter passed; synthetic GDI+/streams only\n",name);return 0;
}
