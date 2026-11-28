/* SPDX-License-Identifier: GPL-2.0-or-later. No GDI+ call or image in this probe. */
#include "image_filter_win32.h"
int _fltused=0;
__declspec(dllimport) void *IMF_CALL LoadLibraryW(const uint16_t *);
__declspec(dllimport) void *IMF_CALL GetProcAddress(void *,const char *);
__declspec(dllimport) int IMF_CALL FreeLibrary(void *);
__declspec(dllimport) void IMF_CALL ExitProcess(uint32_t);
__declspec(dllimport) void *IMF_CALL GetStdHandle(uint32_t);
__declspec(dllimport) int IMF_CALL WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
typedef int32_t (__cdecl *tone_entry)(uint32_t,int32_t,int32_t,struct imf_tone *);
typedef int32_t (__cdecl *geometry_entry)(const struct imf_request *,uint32_t,uint32_t,struct imf_geometry *);
typedef int32_t (IMF_CALL *process_entry)(struct imf_state *,const struct imf_request *,struct imf_stream *,struct imf_stream *,uint64_t *);
typedef int32_t (IMF_CALL *close_entry)(struct imf_state *);
void imf_probe_main(void) {
    void *module=LoadLibraryW(L"m1136_image_filter_core_partial.dll");if(!module) {ExitProcess(2);return;}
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
    if(!FreeLibrary(module)) {ExitProcess(3);return;}
    if(!pass) {ExitProcess(1);return;}
    const char text[]="{\"result\":\"passed\",\"profile\":\"partial-image-filter-core-ABI\"}\r\n";uint32_t actual=0;
    if(!WriteFile(GetStdHandle((uint32_t)-11),text,sizeof(text)-1,&actual,NULL) || actual!=sizeof(text)-1) {ExitProcess(4);return;}ExitProcess(0);
}
