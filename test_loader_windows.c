/* SPDX-License-Identifier: GPL-2.0-or-later
 * Windows x86 fixture client, built without CRT. No device or driver install.
 * Run only in the complete private synthetic fixture directory.
 */
#include <stdint.h>
#include <stddef.h>
#ifndef M1136_EXPECTED_MASK
#error "Build with reviewed fixture report mask"
#endif
typedef intptr_t (__stdcall *win_proc)(void);
__declspec(dllimport) void * __stdcall LoadLibraryW(const uint16_t *);
__declspec(dllimport) win_proc __stdcall GetProcAddress(void *,const char *);
__declspec(dllimport) int __stdcall FreeLibrary(void *);
__declspec(dllimport) void * __stdcall GetModuleHandleW(const uint16_t *);
__declspec(dllimport) void * __stdcall GetStdHandle(uint32_t);
__declspec(dllimport) int __stdcall WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
__declspec(dllimport) __declspec(noreturn) void __stdcall ExitProcess(uint32_t);
typedef uint32_t (__cdecl *load_call)(uint32_t,uint32_t);
typedef uint32_t (__cdecl *report_call)(void);
typedef void (__cdecl *unload_call)(uint32_t,uint32_t);
typedef const uint32_t * (__cdecl *counts_call)(void);
_Static_assert(sizeof(uintptr_t)==4 && sizeof(win_proc)==4,"Windows x86 procedure representation");
static uintptr_t address(void *module,const char *name) {return (uintptr_t)GetProcAddress(module,name);}

static void write(const char *text) {
    uint32_t n=0,done=0;void *out=GetStdHandle((uint32_t)-11);
    while (text[n]) n++;
    if (!out || out==(void *)(intptr_t)-1 || !WriteFile(out,text,n,&done,NULL) || done!=n) ExitProcess(2);
}
static void expect(int valid,const char *message) {
    if (!valid) {write("FAIL ");write(message);write("\r\n");ExitProcess(1);}
}
static void vector_counts(unsigned expected) {
    void *module=GetModuleHandleW(L"LVKRN15U.DLL");expect(module!=NULL,"vector fixture present");
    counts_call get=(counts_call)address(module,"M1136FixtureCounters");
    expect(get!=NULL,"vector fixture counter entry");const uint32_t *counts=get();
    expect(counts && counts[0]==expected && counts[1]==expected && counts[2]==0,"908-byte vector scratch identity/lifetime");
}
void __cdecl m1136_fixture_main(void) {
    void *dll=LoadLibraryW(L"m1136_loader_compat.dll");expect(dll!=NULL,"lifecycle DLL load");
    load_call load=(load_call)address(dll,"?LoadLibraries@LBase@@SAIII@Z");
    report_call report=(report_call)address(dll,"?GetLoadedLibraries@LBase@@SAIXZ");
    unload_call unload=(unload_call)address(dll,"?UnloadLibraries@LBase@@SAXII@Z");
    expect(load && report && unload,"all lifecycle names present");
    expect((uintptr_t)load==address(dll,(const char *)(uintptr_t)2977),"load ordinal alias");
    expect((uintptr_t)report==address(dll,(const char *)(uintptr_t)2104),"report ordinal alias");
    expect((uintptr_t)unload==address(dll,(const char *)(uintptr_t)4260),"unload ordinal alias");
    expect(report()==0,"initial process-global state");
    expect(load(UINT32_MAX,UINT32_MAX)==M1136_EXPECTED_MASK,"all synthetic DLLs load");vector_counts(1);
    expect(load(0,0)==M1136_EXPECTED_MASK,"zero-mask call still invokes existing vector pair");vector_counts(2);
    expect(load(UINT32_MAX,UINT32_MAX)==M1136_EXPECTED_MASK,"repeat requests");vector_counts(3);
    unload(UINT32_MAX,UINT32_MAX);expect(report()==M1136_EXPECTED_MASK,"first unload retains second request");vector_counts(3);
    unload(UINT32_MAX,UINT32_MAX);expect(report()==0,"last request clears reported state");
    expect(GetModuleHandleW(L"LVKRN15U.DLL")==NULL,"actual vector OS reference released");
    expect(load(8,8)==0 && GetModuleHandleW(L"LTIMGEFX15U.DLL")!=NULL,"image-effects report omission");
    expect(GetModuleHandleW(L"LTIMGCOR15U.DLL")==NULL,"cross-source module remains absent");
    unload(8,8);expect(GetModuleHandleW(L"LTIMGEFX15U.DLL")==NULL,"image-effects OS reference released");
    expect(load(0x200000,0)==0 && GetModuleHandleW(L"LTNTF15U.DLL")!=NULL,"NITF report omission");
    unload(0x200000,0);expect(GetModuleHandleW(L"LTNTF15U.DLL")==NULL,"NITF OS reference released");
    expect(FreeLibrary(dll)!=0,"lifecycle DLL release");
    write("{\"result\":\"passed\",\"profile\":\"synthetic-windows-x86-lifecycle\"}\r\n");ExitProcess(0);
}
