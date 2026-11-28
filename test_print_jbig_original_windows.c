/* SPDX-License-Identifier: GPL-2.0-or-later. Native original-codec lab only.
 * The acquired Microsoft Update DLL is loaded normally from an explicit path.
 * Only synthetic raster data is passed to its four JBIG exports. No printer
 * or device API is called by this client. This is not a production driver.
 */
#include "print_jbig_abi.h"
#include "print_jbig_internal.h"
#include "print_sha256.h"
#define IMP __declspec(dllimport)
#define CALL __stdcall
IMP uint32_t CALL GetModuleFileNameW(void *,uint16_t *,uint32_t);
IMP void *CALL LoadLibraryExW(const uint16_t *,void *,uint32_t);
IMP void *CALL GetProcAddress(void *,const char *);
IMP int CALL FreeLibrary(void *);
IMP void CALL ExitProcess(uint32_t);
IMP void *CALL GetStdHandle(uint32_t);
IMP int CALL WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
IMP uint32_t CALL GetLastError(void);
IMP void *CALL GetModuleHandleW(const uint16_t *);
IMP uint32_t CALL GetEnvironmentVariableW(const uint16_t *,uint16_t *,uint32_t);
IMP int CALL HeapValidate(void *,uint32_t,const void *);
struct capture {unsigned char data[262144];uint32_t length,events,end,stage;uint32_t sizes[128],stages[128];};
static struct capture original,candidate;
static unsigned char source[8192],packed[8192],encoded[65536];
static uint16_t path[1024];
static struct pj_codec_state state;
static uint32_t failures,cases,matches;
static void *original_heap;
static uint32_t quiet=1,abi_breaks;
uint64_t ref_rbx_after;
uint64_t ref_call(void *,const void *,uint64_t,uint64_t,uint64_t);
void __cdecl print_jbig_original_main(void);
static void (__cdecl *volatile anchor)(void)=print_jbig_original_main;
void *__cdecl memset(void *p,int v,size_t n) {volatile unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=(unsigned char)v;return p;}
void *__cdecl memcpy(void *d,const void *s,size_t n) {volatile unsigned char *a=d;const volatile unsigned char *b=s;for(size_t i=0;i<n;i++)a[i]=b[i];return d;}
static void output(const char *s) {if(quiet)return;uint32_t n=0,done;while(s[n])n++;if(!WriteFile(GetStdHandle((uint32_t)-11),s,n,&done,NULL)||done!=n)ExitProcess(90);}
static void number(uint32_t n) {char b[12];unsigned i=0;do {b[i++]=(char)('0'+n%10);n/=10;}while(n);for(unsigned j=0;j<i/2;j++){char t=b[j];b[j]=b[i-j-1];b[i-j-1]=t;}b[i]=0;output(b);}
static void fail(const char *s) {quiet=0;output("FAIL ");output(s);output(" winerr=");number(GetLastError());output("\r\n");ExitProcess(1);}
static uint64_t reference(void *fn,const void *a,uint64_t b,uint64_t c,uint64_t d) {
    uint64_t r=ref_call(fn,a,b,c,d);if(ref_rbx_after!=UINT64_C(0x1136133611361336))abi_breaks++;return r;
}
static void put(unsigned char *p,uint32_t n) {p[0]=(unsigned char)(n>>24);p[1]=(unsigned char)(n>>16);p[2]=(unsigned char)(n>>8);p[3]=(unsigned char)n;}
static int same(const void *a,const void *b,uint32_t n) {const unsigned char *p=a,*q=b;for(uint32_t i=0;i<n;i++)if(p[i]!=q[i])return 0;return 1;}
static void adjacent(const char *name) {uint32_t n=GetModuleFileNameW(NULL,path,1024);if(!n||n>=1024)fail("module path");while(n&&path[n-1]!='\\'&&path[n-1]!='/')n--;while(*name){if(n>=1023)fail("path size");path[n++]=(unsigned char)*name++;}path[n]=0;}
static void JB_CDECL collect(const unsigned char *p,uint32_t n,void *context) {
    struct capture *c=context;if(c->events>=128||n>sizeof(c->data)-c->length)fail("capture size");
    c->sizes[c->events]=n;c->stages[c->events++]=c->stage;
    if(!p){if(n)fail("null data");c->end++;if(c==&original)output("END_CALLBACK=1\r\n");return;}
    memcpy(c->data+c->length,p,n);c->length+=n;
}
static void marker(unsigned char *p,uint32_t tx) {memset(p,0,8);p[0]=255;p[1]=6;p[6]=(unsigned char)tx;}
typedef void *(JB_CALL *start_fn)(const unsigned char *,int32_t,jb_output,void *);
typedef uint32_t(JB_CALL *write_fn)(void *,const unsigned char *,uint32_t,uint32_t);
typedef uint32_t(JB_CALL *end_fn)(void *);
static start_fn start,extended;static write_fn write_rows;static end_fn finish;
static void check(uint32_t w,uint32_t h,uint32_t l,uint32_t options,int32_t tx,uint32_t ex) {
    output("STAGE candidate case=");number(cases);output("\r\n");
    unsigned char bih[24]={0,0,1,0};uint32_t stride=(w+7)/8,input_stride=(stride+3)&~3;
    if(input_stride*h>sizeof(source))fail("test dimensions");
    memset(&original,0,sizeof(original));memset(&candidate,0,sizeof(candidate));memset(&state,0,sizeof(state));memset(source,0,sizeof(source));
    uint32_t random=1136+(cases>=22?cases-16:cases);
    for(uint32_t y=0;y<h;y++)for(uint32_t x=0;x<stride;x++) {random=random*1664525u+1013904223u;unsigned char b=(unsigned char)(random>>24);if(x+1==stride&&(w&7))b&=(unsigned char)(255u<<(8-w%8));source[y*input_stride+x]=packed[y*stride+x]=b;}
    if(cases>=22)source[0]=packed[0]&=127; /* Matched first-pixel-zero probes. */
    put(bih+4,w);put(bih+8,h);put(bih+12,l);bih[16]=16;bih[18]=3;bih[19]=(unsigned char)options;bih[20]=1;
    /* Native candidate uses the shared, independently byte/decode-validated
     * stripe engine directly, without the partial ABI's profile refusals. */
    collect(bih,20,&candidate);state.two_line=(options&64)!=0;state.typical=(options&8)!=0;
    struct pj_bitmap bitmap={packed,stride*h,w,h,l,0};
    for(uint32_t first=0;first<h;first+=l) {
        uint32_t rows=h-first;if(rows>l)rows=l;candidate.stage=first+rows<=1?1:2;
        if(!first&&tx<0){unsigned char at[8];state.tx=(uint32_t)-tx;marker(at,state.tx);collect(at,8,&candidate);}
        uint32_t n=0;if(pj_encode_stripe(&bitmap,packed+first*stride,first,rows,&state,0,encoded,sizeof(encoded)-8,&n))fail("candidate encoding");
        if(!first&&tx>0){state.tx=(uint32_t)tx;marker(encoded+n,state.tx);n+=8;}
        for(uint32_t off=0;off<n;){uint32_t part=n-off;if(part>4075)part=4075;collect(encoded+off,part,&candidate);off+=part;}
    }
    candidate.stage=3;collect(NULL,0,&candidate);
    output("STAGE original Start\r\n");
    void *session=(void *)(uintptr_t)reference((void *)(ex?extended:start),bih,(uint32_t)tx,(uintptr_t)collect,(uintptr_t)&original);if(!session)fail("original Start");
    output("STAGE original Write\r\n");
    original.stage=1;if(reference((void *)write_rows,session,(uintptr_t)source,input_stride,1)!=1)fail("original first Write");
    original.stage=2;if(reference((void *)write_rows,session,(uintptr_t)(source+input_stride),input_stride,h-1)!=1)fail("original remaining Write");
    uint32_t data_equal=original.length==candidate.length&&same(original.data,candidate.data,original.length);
    output("PRE_END case=");number(cases);output(" bytes=");number(original.length);output(" expected=");number(candidate.length);output(" data=");number(data_equal);
    output(" events=");number(original.events==candidate.events-1&&same(original.sizes,candidate.sizes,original.events*4)&&same(original.stages,candidate.stages,original.events*4));output("\r\n");
    output("HEAP valid=");number(HeapValidate(original_heap,0,NULL));
    output(" session=");number(HeapValidate(original_heap,0,session));
    output(" band=");number(HeapValidate(original_heap,0,*(void **)((unsigned char *)session+0x2470)));
    for(uint32_t i=0;i<2;i++){void *head=*(void **)((unsigned char *)session+0x20+i*8);output(" list=");number(head?HeapValidate(original_heap,0,head):2);}output("\r\n");
    output("STAGE original End\r\n");original.stage=3;if(reference((void *)finish,session,0,0,0))fail("original End");
    uint32_t events_equal=original.events==candidate.events&&original.end==1&&same(original.sizes,candidate.sizes,original.events*4)&&same(original.stages,candidate.stages,original.events*4);
    output("CASE ");number(cases);output(" w=");number(w);output(" opt=");number(options);output(" TX=");number((uint32_t)tx);output(" ex=");number(ex);
    output(" bytes=");number(original.length);output(" data=");number(data_equal);output(" events=");number(events_equal);output("\r\n");
    if(!data_equal||!events_equal)failures++;else matches++;
    unsigned char digest[32];if(pu_job_sha256(original.data,original.length,digest))fail("digest");
    static const uint16_t hash_variable[]={'M','1','1','3','6','_','R','E','F','_','H','A','S','H',0};uint16_t expected_hash[65];
    if(GetEnvironmentVariableW(hash_variable,expected_hash,65)!=64)fail("expected digest environment");
    uint32_t hash_equal=1;static const char hex[]="0123456789abcdef";
    for(unsigned i=0;i<32;i++)if(expected_hash[i*2]!=hex[digest[i]>>4]||expected_hash[i*2+1]!=hex[digest[i]&15])hash_equal=0;
    quiet=0;output("REF ");number(cases);output(" ");
    if(!hash_equal)for(unsigned i=0;i<32;i++){char text[3]={hex[digest[i]>>4],hex[digest[i]&15],0};output(text);}
    output(" n=");number(original.length);output(" d=");number(data_equal);output(" e=");number(events_equal);output(" b=");number(abi_breaks);output(" h=");number(hash_equal);output("\r\n");quiet=1;
}
void __cdecl print_jbig_original_main(void) {
    if(!anchor)fail("anchor");
    adjacent("HPM1210GC.dll");void *gc=LoadLibraryExW(path,NULL,8);if(!gc)fail("original GC load");
    start=(start_fn)GetProcAddress(gc,"JBIG_Start");extended=(start_fn)GetProcAddress(gc,"JBIG_StartEx");write_rows=(write_fn)GetProcAddress(gc,"JBIG_Write");finish=(end_fn)GetProcAddress(gc,"JBIG_End");
    if(!start||!extended||!write_rows||!finish)fail("original exports");
    output("ORIGINAL_GC_LOADED=1 native Windows x64\r\n");
    /* Read-only, version-pinned CRT observation; do not repair library state. */
    output("CRT_ATTACH=");number(*(const uint32_t *)((const unsigned char *)gc+0xed7f8));
    original_heap=*(void *const *)((const unsigned char *)gc+0xede00);
    output(" CRT_HEAP=");number(original_heap!=NULL);output("\r\n");
    void (JB_CALL *startup)(void *)=(void *)GetProcAddress(gc,"ZCODEC_Startup");
    if(!startup)fail("original startup export");startup(GetModuleHandleW(NULL));
    static const uint16_t variable[]={'M','1','1','3','6','_','R','E','F','_','C','A','S','E',0};uint16_t value[16];
    uint32_t n=GetEnvironmentVariableW(variable,value,16);if(!n||n>=16)fail("case environment");
    for(uint32_t i=0;i<n;i++){if(value[i]<'0'||value[i]>'9'||cases>100)fail("case number");cases=cases*10+value[i]-'0';}
    if(cases>25)fail("case range");
    if(!cases)check(256,9,4,92,0,0);
    else if(cases<=12){uint32_t index=cases-1;check(32u<<(index%4),9,4,index/4==0?0:index/4==1?64:92,0,0);}
    else if(cases<=20){uint32_t index=cases-13,mode=index%4;check(mode==2?256:mode==3?7:128,9,4,92,mode==1?-8:mode==3?0:8,index/4);}
    else if(cases==21)check(512,80,80,92,0,0);
    else check(cases==25?32:64u<<(cases-22),9,4,cases==25?92:64,0,0);
    if(!FreeLibrary(gc))fail("original unload");
    output("RESULT case=");number(cases);output(" matches=");number(matches);output(" differences=");number(failures);output("\r\n");ExitProcess(failures?2:0);
}
