/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Exercise the installed source through DSM. Image transfer requires an output path. */
#include "twain_core.h"

#define WIN_IMPORT __declspec(dllimport)
typedef intptr_t (__stdcall *win_proc)(void);
WIN_IMPORT void * __stdcall LoadLibraryExW(const wchar_t *,void *,uint32_t);
WIN_IMPORT win_proc __stdcall GetProcAddress(void *,const char *);
WIN_IMPORT int __stdcall FreeLibrary(void *);
WIN_IMPORT void * __stdcall GetConsoleWindow(void);
WIN_IMPORT uint32_t __stdcall GetEnvironmentVariableW(const wchar_t *,wchar_t *,uint32_t);
WIN_IMPORT uint32_t __stdcall GetFileAttributesW(const wchar_t *);
WIN_IMPORT uint32_t __stdcall GetLastError(void);
WIN_IMPORT uint32_t __stdcall GetTickCount(void);
WIN_IMPORT void __stdcall Sleep(uint32_t);
WIN_IMPORT void * __stdcall GlobalAlloc(uint32_t,size_t);
WIN_IMPORT void * __stdcall GlobalLock(void *);
WIN_IMPORT int __stdcall GlobalUnlock(void *);
WIN_IMPORT void * __stdcall GlobalFree(void *);
WIN_IMPORT size_t __stdcall GlobalSize(void *);
WIN_IMPORT void * __stdcall GetStdHandle(uint32_t);
WIN_IMPORT int __stdcall WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
WIN_IMPORT void * __stdcall CreateFileW(const wchar_t *,uint32_t,uint32_t,void *,uint32_t,uint32_t,void *);
WIN_IMPORT int __stdcall CloseHandle(void *);
WIN_IMPORT int __stdcall DeleteFileW(const wchar_t *);
WIN_IMPORT __declspec(noreturn) void __stdcall ExitProcess(uint32_t);
struct win_message {void *window;uint32_t message;uintptr_t wparam;intptr_t lparam;uint32_t time;int32_t x,y;uint32_t reserved;};
WIN_IMPORT void * __stdcall CreateWindowExW(uint32_t,const wchar_t *,const wchar_t *,uint32_t,
    int32_t,int32_t,int32_t,int32_t,void *,void *,void *,void *);
WIN_IMPORT int __stdcall DestroyWindow(void *);
WIN_IMPORT int __stdcall PeekMessageW(struct win_message *,void *,uint32_t,uint32_t,uint32_t);
WIN_IMPORT int __stdcall TranslateMessage(const struct win_message *);
WIN_IMPORT intptr_t __stdcall DispatchMessageW(const struct win_message *);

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

static void report_value(const char *label,uint16_t value) {
    const char digits[]="0123456789abcdef";
    char text[9]={'0','x',0,0,0,0,'\r','\n',0};
    for(unsigned n=0;n<4;n++)text[2+n]=digits[(value>>(12-4*n))&15];
    out(label);out(text);
}

static int set_one(dsm_entry entry,struct tw_identity *app,struct tw_identity *source,uint16_t cap,
                   uint16_t type,uint32_t value) {
    void *handle=GlobalAlloc(2,sizeof(struct tw_onevalue));
    if(!handle)return 0;
    struct tw_onevalue *one=GlobalLock(handle);
    uint16_t rc=TWC_FAILURE;
    if(one) {
        one->type=type;one->item=value;GlobalUnlock(handle);
        struct tw_capability capability={cap,TWON_ONEVALUE,handle};
        rc=entry(app,source,TWC_CONTROL,TWC_CAPABILITY,TWC_SET,&capability);
    }
    return GlobalFree(handle)==NULL && rc==TWC_SUCCESS;
}

static int wait_ready(dsm_entry entry,struct tw_identity *app,struct tw_identity *source) {
    uint32_t start=GetTickCount();
    while(GetTickCount()-start<200000u) {
        struct win_message message;
        if(!PeekMessageW(&message,NULL,0,0,1)) {Sleep(10);continue;}
        if(message.message==0x12)return 0; /* WM_QUIT */
        struct tw_event event={&message,0};
        uint16_t rc=entry(app,source,TWC_CONTROL,TWC_EVENT,TWC_PROCESSEVENT,&event);
        if(rc==TWC_DSEVENT) {
            if(event.message==TWC_XFERREADY)return 1;
            if(event.message==0x102 || event.message==0x103)return 0;
        } else if(rc==TWC_NOTDSEVENT) {
            TranslateMessage(&message);DispatchMessageW(&message);
        } else return 0;
    }
    return 0;
}

static uint32_t le32(const unsigned char *p) {
    return p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static void put32(unsigned char *p,uint32_t value) {
    for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(value>>(8*i));
}
static int fixture_pixels(const unsigned char *pixels,const struct tw_image_info *info) {
    static const unsigned char expected[]={
        71,41,11,81,51,21,91,61,31,0,0,0,
        70,40,10,80,50,20,90,60,30,0,0,0
    };
    if(info->width!=3 || info->height!=2 || info->x_dpi.whole!=150 || info->y_dpi.whole!=150 ||
       info->x_dpi.fraction || info->y_dpi.fraction)return 0;
    for(unsigned i=0;i<sizeof(expected);i++)if(pixels[i]!=expected[i])return 0;
    return 1;
}

static int write_bitmap(const wchar_t *path,const unsigned char *dib,size_t capacity,
                        const struct tw_image_info *info,int fixture) {
    if(capacity<40 || info->width<1 || info->width>2000 || info->height<1 || info->height>2000 ||
       info->bits_per_pixel!=24 || le32(dib)!=40 || le32(dib+4)!=(uint32_t)info->width ||
       le32(dib+8)!=(uint32_t)info->height || le32(dib+12)!=0x00180001u || le32(dib+16)!=0)return 0;
    uint32_t pixels=(((uint32_t)info->width*3+3)&~3u)*(uint32_t)info->height;
    if(capacity<40u+pixels || le32(dib+20)!=pixels || le32(dib+32)!=0)return 0;
    if(fixture && !fixture_pixels(dib+40,info))return 0;
    unsigned char header[14]={'B','M'};put32(header+2,54+pixels);put32(header+10,54);
    void *file=CreateFileW(path,0x40000000u,0,NULL,1,0x80,NULL); /* CREATE_NEW */
    if((intptr_t)file==-1)return 0;
    uint32_t wrote=0;
    int valid=WriteFile(file,header,sizeof(header),&wrote,NULL) && wrote==sizeof(header) &&
              WriteFile(file,dib,40+pixels,&wrote,NULL) && wrote==40+pixels;
    if(!CloseHandle(file))valid=0;
    if(!valid)(void)DeleteFileW(path);
    return valid;
}

static int end_transfer(dsm_entry entry,struct tw_identity *app,struct tw_identity *source,
                        struct tw_pending *pending) {
    uint16_t rc=entry(app,source,TWC_CONTROL,TWC_PENDING,TWC_ENDXFER,pending);
    if(rc!=TWC_SUCCESS) {report_value("ENDXFER return ",rc);return 0;}
    if(pending->count!=UINT16_MAX) {
        if(pending->count)report_value("ENDXFER pending count ",pending->count);
        return pending->count==0;
    }

    /* The streaming source can complete a page before it has read EndJob. */
    uint32_t start=GetTickCount();
    while(GetTickCount()-start<15000u) {
        struct win_message message;
        if(PeekMessageW(&message,NULL,0,0,1)) {
            if(message.message==0x12)return 0;
            struct tw_event event={&message,0};
            rc=entry(app,source,TWC_CONTROL,TWC_EVENT,TWC_PROCESSEVENT,&event);
            if(rc==TWC_NOTDSEVENT) {TranslateMessage(&message);DispatchMessageW(&message);}
            else if(rc!=TWC_DSEVENT) {report_value("EndJob event return ",rc);return 0;}
        }
        rc=entry(app,source,TWC_CONTROL,TWC_PENDING,TWC_GET,pending);
        if(rc!=TWC_SUCCESS) {
            struct tw_status status={0};
            if(rc!=TWC_FAILURE ||
               entry(app,source,TWC_CONTROL,TWC_STATUS,TWC_GET,&status)!=TWC_SUCCESS ||
               status.condition!=TWC_CC_OPERATIONERROR) {
                report_value("Pending GET return ",rc);
                report_value("Pending GET condition ",status.condition);
                return 0;
            }
            /* The source can report OPERATIONERROR while EndJob is still in flight. */
            Sleep(10);continue;
        }
        if(pending->count==0) {
            rc=entry(app,source,TWC_CONTROL,TWC_PENDING,TWC_ENDXFER,pending);
            if(rc!=TWC_SUCCESS)report_value("Final ENDXFER return ",rc);
            return rc==TWC_SUCCESS && pending->count==0;
        }
        if(pending->count!=UINT16_MAX) {report_value("Unexpected pending count ",pending->count);return 0;}
        Sleep(10);
    }
    out("Timed out waiting for EndJob\r\n");return 0;
}

static const char *capture(dsm_entry entry,struct tw_identity *app,struct tw_identity *source,void *window,
                           const wchar_t *path,int fixture,const char **cleanup) {
    if(!set_one(entry,app,source,CAP_XFERCOUNT,TWTY_INT16,1) ||
       !set_one(entry,app,source,0x101,4,2) || !set_one(entry,app,source,0x103,4,0))return "configure one native RGB transfer";
    if(fixture) {
        struct tw_image_layout layout={0};
        layout.frame.right.fraction=(200u*65536u+500u)/1000u;
        layout.frame.bottom.fraction=(140u*65536u+500u)/1000u;
        if(!set_one(entry,app,source,0x102,4,0) ||
           !set_one(entry,app,source,0x1118,7,150) || !set_one(entry,app,source,0x1119,7,150) ||
           entry(app,source,TWC_IMAGE,TWC_IMAGE_LAYOUT,TWC_SET,&layout)!=TWC_SUCCESS)
            return "configure USB fixture scan frame";
    }
    struct tw_ui ui={0,0,window};
    if(entry(app,source,TWC_CONTROL,TWC_UI,TWC_ENABLEDS,&ui)!=TWC_SUCCESS)return "MSG_ENABLEDS";
    const char *stage="MSG_XFERREADY";
    struct tw_pending pending={0};
    if(wait_ready(entry,app,source)) {
        stage="DAT_IMAGEINFO";
        struct tw_image_info info={0};
        if(entry(app,source,TWC_IMAGE,TWC_IMAGE_INFO,TWC_GET,&info)==TWC_SUCCESS) {
            stage="DAT_IMAGENATIVEXFER";
            void *image=NULL;
            uint16_t result=entry(app,source,TWC_IMAGE,TWC_IMAGE_NATIVE,TWC_GET,&image);
            if(result==TWC_XFERDONE && image) {
                stage="write native BMP";
                size_t bytes=GlobalSize(image);
                const unsigned char *dib=GlobalLock(image);
                if(dib) {
                    if(write_bitmap(path,dib,bytes,&info,fixture)) {
                        stage=NULL;
                        if(fixture)out("PASS USB fixture 3 x 2 RGB, 150 dpi, DIB pixels and padding match\r\n");
                    }
                    GlobalUnlock(image);
                }
            }
            if(image && GlobalFree(image)!=NULL)*cleanup="free native DIB";
            if((result==TWC_XFERDONE || result==TWC_CANCEL) && !end_transfer(entry,app,source,&pending)) {
                struct tw_status status={0};
                if(entry(app,source,TWC_CONTROL,TWC_STATUS,TWC_GET,&status)==TWC_SUCCESS)
                    report_value("ENDXFER condition ",status.condition);
                *cleanup="MSG_ENDXFER";
            }
        }
    }
    if(stage || *cleanup)(void)entry(app,source,TWC_CONTROL,TWC_PENDING,TWC_RESET,&pending);
    if(entry(app,source,TWC_CONTROL,TWC_UI,TWC_DISABLEDS,&ui)!=TWC_SUCCESS)*cleanup="MSG_DISABLEDS";
    return stage;
}

static unsigned probe(const wchar_t *path,int fixture) {
    void *dsm=NULL,*parent=path?CreateWindowExW(0,L"STATIC",L"M1136 DSM capture",0x80000000u,0,0,1,1,
                                              NULL,NULL,NULL,NULL):GetConsoleWindow();
    struct tw_identity app={0},selected={0},current={0};
    struct tw_capability capability={CAP_XFERCOUNT,0,NULL};
    int opened_dsm=0,opened_source=0,owns_capability=0;
    unsigned matches=0;
    dsm_entry entry=NULL;
    const char *stage="application parent",*cleanup=NULL;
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
    if(valid_count)stage=path?capture(entry,&app,&selected,parent,path,fixture,&cleanup):NULL;

done:
    if(owns_capability && GlobalFree(capability.handle)!=NULL)cleanup="free CAP_XFERCOUNT";
    if(opened_source && entry(&app,NULL,TWC_CONTROL,TWC_IDENTITY,TWC_CLOSEDS,&selected)!=TWC_SUCCESS)
        cleanup="MSG_CLOSEDS";
    if(opened_dsm && entry(&app,NULL,TWC_CONTROL,DAT_PARENT,MSG_CLOSEDSM,&parent)!=TWC_SUCCESS)
        cleanup="MSG_CLOSEDSM";
    if(dsm && !FreeLibrary(dsm))cleanup="free TWAINDSM.dll";
    if(path && parent && !DestroyWindow(parent))cleanup="destroy application window";
    if(stage || cleanup) {
        report_failure(stage ? stage : "DSM teardown",cleanup);
        return 1;
    }
    return out(path?"PASS Independent M1136 native BMP transfer, source and DSM closed\r\n":
                    "PASS Independent M1136 capture, CAP_XFERCOUNT=-1, source and DSM closed\r\n") ? 0 : 2;
}

void __cdecl m1136_twain_dsm_probe_main(void) {
    wchar_t path[260];
    uint32_t count=GetEnvironmentVariableW(L"M1136_TWAIN_CAPTURE_PATH",path,260);
    if(count>=260 || (!count && GetLastError()!=203)) {
        report_failure("capture output path",NULL);ExitProcess(1);
    }
    if(count && (GetFileAttributesW(path)!=UINT32_MAX || GetLastError()!=2)) {
        report_failure("capture output path is not new",NULL);ExitProcess(1);
    }
    wchar_t fixture_flag[2];
    uint32_t fixture_count=GetEnvironmentVariableW(L"M1136_TWAIN_FIXTURE_FRAME",fixture_flag,2);
    if((!fixture_count && GetLastError()!=203) ||
       (fixture_count && (fixture_count!=1 || fixture_flag[0]!=L'1' || !count))) {
        report_failure("USB fixture mode requires a new capture output path",NULL);ExitProcess(1);
    }
    ExitProcess(probe(count?path:NULL,fixture_count!=0));
}
