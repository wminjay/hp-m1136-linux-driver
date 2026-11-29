/* SPDX-License-Identifier: GPL-2.0-or-later. Windows-only native GUI probe.
 * Uses only the adjacent LAB test source. Files contain synthetic pixels in
 * newly created private test directories under the current user's TEMP.
 */
#include "test_twain_native_pipeline.h"
#include "twain_settings_win32_api.h"
typedef uint16_t(SW_CALL *entry_fn)(const struct tw_identity *,uint32_t,uint16_t,uint16_t,void *);
typedef uint32_t(SW_CALL *configure_fn)(lab_notify_fn);
typedef uint32_t(SW_CALL *prepare_fn)(uint32_t,uint32_t,uint32_t);
typedef uint32_t(SW_CALL *retire_fn)(void);
typedef uint32_t(SW_CALL *observe_fn)(struct pipeline_observation *);
typedef intptr_t(SW_CALL *proc_fn)(void);
SW_IMPORT uint32_t SW_CALL GetEnvironmentVariableW(const uint16_t *,uint16_t *,uint32_t);
SW_IMPORT void *SW_CALL LoadLibraryExW(const uint16_t *,void *,uint32_t);
SW_IMPORT proc_fn SW_CALL GetProcAddress(void *,const char *);
SW_IMPORT void *SW_CALL GetModuleHandleW(const uint16_t *);
SW_IMPORT uint32_t SW_CALL GetModuleFileNameW(void *,uint16_t *,uint32_t);
SW_IMPORT void *SW_CALL GetStdHandle(uint32_t);
SW_IMPORT void SW_CALL ExitProcess(uint32_t);
SW_IMPORT void SW_CALL Sleep(uint32_t);
SW_IMPORT uint32_t SW_CALL GetTickCount(void);
SW_IMPORT void *SW_CALL CreateWindowExW(uint32_t,const uint16_t *,const uint16_t *,uint32_t,int,int,int,int,void *,void *,void *,void *);
SW_IMPORT int SW_CALL EnumThreadWindows(uint32_t,int(SW_CALL *)(void *,intptr_t),intptr_t);
SW_IMPORT void *SW_CALL GetWindow(void *,uint32_t);
SW_IMPORT void *SW_CALL GetDlgItem(void *,int);
SW_IMPORT intptr_t SW_CALL SendMessageW(void *,uint32_t,uintptr_t,intptr_t);
SW_IMPORT uint32_t SW_CALL GetDlgItemInt(void *,int,int *,int);
SW_IMPORT int SW_CALL UpdateWindow(void *);
SW_IMPORT void *SW_CALL GetDC(void *);
SW_IMPORT int SW_CALL ReleaseDC(void *,void *);
SW_IMPORT uint32_t SW_CALL GetPixel(void *,int,int);
SW_IMPORT uint32_t SW_CALL SetPixel(void *,int,int,uint32_t);
SW_IMPORT void *SW_CALL CreateCompatibleDC(void *);
SW_IMPORT void *SW_CALL CreateCompatibleBitmap(void *,int,int);
SW_IMPORT void *SW_CALL SelectObject(void *,void *);
SW_IMPORT int SW_CALL DeleteObject(void *);
SW_IMPORT int SW_CALL DeleteDC(void *);
SW_IMPORT int SW_CALL ProcessIdToSessionId(uint32_t,uint32_t *);
SW_IMPORT void *SW_CALL GetProcessWindowStation(void);
SW_IMPORT int SW_CALL GetUserObjectInformationW(void *,int,void *,uint32_t,uint32_t *);
SW_IMPORT void *SW_CALL GlobalAlloc(uint32_t,size_t);
SW_IMPORT void *SW_CALL GlobalLock(void *);
SW_IMPORT int SW_CALL GlobalUnlock(void *);
SW_IMPORT void *SW_CALL GlobalFree(void *);
SW_IMPORT size_t SW_CALL GlobalSize(void *);
SW_IMPORT uint32_t SW_CALL GlobalFlags(void *);
SW_IMPORT uint32_t SW_CALL GetTempPathW(uint32_t,uint16_t *);
SW_IMPORT uint32_t SW_CALL GetCurrentProcessId(void);
SW_IMPORT int SW_CALL CreateDirectoryW(const uint16_t *,void *);
SW_IMPORT int SW_CALL RemoveDirectoryW(const uint16_t *);
SW_IMPORT int SW_CALL DeleteFileW(const uint16_t *);
SW_IMPORT int SW_CALL GetFileSizeEx(void *,int64_t *);
typedef uint16_t(SW_CALL *dsm_entry_fn)(const struct tw_identity *,const struct tw_identity *,uint32_t,uint16_t,uint16_t,void *);
static entry_fn ds;static observe_fn observe;static prepare_fn prepare;static retire_fn retire;static void *dsm_module;static dsm_entry_fn real_dsm;static unsigned callbacks;
static struct tw_identity app={.id=42},identity={.id=77};
static void *parent,*dialog;static unsigned ready,closed,current_pixel,current_method,saw_async;
static uint16_t library[1024],dsm_library[1024],directory[512],filename[512];
static unsigned char buffer[65568];static struct tw_palette8 palette;
void __cdecl lab_real_dsm_main(void);
/* Keep an explicit image-base relocation in both PE architectures. */
static void (__cdecl *volatile image_anchor)(void)=lab_real_dsm_main;
void * __cdecl memset(void *p,int value,size_t n) {volatile unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=(unsigned char)value;return p;}
void * __cdecl memcpy(void *d,const void *s,size_t n) {volatile unsigned char *a=d;const volatile unsigned char *b=s;for(size_t i=0;i<n;i++)a[i]=b[i];return d;}
static void output(const char *s) {uint32_t n=0,done=0;while(s[n])n++;if(!WriteFile(GetStdHandle((uint32_t)-11),s,n,&done,NULL) || done!=n)ExitProcess(2);}
static void number(uint32_t n) {char b[12];unsigned used=0;do {b[used++]=(char)('0'+n%10);n/=10;}while(n);for(unsigned i=0;i<used/2;i++){char t=b[i];b[i]=b[used-1-i];b[used-1-i]=t;}b[used]=0;output(b);}
static struct pipeline_observation observation(void) {struct pipeline_observation o={.bytes=sizeof(o),.version=1};if(!observe || observe(&o))ExitProcess(3);return o;}
static void expect(int value,const char *stage) {
    if(value)return;
    output("FAIL ");output(stage);output(" pixel=");number(current_pixel);output(" method=");number(current_method);output(" winerr=");number(GetLastError());
    if(observe) {struct pipeline_observation o=observation();output(" state=");number(o.state);output(" cc=");number(o.condition);output(" uncertain=");number(o.uncertain);output(" live=");number(o.wire.live);output(" transport=");number(o.wire.violations);}
    output("\r\n");ExitProcess(1);
}
#pragma pack(push,2)
struct real_callback {void *entry;uint32_t reference;int16_t message;};
#pragma pack(pop)
static uint16_t SW_CALL callback(const struct tw_identity *,const struct tw_identity *,uint32_t,uint16_t,uint16_t,void *);
static uint16_t call(uint32_t dg,uint16_t dat,uint16_t msg,void *p) {
    uint16_t rc=real_dsm(&app,dat==TWC_IDENTITY?NULL:&identity,dg,dat,msg,
        dat==TWC_IDENTITY && msg==TWC_CLOSEDS?&identity:p);
    if(!rc && dat==TWC_IDENTITY && msg==TWC_OPENDS) {
        struct real_callback cb={(void *)(uintptr_t)callback,0x1357,0};
        expect(!real_dsm(&app,&identity,1,0x10,0x902,&cb),"register official DSM callback");
    }
    return rc;
}
static uint16_t SW_CALL notified(const struct tw_identity *s,const struct tw_identity *a,uint16_t message) {
    expect(s->id==identity.id && a->id==app.id && GetCurrentThreadId()==observation().wire.owner_thread,"real DSM identities and application thread");
    if(message==TWC_XFERREADY)ready++;else if(message==0x102)closed++;else expect(0,"notification kind");return 0;
}
static uint16_t SW_CALL callback(const struct tw_identity *s,const struct tw_identity *a,uint32_t dg,uint16_t dat,uint16_t msg,void *data) {
    expect(dg==1 && !dat && data==(void *)(uintptr_t)0x1357,"real DSM callback triplet and RefCon");
    callbacks++;return notified(s,a,msg);
}
static void set(uint16_t id,uint16_t type,uint32_t value) {
    void *h=GlobalAlloc(0x42,sizeof(struct tw_onevalue));expect(h!=NULL,"allocate real TWAIN container");
    struct tw_onevalue *one=GlobalLock(h);expect(one!=NULL,"lock real TWAIN container");*one=(struct tw_onevalue){type,value};
    (void)GlobalUnlock(h);struct tw_capability c={id,5,h};uint16_t rc=call(1,TWC_CAPABILITY,TWC_SET,&c);
    expect(GlobalFree(h)==NULL,"free application TWAIN container");expect(!rc,"set capability");
}
static void pump(void) {
    if(observation().async_pending)saw_async=1;
    struct tw_win32_message m;unsigned count=0;
    while(PeekMessageW(&m,NULL,0,0,1)) {
        expect(m.message!=0x12 && ++count<4096,"message pump");struct tw_event e={&m,0};
        uint16_t rc=call(1,TWC_EVENT,TWC_PROCESSEVENT,&e);
        if(observation().async_pending)saw_async=1;
        if(rc!=TWC_DSEVENT) {(void)TranslateMessage(&m);(void)DispatchMessageW(&m);}
    }
}
static int SW_CALL find_dialog(void *w,intptr_t p) {
    (void)p;if(GetWindow(w,4)==parent && GetDlgItem(w,1018) && GetDlgItem(w,1019))dialog=w;return 1;
}
static unsigned total(void) {int good=0;unsigned n=GetDlgItemInt(dialog,1069,&good,0);expect(good,"native navigation control");return n;}
static uint16_t pending(void) {struct tw_pending p={42,0xa5a5a5a5};expect(!call(1,TWC_PENDING,TWC_GET,&p) && p.eoj==0xa5a5a5a5,"pending ABI");return p.count;}
static void ascii_append(uint16_t *p,const char *s) {unsigned n=0,i=0;while(p[n])n++;while(s[i]) {expect(n<500,"path length");p[n++]=(unsigned char)s[i++];}p[n]=0;}
static void hex_append(uint16_t *p,uint32_t n) {char b[9];for(unsigned i=0;i<8;i++)b[i]="0123456789abcdef"[(n>>(28-4*i))&15];b[8]=0;ascii_append(p,b);}
static void prepare_file(void) {
    uint32_t n=GetTempPathW(400,directory);expect(n && n<400,"TEMP path");
    for(unsigned i=0;i<n;i++)expect(directory[i]<128,"ASCII TEMP required by OEM test filename");
    ascii_append(directory,"m1136-ui-lab-");hex_append(directory,GetCurrentProcessId());ascii_append(directory,"-");hex_append(directory,GetTickCount());
    ascii_append(directory,"-");hex_append(directory,current_pixel*3+current_method);
    expect(CreateDirectoryW(directory,NULL),"create new synthetic output directory");
    unsigned i=0;do {filename[i]=directory[i];}while(directory[i++]);ascii_append(filename,"\\image.bmp");
    struct tw_setup_file setup={.format=2};for(i=0;filename[i];i++) {expect(i<255 && filename[i]<128,"test file name");setup.name[i]=(char)filename[i];}
    expect(!call(1,TWC_SETUP_FILE,TWC_SET,&setup),"setup synthetic BMP output");
}
static uint32_t word(const unsigned char *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static void check_color(unsigned page,unsigned x,unsigned y,const unsigned char *row,unsigned kind,const unsigned char *colors,int bgr) {
    unsigned char rgb[3];
    if(kind==2)for(unsigned c=0;c<3;c++)rgb[c]=row[3*x+(bgr?2-c:c)];
    else {
        unsigned index=kind==0?(row[x/8]>>(7-x%8))&1:row[x];
        for(unsigned c=0;c<3;c++)rgb[c]=colors?colors[4*index+2-c]:kind==3?((const unsigned char *)&palette.colors[index])[1+c]:(unsigned char)(kind==0?index*255:index);
    }
    for(unsigned c=0;c<3;c++) {
        unsigned char wanted=lab_component(page,x,y,c,current_pixel>=2);
        if(current_pixel==0)wanted=(unsigned char)(wanted>=128?255:0);
        expect(rgb[c]==wanted,"synthetic pixel color");
    }
}
static void check_dib(unsigned page,const unsigned char *p,uint32_t n) {
    expect(n>=40,"native DIB minimum length");
    unsigned bits=p[14]|(unsigned)p[15]<<8,count=bits<=8?1u<<bits:0;
    expect(n>=40 && word(p)==40 && word(p+4)==300 && word(p+8)==300 && p[12]==1 && !p[13],"native DIB header");
    /* Established FILE backend expands every source format to BMP24. */
    expect(bits==(current_method==1?24:current_pixel==0?1:current_pixel==2?24:8),"native DIB bits");
    uint32_t stride=((300*bits+31)/32)*4,offset=40+count*4;
    expect(n>=offset+stride*300,"native DIB length");
    for(unsigned y=0;y<300;y++)for(unsigned x=0;x<300;x++)check_color(page,x,y,p+offset+(299-y)*stride,bits==24?2:bits==1?0:3,count?p+40:NULL,1);
}
static uint16_t transfer_first_memory_rows(struct tw_image_memory *x) {
    /* Choose a small valid extent so the remaining rows exercise pointer transfers. */
    void *handle=GlobalAlloc(2,16384);
    expect(handle!=NULL,"allocate movable transfer handle");
    size_t capacity=GlobalSize(handle);
    expect(capacity>=16384 && capacity+1<sizeof(buffer)-16,"native transfer handle capacity");
    unsigned char *pixels=GlobalLock(handle);
    expect(pixels!=NULL,"lock native transfer handle for initialization");
    memset(pixels,0xa5,capacity);
    (void)GlobalUnlock(handle);
    x->memory=(struct tw_memory){0x11,(uint32_t)capacity+1,handle};
    expect(call(2,TWC_IMAGE_MEMORY,TWC_GET,x)==TWC_FAILURE,"oversize handle rejected");
    struct tw_status status={0};
    expect(!call(1,TWC_STATUS,TWC_GET,&status) && status.condition==TWC_CC_BADVALUE,
           "oversize handle condition");
    expect(!x->rows && !x->bytes_written,"oversize handle transferred no rows");
    expect(!(GlobalFlags(handle)&0xff),"oversize handle unlocked");
    pixels=GlobalLock(handle);
    expect(pixels!=NULL,"lock rejected transfer handle");
    for(size_t i=0;i<capacity;i++)expect(pixels[i]==0xa5,"rejected handle left intact");
    (void)GlobalUnlock(handle);

    x->memory.length=(uint32_t)capacity;
    uint16_t rc=call(2,TWC_IMAGE_MEMORY,TWC_GET,x);
    expect((rc==TWC_SUCCESS || rc==TWC_XFERDONE) && !x->y_offset && x->bytes_written<=capacity,
           "retry current rows into handle");
    expect(!(GlobalFlags(handle)&0xff),"successful handle unlocked");
    pixels=GlobalLock(handle);
    expect(pixels!=NULL,"lock successful transfer handle");
    memcpy(buffer+16,pixels,x->bytes_written);
    (void)GlobalUnlock(handle);
    expect(GlobalFree(handle)==NULL,"application frees transfer handle");
    return rc;
}
static void transfer(unsigned page) {
    if(current_method==2) {
        uint32_t rows=0;uint16_t rc;
        if(current_pixel==3)expect(!call(2,TWC_PALETTE8,TWC_GET,&palette) && palette.count==256,"indexed output palette before transfer");
        do {
            for(unsigned i=0;i<sizeof(buffer);i++)buffer[i]=0xa5;
            struct tw_image_memory x={0};
            if(!rows)rc=transfer_first_memory_rows(&x);
            else {
                x.memory=(struct tw_memory){8,65536,buffer+16};
                rc=call(2,TWC_IMAGE_MEMORY,TWC_GET,&x);
            }
            expect((rc==0 || rc==TWC_XFERDONE) && x.y_offset==rows && x.columns==300 && x.rows && rows+x.rows<=300 && x.bytes_written==x.rows*x.bytes_per_row,"memory transfer rows");
            for(unsigned y=0;y<x.rows;y++)for(unsigned col=0;col<300;col++)check_color(page,col,rows+y,buffer+16+y*x.bytes_per_row,current_pixel,NULL,0);
            for(unsigned i=0;i<16;i++)expect(buffer[i]==0xa5 && buffer[65552+i]==0xa5,"memory canaries");
            rows+=x.rows;pump();
        }while(rc!=TWC_XFERDONE);
        expect(rows==300,"memory complete rows");
    } else if(!current_method) {
        void *h=NULL;expect(call(2,TWC_IMAGE_NATIVE,TWC_GET,&h)==TWC_XFERDONE && h,"native transfer");
        const unsigned char *p=GlobalLock(h);expect(p!=NULL,"native lock");check_dib(page,p,(uint32_t)GlobalSize(h));
        (void)GlobalUnlock(h);expect(GlobalFree(h)==NULL,"application frees DIB");
    } else {
        expect(call(2,TWC_IMAGE_FILE,TWC_GET,NULL)==TWC_XFERDONE,"file transfer");
        void *h=CreateFileW(filename,0x80000000u,1,NULL,3,0x80,NULL);expect(h && h!=(void *)(intptr_t)-1,"open owned synthetic file");
        int64_t size=0;expect(GetFileSizeEx(h,&size) && size>=54 && size<1024*1024,"synthetic BMP size");
        unsigned char *p=HeapAlloc(GetProcessHeap(),0,(size_t)size);expect(p!=NULL,"file read buffer");uint32_t n=0;
        expect(ReadFile(h,p,(uint32_t)size,&n,NULL) && n==(uint32_t)size && CloseHandle(h),"read synthetic BMP");
        expect(p[0]=='B' && p[1]=='M' && word(p+2)==n,"BMP file header");check_dib(page,p+14,n-14);
        expect(HeapFree(GetProcessHeap(),0,p),"free file read buffer");
    }
}
static void *load_modules(void) {
    expect(!GetModuleHandleW(L"TWAIN_32.DLL") && !GetModuleHandleW(L"TWAINDSM.DLL"),"no other DSM already loaded");
    uint32_t length=GetEnvironmentVariableW(L"M1136_LAB_DS",library,1024);
    expect(length && length<1024,"explicit RAM-only laboratory source path");
    dsm_module=LoadLibraryExW(dsm_library,NULL,0x1100);expect(dsm_module!=NULL,"load adjacent official DSM");
    real_dsm=(dsm_entry_fn)(uintptr_t)GetProcAddress(dsm_module,"DSM_Entry");
    expect(real_dsm!=NULL,"official DSM entrypoint");
    void *module=LoadLibraryExW(library,NULL,0x1100);expect(module!=NULL,"hold exact discoverable LAB source");
    ds=(entry_fn)(uintptr_t)GetProcAddress(module,"DS_Entry");observe=(observe_fn)(uintptr_t)GetProcAddress(module,"LabObserve");
    prepare=(prepare_fn)(uintptr_t)GetProcAddress(module,"LabPrepare");retire=(retire_fn)(uintptr_t)GetProcAddress(module,"LabRetire");
    expect(ds && observe && prepare && retire && (uintptr_t)ds==(uintptr_t)GetProcAddress(module,(const char *)(uintptr_t)1),"LAB source exports");
    app=(struct tw_identity){.version={1,0,13,1,"Independent DSM lab"},.protocol_major=2,.protocol_minor=5,.groups=0x20000003,
        .manufacturer="m1136-reimplementation",.family="Isolated synthetic lab",.product="M1136 real DSM test"};
    expect(!real_dsm(&app,NULL,1,4,0x301,&parent) && app.id && (app.groups&0x10000000),"open official DSM and receive DF_DSM2");
    struct tw_identity found={0};unsigned matches=0;uint16_t rc=real_dsm(&app,NULL,1,3,4,&found);
    for(unsigned i=0;!rc && i<64;i++) {
        const char expected[]="Independent M1136 capture";unsigned equal=1;
        for(unsigned j=0;j<sizeof(expected);j++)if(found.product[j]!=expected[j])equal=0;
        if(equal) {identity=found;matches++;}
        rc=real_dsm(&app,NULL,1,3,5,&found);
    }
    expect(rc==7 && matches==1 && identity.id,"official DSM discovers exactly one project LAB source");
    ready=closed=saw_async=callbacks=0;return module;
}
static void close_modules(void *module) {
    struct pipeline_observation o=observation();
    expect(o.can_unload && !o.wire.live && !o.wire.violations && o.wire.opens==1 && o.wire.closes==1 &&
        o.wire.worker_thread && o.wire.worker_thread!=o.wire.owner_thread,"production worker and peer quiescent");
    expect(callbacks==ready+closed,"all notifications traversed official DSM");
    expect(!retire(),"retire fixture critical section");
    expect(!real_dsm(&app,NULL,1,4,0x302,&parent),"close official DSM application");
    expect(FreeLibrary(module) && !GetModuleHandleW(library),"DSM and production module references released");ds=NULL;observe=NULL;
    expect(FreeLibrary(dsm_module) && !GetModuleHandleW(L"TWAINDSM.DLL"),"official DSM unloaded");
}
static void run_case(void) {
    void *module=load_modules();
    expect(!call(1,TWC_IDENTITY,TWC_OPENDS,&identity),"open LAB source");
    expect(!prepare(3,50,1),"prepare synthetic three-page peer");
    set(0x1118,7,300);set(0x1119,7,300);set(0x101,4,current_pixel);set(0x103,4,current_method);if(current_method==1)prepare_file();
    struct tw_ui ui={1,0,parent};expect(!call(1,TWC_UI,TWC_ENABLEDS,&ui),"open real settings window");dialog=NULL;
    expect(EnumThreadWindows(GetCurrentThreadId(),find_dialog,0) && dialog,"find owned settings dialog");
    (void)SendMessageW(dialog,0x111,1018,(intptr_t)GetDlgItem(dialog,1018));
    uint32_t start=GetTickCount();
    while(pending()!=65535 && GetTickCount()-start<30000) {pump();Sleep(1);}
    expect(pending()==65535 && total()==3 && !ready && saw_async,"three native preview masters");
    struct pipeline_observation before=observation();expect(before.wire.opens==1 && before.wire.closes==1 && before.wire.pages==3 && !before.wire.live && !before.wire.violations,"synthetic acquisition retired");
    void *pane=GetDlgItem(dialog,1019);struct ts_rect area;
    expect(GetClientRect(pane,&area) && area.right>0 && area.bottom>0 && area.right<=4096 && area.bottom<=4096,"native preview geometry");
    /* Read only our synthetic bitmap; never sample the desktop/window pixels. */
    void *compatible=GetDC(NULL);expect(compatible!=NULL,"compatible DC");
    void *dc=CreateCompatibleDC(compatible),*bitmap=CreateCompatibleBitmap(compatible,area.right,area.bottom);
    expect(dc && bitmap && ReleaseDC(NULL,compatible),"create private preview bitmap");
    void *previous=SelectObject(dc,bitmap);expect(previous && previous!=(void *)(intptr_t)-1,"select private bitmap");
    expect(SetPixel(dc,area.right/2,area.bottom/2,0xff00ffu)==0xff00ffu,"private preview sentinel");
    struct ts_draw_item item={.type=5,.id=1019,.action=1,.window=pane,.dc=dc,.area=area};
    expect(SendMessageW(dialog,0x2b,1019,(intptr_t)&item)==1,"native preview draw callback");
    uint32_t color=GetPixel(dc,area.right/2,area.bottom/2);
    expect(color==(current_pixel>=2?0xff0000u:0),"native preview center color");
    expect(SelectObject(dc,previous)==bitmap && DeleteObject(bitmap) && DeleteDC(dc),"retire private preview bitmap");
    (void)SendMessageW(dialog,0x111,1003,(intptr_t)GetDlgItem(dialog,1003));start=GetTickCount();
    while(!ready && GetTickCount()-start<30000) {pump();Sleep(1);}expect(ready==1,"retained accept ready");
    for(unsigned page=0;page<3;page++) {
        struct tw_image_info info,again;
        expect(!call(2,TWC_IMAGE_INFO,TWC_GET,&info) && info.width==300 && info.height==300 && info.pixel_type==(int16_t)current_pixel && info.x_dpi.whole==300,"retained INFO");
        for(unsigned i=0;i<4;i++) {expect(!call(2,TWC_IMAGE_INFO,TWC_GET,&again),"repeat INFO");for(unsigned b=0;b<sizeof(info);b++)expect(((unsigned char *)&info)[b]==((unsigned char *)&again)[b],"stable INFO bytes");}
        expect(total()==3-page && pending()==65535,"INFO does not consume native queue");
        expect(call(2,TWC_IMAGE_MEMORY,TWC_GET,NULL)==TWC_FAILURE,"invalid memory header");
        struct tw_status status={0};expect(!call(1,TWC_STATUS,TWC_GET,&status) && status.condition==TWC_CC_BADVALUE && total()==3-page,"invalid header preserves native queue");
        transfer(page);expect(total()==2-page && pending()==(page==2?0:65535),"actual transfer consumes one master");
        struct tw_pending p={42,0xa5a5a5a5};expect(!call(1,TWC_PENDING,TWC_ENDXFER,&p) && p.count==2-page && p.eoj==0xa5a5a5a5,"END transfer and EOJ");
    }
    expect(!call(1,TWC_UI,TWC_DISABLEDS,&ui) && !call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL),"close native window and source");
    before=observation();expect(before.can_unload && before.wire.opens==1 && before.wire.closes==1 && before.wire.pages==3 && !before.wire.violations,"native ownership quiescent");
    dialog=NULL;expect(EnumThreadWindows(GetCurrentThreadId(),find_dialog,0) && !dialog,"settings HWND destroyed");
    close_modules(module);
    if(current_method==1)expect(DeleteFileW(filename) && RemoveDirectoryW(directory),"delete owned synthetic output");
}
static void run_hidden(unsigned fallback) {
    void *module=load_modules();expect(!call(1,TWC_IDENTITY,TWC_OPENDS,&identity),"open hidden production source");
    expect(!prepare(1,0,fallback?2:0),"prepare single-page peer");
    set(0x1118,7,300);set(0x1119,7,300);set(0x101,4,current_pixel);set(0x103,4,current_method);if(current_method==1)prepare_file();
    struct tw_ui ui={0,0,parent};expect(!call(1,TWC_UI,TWC_ENABLEDS,&ui),"start production legacy worker");
    expect(observation().async_pending,"hidden EnableDS returns asynchronously");uint32_t start=GetTickCount();
    while(!ready && GetTickCount()-start<30000) {pump();Sleep(1);}expect(ready==1 && !closed,"legacy worker XFERREADY through DSM");
    struct tw_image_info info;expect(!call(2,TWC_IMAGE_INFO,TWC_GET,&info) && info.width==300 && info.height==300,"legacy page metadata");
    transfer(0);struct tw_pending pending={42,0xa5a5a5a5};
    expect(!call(1,TWC_PENDING,TWC_ENDXFER,&pending) && pending.eoj==0xa5a5a5a5,"live ENDXFER");
    if(pending.count) {
        expect(!fallback && pending.count==65535,"live stream reports unknown remaining until EndJob");
        start=GetTickCount();
        while((observation().async_pending || observation().wire.live) && GetTickCount()-start<30000) {pump();Sleep(1);}
        expect(!observation().async_pending && !observation().wire.live,"producer terminal collected after last transfer");
        struct tw_pending next={42,0xa5a5a5a5};expect(!call(1,TWC_PENDING,TWC_GET,&next) && !next.count && next.eoj==0xa5a5a5a5,"EndJob establishes zero remaining");
        pending.count=0;expect(!call(1,TWC_PENDING,TWC_ENDXFER,&pending) && !pending.count && pending.eoj==0xa5a5a5a5,"final zero ENDXFER");
    }
    expect(!call(1,TWC_UI,TWC_DISABLEDS,&ui) && !call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL),"close hidden production source");
    expect(observation().wire.pages==1,"one legacy page produced");close_modules(module);
    if(current_method==1)expect(DeleteFileW(filename) && RemoveDirectoryW(directory),"delete owned legacy output");
}
static void run_cancel(unsigned kind) {
    unsigned preview=kind==1;
    current_pixel=1;current_method=3;void *module=load_modules();
    expect(!call(1,TWC_IDENTITY,TWC_OPENDS,&identity),"open cancellable production source");
    expect(!prepare(preview?3:1,1500,kind),"prepare delayed synthetic peer");
    set(0x1118,7,300);set(0x1119,7,300);set(0x101,4,1);
    struct tw_ui ui={(uint16_t)preview,0,parent};expect(!call(1,TWC_UI,TWC_ENABLEDS,&ui),"enable cancellable source");
    if(preview) {
        dialog=NULL;expect(EnumThreadWindows(GetCurrentThreadId(),find_dialog,0) && dialog,"find cancellable settings dialog");
        (void)SendMessageW(dialog,0x111,1018,(intptr_t)GetDlgItem(dialog,1018));
    }
    uint32_t start=GetTickCount();
    if(preview) {while(!observation().async_pending && GetTickCount()-start<5000) {pump();Sleep(1);}}
    struct pipeline_observation o;
    do {o=observation();if(o.wire.frames>=8)break;Sleep(1);}while(GetTickCount()-start<30000);
    expect(o.async_pending && o.wire.frames>=8 && !o.wire.pages && o.wire.live,"worker owns pending first image read");
    expect(!call(1,TWC_UI,TWC_DISABLEDS,&ui),"cooperative DisableDS joins pending read");
    o=observation();expect(o.state==4 && !o.async_pending && !o.uncertain && !o.wire.live && o.wire.cancels==1 && !o.wire.pages,"CANCEL and RELEASE settle before return");
    pump();expect(!ready,"stale completion does not notify XFERREADY");
    expect(!call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL),"close cancelled production source");close_modules(module);
}
void __cdecl lab_real_dsm_main(void) {
    expect(image_anchor==lab_real_dsm_main,"image relocation anchor");
    uint32_t session=0,needed=0;struct {int inherit,reserved;uint32_t flags;} station={0};
    expect(ProcessIdToSessionId(GetCurrentProcessId(),&session) && session!=0 &&
        GetUserObjectInformationW(GetProcessWindowStation(),1,&station,sizeof(station),&needed) &&
        (station.flags&1),"logged-in interactive Windows desktop required");
    uint32_t n=GetModuleFileNameW(NULL,library,1024);expect(n && n<1000,"client path");while(n && library[n-1]!='\\')n--;expect(n!=0,"client directory");library[n]=0;ascii_append(library,"m1136_native_pipeline_lab.ds");
    unsigned base=0;while(library[base])base++;while(base && library[base-1]!='\\')base--;
    for(unsigned i=0;i<base;i++)dsm_library[i]=library[i];dsm_library[base]=0;ascii_append(dsm_library,"TWAINDSM.DLL");
    parent=CreateWindowExW(0,L"STATIC",L"M1136 native UI test only",0x80000000u,0,0,1,1,NULL,NULL,GetModuleHandleW(NULL),NULL);expect(parent!=NULL,"test owner window");(void)ShowWindow(parent,5);
    for(current_pixel=0;current_pixel<4;current_pixel++)for(current_method=0;current_method<3;current_method++) {run_case();output("preview passed pixel=");number(current_pixel);output(" method=");number(current_method);output("\r\n");}
    for(current_pixel=0;current_pixel<4;current_pixel++)for(current_method=0;current_method<3;current_method++) {run_hidden(0);output("stream passed pixel=");number(current_pixel);output(" method=");number(current_method);output("\r\n");}
    for(current_pixel=0;current_pixel<4;current_pixel++)for(current_method=0;current_method<3;current_method++) {run_hidden(1);output("fallback passed pixel=");number(current_pixel);output(" method=");number(current_method);output("\r\n");}
    run_cancel(0);run_cancel(1);run_cancel(2);
    expect(DestroyWindow(parent),"destroy test owner");
    output("{\"result\":\"passed\",\"profile\":\"official-DSM-production-pipeline-synthetic-peer\",\"preview_flows\":12,\"stream_flows\":12,\"fallback_flows\":12,\"cancel_flows\":3,\"pages\":60,\"memory_handle_pages\":20,\"real_USB\":false,\"production_async\":true,\"production_protocol\":true,\"test_DSM\":false,\"official_DSM\":true}\r\n");ExitProcess(0);
}
