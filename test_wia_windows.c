/* SPDX-License-Identifier: GPL-2.0-or-later. Invalid-input ABI probe only. */
#include "wia_services_win32.h"
__declspec(dllimport) void *WA_CALL LoadLibraryW(const uint16_t *);
__declspec(dllimport) void *WA_CALL GetProcAddress(void *,const char *);
__declspec(dllimport) int WA_CALL FreeLibrary(void *);
__declspec(dllimport) void *WA_CALL GetStdHandle(uint32_t);
__declspec(dllimport) int WA_CALL WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
__declspec(dllimport) void WA_CALL ExitProcess(uint32_t);
typedef int32_t (WA_CALL *validate_entry)(struct wa_state *,void *,void *,int32_t,uint32_t,const struct wa_propspec *,int32_t *);
void m1136_wia_probe_main(void) {
    const char file[]="m1136_wia_properties_partial.dll";uint16_t path[sizeof(file)];
    for(unsigned i=0;i<sizeof(file);i++)path[i]=(unsigned char)file[i];
    void *module=LoadLibraryW(path);if(!module) {ExitProcess(2);return;}
    validate_entry entry=(validate_entry)GetProcAddress(module,"M1136WiaValidate");
    if(!entry) {FreeLibrary(module);ExitProcess(3);return;}
    struct wa_state state={0};struct wa_propspec spec={1,{.id=0x1802}};int32_t error=0x12345678;
    int pass=entry(&state,NULL,NULL,0,1,&spec,&error)==WA_INVALIDARG && error==0x12345678;
    pass=pass && entry(&state,NULL,(void *)1,0,0,&spec,&error)==WA_INVALIDARG && error==0x12345678;
    pass=pass && entry(NULL,NULL,NULL,0,0,NULL,NULL)==WA_INVALIDARG && !state.blocked && !state.feeder;
    if(!FreeLibrary(module)) {ExitProcess(5);return;}
    if(!pass) {ExitProcess(4);return;}
    const char message[]="{\"result\":\"passed\",\"profile\":\"partial-wia-invalid-input-abi\"}\r\n";uint32_t count=0;
    if(!WriteFile(GetStdHandle((uint32_t)-11),message,sizeof(message)-1,&count,NULL) || count!=sizeof(message)-1) {ExitProcess(6);return;}
    ExitProcess(0);
}
