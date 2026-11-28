/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic file fixture runner.
 * Loads only the adjacent native codec DLL; no spooler/device/registry I/O.
 */
#include "test_print_jbig_cases.h"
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
void __cdecl print_jbig_test_main(void);
static void (__cdecl *volatile anchor)(void)=print_jbig_test_main;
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
static int read_bytes(void *p,uint32_t n) {
    unsigned char *b=p;uint32_t total=0;
    while(total<n) {uint32_t got=0;if(!ReadFile(input,b+total,n-total,&got,NULL) || !got)return 0;total+=got;}return 1;
}
static void *allocate(uint32_t n) {return HeapAlloc(GetProcessHeap(),0,n?n:1);}
static int release(void *p) {return HeapFree(GetProcessHeap(),0,p);}
void __cdecl print_jbig_test_main(void) {
    if(!anchor)fail(5,"image anchor");
    adjacent("m1136_jbig_partial.dll");void *module=LoadLibraryExW(path,NULL,8);if(!module)fail(6,"codec load");
    struct jb_test_api api={0};
    api.start=(void *)GetProcAddress(module,"JBIG_Start");api.extended=(void *)GetProcAddress(module,"JBIG_StartEx");
    api.write=(void *)GetProcAddress(module,"JBIG_Write");api.end=(void *)GetProcAddress(module,"JBIG_End");
    api.read=read_bytes;api.allocate=allocate;api.release=release;
    if(!api.start || !api.extended || !api.write || !api.end)fail(7,"stream exports");
    adjacent("cases.bin");input=CreateFileW(path,0x80000000,1,NULL,3,0x80,NULL);
    if(input==(void *)(intptr_t)-1)fail(8,"synthetic fixture open");
    struct jb_test_result r;uint32_t rc=jb_test_cases(&api,&r);if(rc)fail(rc,"fixture comparison");
    unsigned char extra;uint32_t got=0;
    if(!ReadFile(input,&extra,1,&got,NULL) || got || !CloseHandle(input) || !FreeLibrary(module))fail(9,"EOF or cleanup");
    output("{\"result\":\"passed\",\"cases\":");number(r.cases);output(",\"writes\":");number(r.writes);
    output(",\"callbacks\":");number(r.callbacks);output(",\"output_bytes\":");number(r.output_bytes);
    output(",\"rejected\":");number(r.rejected);output("}\r\n");ExitProcess(0);
}
