/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic file fixture runner.
 * Loads only the independent receiver DLL; no spooler/device/registry I/O.
 */
#include "test_print_zimf_cases.h"
#define IMP __declspec(dllimport)
#define CALL __stdcall
IMP uint32_t CALL GetModuleFileNameW(void *,uint16_t *,uint32_t);
IMP void *CALL LoadLibraryExW(const uint16_t *,void *,uint32_t);
IMP void *CALL GetProcAddress(void *,const char *);
IMP int CALL FreeLibrary(void *);
IMP void CALL ExitProcess(uint32_t);
IMP void *CALL GetStdHandle(uint32_t);
IMP void *CALL GetProcessHeap(void);
IMP void *CALL HeapAlloc(void *,uint32_t,size_t);
IMP int CALL HeapFree(void *,uint32_t,void *);
IMP void *CALL CreateFileW(const uint16_t *,uint32_t,uint32_t,void *,uint32_t,uint32_t,void *);
IMP int CALL ReadFile(void *,void *,uint32_t,uint32_t *,void *);
IMP int CALL WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
IMP int CALL CloseHandle(void *);
static void *input;
static uint16_t path[1024];
void __cdecl print_zimf_test_main(void);
static void (__cdecl *volatile anchor)(void)=print_zimf_test_main;
void *__cdecl memset(void *p,int v,size_t n) {volatile unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=(unsigned char)v;return p;}
void *__cdecl memcpy(void *d,const void *s,size_t n) {volatile unsigned char *a=d;const volatile unsigned char *b=s;for(size_t i=0;i<n;i++)a[i]=b[i];return d;}
static void output(const char *s) {
    uint32_t n=0,done=0;while(s[n])n++;
    if(!WriteFile(GetStdHandle((uint32_t)-11),s,n,&done,NULL) || done!=n)ExitProcess(90);
}
static void number(uint32_t n) {
    char b[12];unsigned i=0;do {b[i++]=(char)('0'+n%10);n/=10;}while(n);
    for(unsigned j=0;j<i/2;j++){char t=b[j];b[j]=b[i-1-j];b[i-1-j]=t;}b[i]=0;output(b);
}
static void fail(uint32_t rc,const char *stage) {output("FAIL ");output(stage);output(" code=");number(rc);output("\r\n");ExitProcess(rc?rc:1);}
static void adjacent(const char *name) {
    uint32_t n=GetModuleFileNameW(NULL,path,1024);if(!n || n>=1024)fail(2,"module path");
    while(n && path[n-1]!='\\' && path[n-1]!='/')n--;if(!n)fail(3,"module directory");
    while(*name) {if(n>=1023)fail(4,"path length");path[n++]=(unsigned char)*name++;}path[n]=0;
}
static uint32_t read_bytes(void *p,uint32_t n) {
    unsigned char *b=p;uint32_t total=0;
    while(total<n) {uint32_t got=0;if(!ReadFile(input,b+total,n-total,&got,NULL) || !got)return 0;total+=got;}return 1;
}
static void *allocate(uint32_t n) {return HeapAlloc(GetProcessHeap(),0,n?n:1);}
static void release(void *p) {if(!HeapFree(GetProcessHeap(),0,p))ExitProcess(90);}
void __cdecl print_zimf_test_main(void) {
    if(!anchor)fail(5,"image anchor");
    adjacent("m1136_zimf_receiver.dll");void *module=LoadLibraryExW(path,NULL,8);if(!module)fail(6,"codec load");
    struct fz_api api={0};
    api.create=(void *)GetProcAddress(module,"pz_create");
    api.destroy=(void *)GetProcAddress(module,"pz_destroy");
    api.write=(void *)GetProcAddress(module,"pz_write");
    api.finish=(void *)GetProcAddress(module,"pz_finish");
    api.abort=(void *)GetProcAddress(module,"pz_abort");
    api.status=(void *)GetProcAddress(module,"pz_status");
    api.vector=(void *)GetProcAddress(module,"pz_vector");
    api.next=(void *)GetProcAddress(module,"pz_tag_next");
    api.find=(void *)GetProcAddress(module,"pz_tag_find");
    api.uint_value=(void *)GetProcAddress(module,"pz_tag_uint");
    api.int_value=(void *)GetProcAddress(module,"pz_tag_int");
    api.raster=(void *)GetProcAddress(module,"pz_raster24");
    api.read=read_bytes;api.allocate=allocate;api.release=release;
    if(!api.create || !api.destroy || !api.write || !api.finish || !api.abort || !api.status || !api.vector || !api.next || !api.find || !api.uint_value || !api.int_value || !api.raster)fail(7,"receiver exports");
    adjacent("cases.bin");input=CreateFileW(path,0x80000000,1,NULL,3,0x80,NULL);
    if(input==(void *)(intptr_t)-1)fail(8,"synthetic fixture open");
    struct fz_result r;uint32_t rc=fz_cases(&api,&r);if(rc)fail(rc,"fixture comparison");
    unsigned char extra;uint32_t got=0;
    if(!ReadFile(input,&extra,1,&got,NULL) || got || !CloseHandle(input) || !FreeLibrary(module))fail(9,"EOF or cleanup");
    output("{\"result\":\"passed\"");
    output(",\"documents\":");number(r.documents);
    output(",\"streams\":");number(r.streams);
    output(",\"records\":");number(r.records);
    output(",\"rasters\":");number(r.rasters);
    output(",\"tags\":");number(r.tags);
    output(",\"bridges\":");number(r.bridges);
    output(",\"bridge_pages\":");number(r.bridge_pages);
    output(",\"rejections\":");number(r.rejections);
    output(",\"contracts\":");number(r.contracts);
    output(",\"guards\":");number(r.guards);
    output("}\r\n");ExitProcess(0);
}
