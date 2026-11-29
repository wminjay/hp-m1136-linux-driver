/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Exercise the installed source through DSM without enabling acquisition. */
#include "twain_core.h"

#define WIN_IMPORT __declspec(dllimport)
typedef intptr_t (__stdcall *win_proc)(void);
WIN_IMPORT void * __stdcall LoadLibraryExW(const wchar_t *,void *,uint32_t);
WIN_IMPORT win_proc __stdcall GetProcAddress(void *,const char *);
WIN_IMPORT int __stdcall FreeLibrary(void *);
WIN_IMPORT void * __stdcall GetConsoleWindow(void);
WIN_IMPORT void * __stdcall GlobalLock(void *);
WIN_IMPORT int __stdcall GlobalUnlock(void *);
WIN_IMPORT void * __stdcall GlobalFree(void *);
WIN_IMPORT size_t __stdcall GlobalSize(void *);
WIN_IMPORT void * __stdcall GetStdHandle(uint32_t);
WIN_IMPORT int __stdcall WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
WIN_IMPORT __declspec(noreturn) void __stdcall ExitProcess(uint32_t);

typedef uint16_t (__stdcall *dsm_entry)(struct tw_identity *,const struct tw_identity *,
                                      uint32_t,uint16_t,uint16_t,void *);
enum { DAT_PARENT=4, MSG_GETFIRST=4, MSG_GETNEXT=5, MSG_OPENDSM=0x301, MSG_CLOSEDSM=0x302,
       TWRC_ENDOFLIST=7, CAP_XFERCOUNT=1, TWON_ONEVALUE=5, TWTY_INT16=1,
       LOAD_LIBRARY_SEARCH_APPLICATION_DIR=0x200, LOAD_LIBRARY_SEARCH_SYSTEM32=0x800,
       DF_APP2=0x20000000 };

void * __cdecl memset(void *target,int value,size_t count) {
    volatile unsigned char *out=target;
    for(size_t i=0;i<count;i++)out[i]=(unsigned char)value;
    return target;
}
void * __cdecl memcpy(void *target,const void *source,size_t count) {
    volatile unsigned char *out=target;
    const unsigned char *in=source;
    for(size_t i=0;i<count;i++)out[i]=in[i];
    return target;
}

static int out(const char *text) {
    uint32_t count=0,wrote=0;
    while(text[count])count++;
    return WriteFile(GetStdHandle((uint32_t)-11),text,count,&wrote,NULL) && wrote==count;
}

static int field_equal(const char actual[34],const char *expected) {
    for(size_t i=0;i<34;i++) {
        if(actual[i]!=expected[i])return 0;
        if(!expected[i])return 1;
    }
    return 0;
}

static void report_failure(const char *stage,const char *cleanup) {
    out("FAIL ");out(stage);out("\r\n");
    if(cleanup) {out("CLEANUP-FAIL ");out(cleanup);out("\r\n");}
}

static unsigned probe(void) {
    void *dsm=NULL,*parent=GetConsoleWindow();
    struct tw_identity app={0},selected={0},current={0};
    struct tw_capability capability={CAP_XFERCOUNT,0,NULL};
    int opened_dsm=0,opened_source=0,owns_capability=0;
    unsigned matches=0;
    dsm_entry entry=NULL;
    const char *stage="console parent",*cleanup=NULL;
    if(!parent)goto done;
    stage="load TWAINDSM.dll";
    dsm=LoadLibraryExW(L"TWAINDSM.dll",NULL,
                       LOAD_LIBRARY_SEARCH_APPLICATION_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
    if(!dsm)goto done;
    stage="resolve DSM_Entry";
    entry=(dsm_entry)(uintptr_t)GetProcAddress(dsm,"DSM_Entry");
    if(!entry)goto done;
    app.version.major=1;app.version.language=13;app.version.country=1;
    app.protocol_major=2;app.protocol_minor=4;
    app.groups=DF_APP2|TWC_CONTROL|TWC_IMAGE;
    memcpy(app.manufacturer,"M1136 Driver Research",sizeof("M1136 Driver Research"));
    memcpy(app.product,"M1136 DSM acceptance",sizeof("M1136 DSM acceptance"));
    stage="MSG_OPENDSM";
    if(entry(&app,NULL,TWC_CONTROL,DAT_PARENT,MSG_OPENDSM,&parent)!=TWC_SUCCESS)goto done;
    opened_dsm=1;

    stage="enumerate the independent source";
    uint16_t message=MSG_GETFIRST,code=TWC_FAILURE;
    for(unsigned i=0;i<256;i++) {
        code=entry(&app,NULL,TWC_CONTROL,TWC_IDENTITY,message,&current);
        if(code!=TWC_SUCCESS)break;
        if(field_equal(current.manufacturer,"m1136-reimplementation") &&
           field_equal(current.family,"M1136 independent flatbed") &&
           field_equal(current.product,"Independent M1136 capture")) {
            selected=current;
            matches++;
        }
        message=MSG_GETNEXT;
    }
    if(code!=TWRC_ENDOFLIST || matches!=1)goto done;
    stage="MSG_OPENDS";
    if(entry(&app,NULL,TWC_CONTROL,TWC_IDENTITY,TWC_OPENDS,&selected)!=TWC_SUCCESS)goto done;
    opened_source=1;

    stage="CAP_XFERCOUNT GETCURRENT";
    if(entry(&app,&selected,TWC_CONTROL,TWC_CAPABILITY,TWC_GETCURRENT,&capability)!=TWC_SUCCESS)goto done;
    owns_capability=capability.handle!=NULL;
    if(!capability.handle || capability.container!=TWON_ONEVALUE ||
       GlobalSize(capability.handle)<sizeof(struct tw_onevalue))goto done;
    const struct tw_onevalue *current_count=GlobalLock(capability.handle);
    if(!current_count)goto done;
    int valid_count=current_count->type==TWTY_INT16 && current_count->item==UINT32_MAX;
    GlobalUnlock(capability.handle);
    if(valid_count)stage=NULL;

done:
    if(owns_capability && GlobalFree(capability.handle)!=NULL)cleanup="free CAP_XFERCOUNT";
    if(opened_source && entry(&app,NULL,TWC_CONTROL,TWC_IDENTITY,TWC_CLOSEDS,&selected)!=TWC_SUCCESS)
        cleanup="MSG_CLOSEDS";
    if(opened_dsm && entry(&app,NULL,TWC_CONTROL,DAT_PARENT,MSG_CLOSEDSM,&parent)!=TWC_SUCCESS)
        cleanup="MSG_CLOSEDSM";
    if(dsm && !FreeLibrary(dsm))cleanup="free TWAINDSM.dll";
    if(stage || cleanup) {
        report_failure(stage ? stage : "DSM teardown",cleanup);
        return 1;
    }
    return out("PASS Independent M1136 capture, CAP_XFERCOUNT=-1, source and DSM closed\r\n") ? 0 : 2;
}

void __cdecl m1136_twain_dsm_probe_main(void) {
    ExitProcess(probe());
}
