/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic data; no print jobs. */
#include "print_ddi.h"
#include "test_print_ddi_cases.h"
#define IMP __declspec(dllimport)
IMP void *PD_CALL GetProcessHeap(void);
IMP void *PD_CALL HeapAlloc(void *,uint32_t,size_t);
IMP int PD_CALL HeapFree(void *,uint32_t,void *);
IMP void PD_CALL ExitProcess(uint32_t);
IMP void *PD_CALL GetStdHandle(uint32_t);
IMP int PD_CALL WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
IMP int PD_CALL ReadFile(void *,void *,uint32_t,uint32_t *,void *);
IMP void *PD_CALL CreateFileW(const uint16_t *,uint32_t,uint32_t,void *,uint32_t,uint32_t,void *);
IMP int PD_CALL GetFileSizeEx(void *,uint64_t *);
IMP int PD_CALL CloseHandle(void *);
IMP uint32_t PD_CALL GetModuleFileNameW(void *,uint16_t *,uint32_t);
IMP void *PD_CALL LoadLibraryExW(const uint16_t *,void *,uint32_t);
IMP void *PD_CALL GetProcAddress(void *,const char *);
IMP int PD_CALL FreeLibrary(void *);
IMP uint32_t PD_CALL GetLastError(void);
IMP void PD_CALL SetLastError(uint32_t);
static uint16_t path[1024];static struct pd_gdiinfo caps;static struct pd_devinfo info;
void __cdecl print_ddi_test_main(void);
static void (__cdecl *volatile anchor)(void)=print_ddi_test_main;
void *__cdecl memcpy(void *d,const void *s,size_t n) {volatile unsigned char *a=d;const volatile unsigned char *b=s;for(size_t i=0;i<n;i++)a[i]=b[i];return d;}
void *__cdecl memset(void *d,int v,size_t n) {volatile unsigned char *a=d;for(size_t i=0;i<n;i++)a[i]=(unsigned char)v;return d;}
static void output(const char *s) {uint32_t n=0,done;while(s[n])n++;if(!WriteFile(GetStdHandle((uint32_t)-11),s,n,&done,NULL)||done!=n)ExitProcess(90);}
static void number(uint32_t n) {char b[12];unsigned i=0;do {b[i++]=(char)('0'+n%10);n/=10;}while(n);for(unsigned j=0;j<i/2;j++){char t=b[j];b[j]=b[i-j-1];b[i-j-1]=t;}b[i]=0;output(b);}
static void fail(const char *s) {output("FAIL ");output(s);output(" winerr=");number(GetLastError());output("\r\n");ExitProcess(1);}
void *td_heap_alloc(uint32_t n) {return HeapAlloc(GetProcessHeap(),0,n);}
void td_heap_free(void *p) {if(!HeapFree(GetProcessHeap(),0,p))fail("test heap free");}
_Noreturn void td_panic(uint32_t line) {output("DDI_FAILED_LINE=");number(line);output("\r\n");ExitProcess(1);for(;;){}}
void td_mismatch(uint32_t which,uint32_t offset,uint32_t actual,uint32_t expected) {output("MISMATCH field=");number(which);output(" offset=");number(offset);output(" actual=");number(actual);output(" expected=");number(expected);output("\r\n");}
static uint32_t word(const unsigned char *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static int same(const void *a,const void *b,uint32_t n) {const unsigned char *x=a,*y=b;for(uint32_t i=0;i<n;i++)if(x[i]!=y[i])return 0;return 1;}
static void adjacent(const char *name) {
    uint32_t n=GetModuleFileNameW(NULL,path,1024);if(!n||n>=1024)fail("path");while(n&&path[n-1]!='\\'&&path[n-1]!='/')n--;
    while(*name){if(n>=1023)fail("path size");path[n++]=(unsigned char)*name++;}path[n]=0;
}
typedef uint32_t(PD_CALL *enable_fn)(uint32_t,uint32_t,struct pd_enable_data *);
typedef uint32_t(PD_CALL *query_fn)(uint32_t,void *,uint32_t,uint32_t *);
typedef struct pd_surface *(PD_CALL *lock_fn)(void *);
typedef void(PD_CALL *unlock_fn)(struct pd_surface *);
typedef void *(PD_CALL *pal_fn)(uint32_t,uint32_t,const uint32_t *,uint32_t,uint32_t,uint32_t);
typedef void *(PD_CALL *bitmap_fn)(struct pd_size,int32_t,uint32_t,uint32_t,void *);
typedef uint32_t(PD_CALL *delete_fn)(void *);
typedef void *(PD_CALL *getdc_fn)(void *);
typedef int32_t(PD_CALL *releasedc_fn)(void *,void *);
struct bitmap_info {
    uint32_t size;int32_t width,height;uint16_t planes,bpp;
    uint32_t compression,image_bytes;int32_t xppm,yppm;uint32_t used,important,colors[2];
};
_Static_assert(sizeof(struct bitmap_info)==48,"BITMAPINFO with two RGBQUAD entries");
typedef int32_t(PD_CALL *getbits_fn)(void *,void *,uint32_t,uint32_t,void *,struct bitmap_info *,uint32_t);
static void probe_gdi(void *gdi,lock_fn lock,unlock_fn unlock,const char *stage) {
    pal_fn palette=(pal_fn)GetProcAddress(gdi,"EngCreatePalette");bitmap_fn bitmap=(bitmap_fn)GetProcAddress(gdi,"EngCreateBitmap");
    delete_fn dp=(delete_fn)GetProcAddress(gdi,"EngDeletePalette"),ds=(delete_fn)GetProcAddress(gdi,"EngDeleteSurface");
    if(!palette||!bitmap||!dp||!ds)fail("GDI diagnostic exports");
    SetLastError(0);void *pal=palette(4,0,NULL,0,0,0);uint32_t pe=GetLastError();
    SetLastError(0);void *image=bitmap((struct pd_size){8,8},4,1,1,NULL);uint32_t be=GetLastError(),le=0,locked=0,format=0,delta=0;
    if(image) {SetLastError(0);struct pd_surface *s=lock(image);le=GetLastError();if(s){locked=1;format=s->iBitmapFormat;delta=(uint32_t)s->lDelta;unlock(s);}(void)ds(image);}
    if(pal)(void)dp(pal);
    output("GDI_PROBE ");output(stage);output(" palette=");number(pal!=NULL);output(" bitmap=");number(image!=NULL);output(" lock=");number(locked);
    output(" pe=");number(pe);output(" be=");number(be);output(" le=");number(le);output(" format=");number(format);output(" delta=");number(delta);output("\r\n");
}
static uint32_t inspect_pattern(getbits_fn getbits,void *display,void *h,uint32_t index) {
    struct bitmap_info info={40,8,-8,1,1,0,32,0,0,0,0,{0,0}};unsigned char bits[32]={0};
    SetLastError(0);int32_t lines=getbits(display,h,0,8,bits,&info,0);
    if(!lines) {
        if(!index) {output("HATCH_READBACK unavailable winerr=");number(GetLastError());output("\r\n");}
        return 0;
    }
    if(lines!=8||info.width!=8||info.height!=-8||info.bpp!=1)fail("native hatch readback layout");
    for(uint32_t y=0;y<8;y++)for(uint32_t x=0;x<8;x++) {
        uint32_t line=index==0?y==0:index==1?x==0:index==2?x+y==7:index==3?x==y:index==4?x==0||y==0:x==y||x+y==7;
        const unsigned char *row=bits+y*4;
        if(((row[x/8]>>(7-x%8))&1)!=!line)fail("native hatch pixels");
    }
    return 1;
}
void __cdecl print_ddi_test_main(void) {
    if(!anchor)fail("anchor");adjacent("cases.bin");
    void *file=CreateFileW(path,0x80000000u,1,NULL,3,0,NULL);if(file==(void *)(intptr_t)-1)fail("fixture open");
    uint64_t size=0;if(!GetFileSizeEx(file,&size)||size!=379532)fail("fixture length");
    unsigned char *data=HeapAlloc(GetProcessHeap(),0,(size_t)size);if(!data)fail("fixture allocation");
    uint32_t got=0;if(!ReadFile(file,data,(uint32_t)size,&got,NULL)||got!=size||!CloseHandle(file))fail("fixture read");
    struct td_result result;td_run(data,(uint32_t)size,&result);
    output("DDI_MODEL oracle=");number(result.oracle_cases);output(" scenarios=");number(result.scenarios);output(" allocations=");number(result.allocations);
    output(" bitmaps=");number(result.bitmaps);output(" palettes=");number(result.palettes);output(" guards=");number(result.guard_checks);output("\r\n");
    adjacent("doc-cases.bin");file=CreateFileW(path,0x80000000u,1,NULL,3,0,NULL);if(file==(void *)(intptr_t)-1)fail("document fixture open");
    uint64_t doc_size=0;if(!GetFileSizeEx(file,&doc_size)||doc_size!=1174518)fail("document fixture length");
    unsigned char *doc_data=HeapAlloc(GetProcessHeap(),0,(size_t)doc_size);if(!doc_data)fail("document fixture allocation");
    if(!ReadFile(file,doc_data,(uint32_t)doc_size,&got,NULL)||got!=doc_size||!CloseHandle(file))fail("document fixture read");
    struct td_document_result docs;td_document_run(doc_data,(uint32_t)doc_size,&docs);
    output("DOC_MODEL oracle=");number(docs.oracle_cases);output(" pages=");number(docs.pages);output(" resets=");number(docs.resets);
    output(" io_failures=");number(docs.io_failures);output(" allocation_failures=");number(docs.allocation_failures);
    output(" invalid_states=");number(docs.invalid_states);output(" guards=");number(docs.guard_checks);output("\r\n");
    if(!HeapFree(GetProcessHeap(),0,doc_data))fail("document fixture cleanup");
    adjacent("m1136_print_device.dll");void *module=LoadLibraryExW(path,NULL,8);if(!module)fail("production DDI load");
    enable_fn enable=(enable_fn)GetProcAddress(module,"DrvEnableDriver");query_fn query=(query_fn)GetProcAddress(module,"DrvQueryDriverInfo");
    if(!enable||!query||!GetProcAddress(module,"DrvDisableDriver"))fail("production exports");
    uint32_t value=0,needed=0;if(!query(1,&value,4,&needed)||value!=1||needed!=4)fail("native usermode query");
    struct pd_enable_data table;if(!enable(0x4000,sizeof(table),&table)||table.c!=10||table.iDriverVersion!=0x30000)fail("native DDI table");
    static const uint16_t gdi_name[]={'G','D','I','3','2','.','d','l','l',0};void *gdi=LoadLibraryExW(gdi_name,NULL,0x800);if(!gdi)fail("system GDI load");
    lock_fn lock=(lock_fn)GetProcAddress(gdi,"EngLockSurface");unlock_fn unlock=(unlock_fn)GetProcAddress(gdi,"EngUnlockSurface");if(!lock||!unlock)fail("system GDI exports");
    probe_gdi(gdi,lock,unlock,"before-display-DC");
    static const uint16_t user_name[]={'U','S','E','R','3','2','.','d','l','l',0};void *user=LoadLibraryExW(user_name,NULL,0x800);if(!user)fail("system USER load");
    getdc_fn getdc=(getdc_fn)GetProcAddress(user,"GetDC");releasedc_fn releasedc=(releasedc_fn)GetProcAddress(user,"ReleaseDC");if(!getdc||!releasedc)fail("display DC exports");
    void *display=getdc(NULL);output("DISPLAY_DC=");number(display!=NULL);output("\r\n");probe_gdi(gdi,lock,unlock,"after-display-DC");
    getbits_fn getbits=(getbits_fn)GetProcAddress(gdi,"GetDIBits");if(!getbits||!display)fail("bitmap readback exports/DC");
    delete_fn delete_surface=(delete_fn)GetProcAddress(gdi,"EngDeleteSurface"),delete_palette=(delete_fn)GetProcAddress(gdi,"EngDeletePalette");
    if(!delete_surface||!delete_palette)fail("resource cleanup exports");
    static const uint16_t port[]={'s','y','n','t','h','e','t','i','c','-','p','o','r','t',0};
    uint32_t offset=12,native_cases=0,hatches=0,readbacks=0,readback_available=1;const unsigned char *first=NULL;
    for(uint32_t index=0;index<160;index++) {
        uint32_t override=word(data+offset+4),n=word(data+offset+8);offset+=12;const unsigned char *dm=data+offset;offset+=n;
        const unsigned char *expected_caps=data+offset,*expected_info=data+offset+304;offset+=604;if(!first)first=dm;if(override)continue;
        void *patterns[6]={0};memset(&caps,0,sizeof(caps));memset(&info,0,sizeof(info));
        void *device=table.pdrvfn[0].pfn.enable_pdev(dm,port,6,patterns,sizeof(caps),&caps,sizeof(info),&info,NULL,NULL,NULL);
        if(!device)fail("native PDEV create");
        if(!same(&caps,expected_caps,280)||!same(&info,expected_info,292)||!info.hpalDefault||info.flGraphicsCaps2)fail("native capabilities");
        for(unsigned p=0;p<6;p++) {
            if(!patterns[p])fail("native hatch handle");
            for(unsigned q=0;q<p;q++)if(patterns[p]==patterns[q])fail("native hatch handle uniqueness");
            if(readback_available) {uint32_t checked=inspect_pattern(getbits,display,patterns[p],p);readbacks+=checked;if(!checked)readback_available=0;}
            hatches++;
        }
        if(table.pdrvfn[4].pfn.enable_surface(device))fail("surface before CompletePDEV");
        table.pdrvfn[1].pfn.disable_pdev(device);native_cases++;
        /* These handles must already be retired. A successful delete here
           both detects and cleans up a production resource leak. */
        for(unsigned p=0;p<6;p++)if(delete_surface(patterns[p]))fail("native hatch cleanup");
        if(delete_palette(info.hpalDefault))fail("native palette cleanup");
    }
    static const uint16_t blank[]={0};
    void *old=table.pdrvfn[0].pfn.enable_pdev(first,port,0,NULL,sizeof(caps),&caps,sizeof(info),&info,NULL,NULL,NULL);
    void *next=table.pdrvfn[0].pfn.enable_pdev(first,blank,0,NULL,sizeof(caps),&caps,sizeof(info),&info,NULL,NULL,NULL);
    if(!old||!next||!table.pdrvfn[3].pfn.reset_pdev(old,next))fail("native ResetPDEV");
    table.pdrvfn[1].pfn.disable_pdev(old);table.pdrvfn[1].pfn.disable_pdev(next);
    if(display&&!releasedc(NULL,display))fail("display DC cleanup");
    if(!FreeLibrary(module)||!FreeLibrary(gdi)||!FreeLibrary(user)||!HeapFree(GetProcessHeap(),0,data))fail("native cleanup");
    output("DDI_NATIVE pdev=");number(native_cases);output(" hatch_bitmaps=");number(hatches);output(" hatch_readbacks=");number(readbacks);output(" retired_handle_checks=560 reset_pairs=1 registered_HDEV=0\r\n");ExitProcess(0);
}
