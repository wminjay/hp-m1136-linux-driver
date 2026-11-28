/* SPDX-License-Identifier: GPL-2.0-or-later
 * Direct exported-ABI client, without DSM registration or hardware acquisition.
 */
#include "twain_core.h"
#if defined(_M_IX86)
/* Aggregate zero-initialization can lower to memset when SSE is disabled.
 * Keep this freestanding diagnostic client independent of any CRT DLL. */
void * __cdecl memset(void *target,int value,size_t count) {
    volatile unsigned char *out=target;
    for(size_t i=0;i<count;i++)out[i]=(unsigned char)value;
    return target;
}
#endif

typedef intptr_t (__stdcall *win_proc)(void);
__declspec(dllimport) void * __stdcall LoadLibraryW(const uint16_t *);
__declspec(dllimport) win_proc __stdcall GetProcAddress(void *,const char *);
__declspec(dllimport) int __stdcall FreeLibrary(void *);
__declspec(dllimport) void * __stdcall GlobalLock(void *);
__declspec(dllimport) int __stdcall GlobalUnlock(void *);
__declspec(dllimport) void * __stdcall GlobalFree(void *);
__declspec(dllimport) void * __stdcall GetStdHandle(uint32_t);
__declspec(dllimport) int __stdcall WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
__declspec(dllimport) __declspec(noreturn) void __stdcall ExitProcess(uint32_t);
typedef uint16_t (__stdcall *entry)(const struct tw_identity *,uint32_t,uint16_t,uint16_t,void *);
static void write(const char *p) {
    uint32_t n=0,done=0;while(p[n])n++;
    if(!WriteFile(GetStdHandle((uint32_t)-11),p,n,&done,NULL) || done!=n)ExitProcess(2);
}
static void expect(int value,const char *message) {
    if(!value) {write("FAIL ");write(message);write("\r\n");ExitProcess(1);}
}
void __cdecl m1136_twain_test_main(void) {
    void *module=LoadLibraryW(L"m1136_twain_partial.ds");expect(module!=NULL,"load partial DS");
    entry ds=(entry)(uintptr_t)GetProcAddress(module,"DS_Entry");expect(ds!=NULL,"DS_Entry name");
    expect((uintptr_t)ds==(uintptr_t)GetProcAddress(module,(const char *)(uintptr_t)1),"ordinal alias");
    struct tw_identity app={0},source={0},other={0};app.id=42;source.id=77;other.id=43;
    expect(ds(&app,1,3,1,&source)==0 && source.protocol_major==1 && source.protocol_minor==9 && source.groups==3,"identity layout");
    source.id=77;expect(ds(&app,1,3,TWC_OPENDS,&source)==0,"open logical session");
    struct tw_setup_memory setup={0};expect(ds(&app,1,6,1,&setup)==0 && setup.minimum==16384 &&
        setup.maximum==0x7fffffff && setup.preferred==0x200000,"setup memory");
    struct tw_capability cap={0x102,4,NULL};expect(ds(&app,1,1,1,&cap)==0 && cap.container==4 && cap.handle,"returned unit enumeration owner");
    const unsigned char *enumeration=GlobalLock(cap.handle);expect(enumeration!=NULL,"lock unit enumeration");
    expect(enumeration[0]==1 && enumeration[1]==0 && enumeration[2]==6 && !enumeration[3] && !enumeration[4] && !enumeration[5],"six signed-16 unit values");
    for(unsigned i=0;i<6;i++)expect(enumeration[14+2*i]==i && !enumeration[15+2*i],"unit item value");
    (void)GlobalUnlock(cap.handle);expect(GlobalFree(cap.handle)==NULL,"application frees returned container");
    cap=(struct tw_capability){0x102,5,NULL};expect(ds(&app,1,1,TWC_GETCURRENT,&cap)==0 && cap.container==5,"unit current container");
    struct tw_onevalue *value=GlobalLock(cap.handle);expect(value && value->type==4 && value->item==0,"default inch units");
    value->type=7;value->item=1;(void)GlobalUnlock(cap.handle);
    expect(ds(&app,1,1,TWC_SET,&cap)==0,"legacy ONEVALUE unit type ignored");expect(GlobalFree(cap.handle)==NULL,"application keeps SET input ownership");
    cap=(struct tw_capability){0x1111,0,NULL};expect(ds(&app,1,1,TWC_GETCURRENT,&cap)==0,"centimeter physical width");
    value=GlobalLock(cap.handle);expect(value && value->type==7 && (uint16_t)value->item==21 && (value->item>>16)==38667,"centimeter FIX32 width");
    (void)GlobalUnlock(cap.handle);expect(GlobalFree(cap.handle)==NULL,"free width container");
    cap=(struct tw_capability){0x102,5,NULL};expect(ds(&app,1,1,TWC_RESET,&cap)==0,"reset units");
    value=GlobalLock(cap.handle);expect(value && value->type==4 && value->item==0,"reset inch value");
    (void)GlobalUnlock(cap.handle);expect(GlobalFree(cap.handle)==NULL,"free reset container");
    struct tw_status status={0};expect(ds(&app,99,1,1,NULL)==1,"unsupported group fails");
    expect(ds(&other,1,8,1,&status)==1,"foreign caller rejected");
    expect(ds(&app,1,8,1,&status)==0 && status.condition==9 && status.reserved==0,"error preserved for owner");
    expect(ds(&app,1,8,1,&status)==0 && status.condition==0,"condition consumed");
    struct tw_ui ui={0};expect(ds(&app,1,9,TWC_ENABLEDS,&ui)==1,"unbound source cannot acquire");
    expect(ds(&app,1,8,1,&status)==0 && status.condition==3,"NODS instead of fabricated image");
    struct tw_palette8 palette;expect(ds(&app,2,TWC_PALETTE8,TWC_GET,&palette)==0 && palette.count==256 && !palette.type,"initialized web palette");
    for(unsigned i=0;i<256;i++)expect(!palette.colors[i].index &&
        palette.colors[i].blue==(i<216?(i%6)*51:0) && palette.colors[i].green==(i<216?((i/6)%6)*51:0) &&
        palette.colors[i].red==(i<216?(i/36)*51:0),"web palette colors");
    expect(ds(&app,2,TWC_PALETTE8,TWC_GETDEFAULT,&palette)==1,"palette default message unsupported");
    expect(ds(&app,1,8,TWC_GET,&status)==0 && !status.condition,"palette unsupported condition zero");
    expect(ds(&app,1,3,TWC_CLOSEDS,NULL)==0,"close logical session");
    expect(FreeLibrary(module)!=0,"free partial DS");
#if defined(_M_X64)
    write("{\"result\":\"passed\",\"profile\":\"unbound-twain-x64-frontend\"}\r\n");
#else
    write("{\"result\":\"passed\",\"profile\":\"unbound-twain-x86-frontend\"}\r\n");
#endif
    ExitProcess(0);
}
