/* SPDX-License-Identifier: GPL-2.0-or-later
 * Runs the actual bound DS/USB/ASP/row pipeline with synthetic Win32 APIs.
 */
#include "scanner_usb_win32.h"
#include "scanner_win32_api.h"
#include "twain_core.h"
#include "twain_palette_win32.h"
#include "twain_events_win32.h"
#include "scanner_capture_win32.h"
#include "twain_progress_win32_api.h"
#include "twain_settings_win32_api.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "test_capture_high_dpi_vectors.h"
#include "test_capture_contrast_vectors.h"
#include "test_capture_indexed_vectors.h"
#include "test_capture_size_vectors.h"
#include "test_capture_roi_vectors.h"
uint16_t DS_Entry(const struct tw_identity *,uint32_t,uint16_t,uint16_t,void *);
enum { NORMAL, SHORT_SET, MISSING_ROW, PENDING_FOREVER, MULTIPLE, INVALID_WINDOW, DEFAULT_RGB, CONFIGURED, REGION_GRAY, OVERSIZE, NATIVE_RGB, NATIVE_GRAY, FILE_RGB, FILE_GRAY, MEMORY_BW, NATIVE_BW, FILE_BW, BRIGHT_GRAY_MEMORY, DARK_GRAY_MEMORY, DARK_GRAY_NATIVE, BRIGHT_RGB_FILE, DARK_BW_MEMORY, BRIGHT_BW_NATIVE, DARK_RGB_MEMORY, RESET_AXIS, HIGH_DPI, UNIT_REGULAR, UNIT_OFFICE, UNIT_PATH_FAIL, UNIT_PATH_LONG, UNIT_EXPLICIT, INDEXED, INDEXED_BAD_SYSTEM };
static int is_bw(int);
static struct {
    int scenario;uint32_t error,clock,kind,size,queued,offset,read_index,await_settings;
    unsigned reservation_refs,calls,opens,closes,posts,cancels,starts,releases,live;
    unsigned stream_new_page,stream_coalesced,stream_extra_page,stream_cancel_commands;
    unsigned module_calls,path_calls,heap_calls,palette_gets,palette_releases;
    unsigned high_dpi,high_pixel,high_xfer,high_failure,high_brightness,edit,contrast_index;
    unsigned indexed_index,indexed_xfer,indexed_dump,indexed_failure,system_reads;
    unsigned memory_handle,memory_locks,memory_unlocks,memory_locked;void *memory_output;
    unsigned dsm_loads,dsm_gets,dsm_calls,dsm_frees;
    unsigned dsm_ready,dsm_close,worker_active,worker_done,in_worker,worker_closes,cancel_owned,cancel_signalled;
    uintptr_t ready_session;intptr_t ready_generation;uint32_t (*worker_entry)(void *);void *worker_context;
    unsigned module_gets,module_frees,module_owned;uintptr_t module_entry;
    unsigned streaming,stream_events,changed_owned,space_owned,changed_signalled,space_signalled,critical_gets,critical_frees;
    void *critical[2];unsigned critical_depth[2];
    unsigned window_owned,window_alive,window_gets,window_frees,window_creates,window_destroys,window_posts,window_show;
    tw_dialog_procedure dialog;unsigned reenter_window,reentered_window;
    const char *ui_mode;tw_dialog_procedure settings_dialog;
    unsigned settings_owned,settings_alive,settings_gets,settings_frees,settings_creates,settings_destroys,settings_show,settings_enabled;
    unsigned ui_pixel,ui_dpi,ui_palette,ui_timer,ui_posts,ui_action,ui_drawn,ui_reentries,ui_alloc_fail,ui_free_fail,ui_dump,ui_dib_bytes;
    unsigned ui_paint_frees,ui_wrong_thread,ui_keep_ratio,ui_scale,ui_dimension_unit;int32_t ui_sharpen;
    unsigned ui_contrast_enabled,ui_sharpen_enabled,ui_message_calls;int ui_message_reply;
    void (*ui_message_hook)(void);
    uint16_t ui_size_text[2][64];
    uint16_t ui_size_fields[2][512];unsigned ui_size_focus,ui_size_select,ui_size_limits,ui_size_unicode,ui_size_long,ui_size_dump;
    unsigned ui_dimension_dump,ui_large_image,ui_crop_pane;
    void *ui_master;unsigned ui_master_releases,ui_master_fail,ui_master_attempts;
    unsigned ui_nav_current,ui_nav_total,ui_nav_position,ui_nav_visible;
    unsigned ui_invert,ui_channels_enabled[4];int32_t ui_rgb[4];
    unsigned orientation_active,orientation_allocs,orientation_alloc_fail,orientation_free_fail;
    unsigned gray_palette_active;
    unsigned saturation_active;
    unsigned ui_rotation_alloc_fail,ui_bad_viewport,ui_thin,ui_portrait;uint32_t ui_draw_args[6];
    void *orientation_temporary;
    ts_subclass_procedure pane_proc;uintptr_t pane_data,pane_id;
    void *capture;unsigned subclass_gets,subclass_removes,capture_gets,capture_releases,ui_cursor,ui_focus_rect;
    uint16_t ui_dimensions[4][40];struct ts_rect ui_tracker;
    void *ui_freeing;
    int32_t ui_brightness,ui_contrast;uintptr_t ui_session;intptr_t ui_generation;
    unsigned char ui_dib[65536];
    int32_t contrast;
    uint32_t selected_dpi,selected_pixel,top,left,bottom,right;
    void *allocations[32],*global[16];unsigned global_live;
    unsigned char *buffer;uint32_t *count;struct sw_overlapped *operation;
    unsigned char queue[131072],settings[100];
    unsigned char file[1024*1024];unsigned file_used,file_open,file_creates,file_closes;
} f;
static int is_bw(int scenario) {return (scenario>=MEMORY_BW && scenario<=FILE_BW) || scenario==DARK_BW_MEMORY || scenario==BRIGHT_BW_NATIVE || (scenario==HIGH_DPI && f.high_pixel==0);}
/* Deliberately opaque full-width handles; never dereferenced. On a 64-bit
 * host every system-handle path must preserve the upper 32 bits. */
static void *opaque(uintptr_t value) {
#if UINTPTR_MAX > UINT32_MAX
    value|=UINT64_C(0x123400000000);
#endif
    return (void *)value;
}
void *GetModuleHandleW(const uint16_t *name) {assert(!name);f.module_calls++;return opaque(90);}
void *GetDC(void *window) {assert(!window);f.palette_gets++;return opaque(100);}
int ReleaseDC(void *window,void *dc) {assert(!window && dc==opaque(100));f.palette_releases++;return 1;}
int GetDeviceCaps(void *dc,int kind) {
    assert(dc==opaque(100));
    if(f.scenario==INDEXED || f.scenario==INDEXED_BAD_SYSTEM) {
        const struct indexed_vector *v=indexed_vectors+f.indexed_index;
        if(kind==38)return v->reserved?256:0;
        if(kind==106)return (int)v->reserved;
        assert(kind==104);return 256;
    }
    assert(kind==38);return 0;
}
unsigned GetSystemPaletteEntries(void *dc,unsigned start,unsigned count,struct tw_win32_palette_entry *out) {
    assert(dc==opaque(100) && (f.scenario==INDEXED || f.scenario==INDEXED_BAD_SYSTEM));f.system_reads++;
    for(unsigned k=0;k<count;k++) {unsigned i=start+k,shift=indexed_vectors[f.indexed_index].profile==2 && !(f.palette_gets&1)?17:0;out[k]=(struct tw_win32_palette_entry){(unsigned char)(i*17+13+shift),(unsigned char)(i*43+52+shift),(unsigned char)(i*69+91+shift),0};}
    return f.scenario==INDEXED_BAD_SYSTEM && count?count-1:count;
}
uint32_t GetModuleFileNameW(void *module,uint16_t *path,uint32_t capacity) {
    assert(module==opaque(90) && capacity==260);f.path_calls++;
    if(f.scenario==UNIT_PATH_FAIL)return 0;
    if(f.scenario==UNIT_PATH_LONG) {for(unsigned i=0;i<260;i++)path[i]='X';return 260;}
    const char *name=f.scenario==UNIT_OFFICE?"C:\\Office\\WINWORD-preview.exe":"C:\\DriverLab\\test-capture.exe";
    unsigned i=0;for(;name[i];i++)path[i]=(unsigned char)name[i];path[i]=0;return i;
}
static void put(unsigned char *p,uint32_t v) {p[0]=(unsigned char)(v>>24);p[1]=(unsigned char)(v>>16);p[2]=(unsigned char)(v>>8);p[3]=(unsigned char)v;}
static uint32_t get(const unsigned char *p) {return (uint32_t)p[0]<<24|(uint32_t)p[1]<<16|(uint32_t)p[2]<<8|p[3];}
static void append(unsigned op,const unsigned char *data,unsigned size) {
    assert(f.queued+32+size<=sizeof(f.queue));unsigned char *p=f.queue+f.queued;memset(p,0,32);
    put(p,0x41535001);put(p+4,op);put(p+20,size);if(size)memcpy(p+32,data,size);f.queued+=32+size;
}
#ifndef CAPTURE_WRITE_HOOK
#define CAPTURE_WRITE_HOOK() 0
#endif
#ifndef CAPTURE_ALLOC_HOOK
#define CAPTURE_ALLOC_HOOK(size) 0
#endif
#ifndef CAPTURE_FREE_HOOK
#define CAPTURE_FREE_HOOK(p) 0
#endif
static void completed_write(void) {
    if(CAPTURE_WRITE_HOOK())return;
    if(f.streaming && !f.await_settings && f.size==32 && get(f.buffer+4)==3) {f.stream_cancel_commands++;append(3,NULL,0);return;}
    assert(f.offset==f.queued);f.offset=f.queued=0;
    if(f.await_settings) {
        assert(f.size==100 && get(f.buffer+12)==f.selected_dpi && get(f.buffer+60)==(f.selected_pixel==1?6u:10u));
        assert(get(f.buffer+64)==f.top && get(f.buffer+68)==f.left && get(f.buffer+72)==f.bottom && get(f.buffer+76)==f.right);
        assert(get(f.buffer+96)==(f.selected_pixel==1?0u:1u));
        memcpy(f.settings,f.buffer,100);f.await_settings=0;
        if(f.scenario!=SHORT_SET)append(7,NULL,0);
        return;
    }
    assert(f.size==32 && get(f.buffer)==0x41535001);unsigned op=get(f.buffer+4);
    if(op==6) {
        unsigned char settings[100]={0};put(settings,24);put(settings+4,6);put(settings+8,6);put(settings+12,600);
        put(settings+60,2);put(settings+88,1500);put(settings+92,850);put(settings+96,1);append(6,settings,100);
    } else if(op==0)append(0,NULL,0);
    else if(op==7) {assert(get(f.buffer+20)==100);f.await_settings=1;}
    else if(op==2) {
        f.starts++;append(2,NULL,0);append(9,f.settings,100);append(10,NULL,0);append(11,NULL,0);
        unsigned char image[70000]={0};put(image,f.selected_pixel==1?6:10);put(image+4,99);put(image+8,77);put(image+12,1);put(image+16,3);put(image+20,4);
        const char *raw=f.selected_pixel==1?"abcXdefY":"cfiXadgYbehZlorXjmpYknqZ";
        unsigned bytes=f.selected_pixel==1?8:24;memcpy(image+24,raw,bytes);
        if(f.saturation_active && f.selected_pixel==2) {
            static const unsigned char rgb[18]={255,0,0,0,255,0,0,0,255,73,17,201,250,255,7,127,128,129};
            for(unsigned y=0;y<2;y++)for(unsigned x=0;x<3;x++)for(unsigned c=0;c<3;c++)image[24+y*12+(c==0?1:c==1?2:0)*4+x]=rgb[y*9+3*x+c];
        }
        if(f.scenario==INDEXED) {
            const struct indexed_vector *v=indexed_vectors+f.indexed_index;unsigned w=v->profile==1?17:3,h=v->profile==1?19:2,stride=w+1;
            put(image+16,w);put(image+20,stride);memset(image+24,0xe7,3*stride*h);
            for(unsigned y=0;y<h;y++)for(unsigned x=0;x<w;x++)for(unsigned c=0;c<3;c++) {
                unsigned plane=c==0?1:c==1?2:0;
                image[24+y*3*stride+plane*stride+x]=v->profile==1?(unsigned char)(x*31+y*79+c*53):(unsigned char)('a'+y*w*3+3*x+c);
            }
            bytes=3*stride*h;
            if(f.indexed_failure==2) {put(image+16,1100);put(image+20,1100);bytes=6600;memset(image+24,128,bytes);}
        }
        if(is_bw(f.scenario)) {const unsigned char gray[8]={126,127,128,0xe7,0,255,126,0xe7};memcpy(image+24,gray,8);}
        if(f.scenario==BRIGHT_GRAY_MEMORY || f.scenario==DARK_GRAY_MEMORY || f.scenario==DARK_GRAY_NATIVE || f.gray_palette_active || (f.saturation_active && f.selected_pixel==1 && !is_bw(f.scenario))) {const unsigned char gray[8]={0,126,128,0xe7,255,129,254,0xe7};memcpy(image+24,gray,8);}
        if(f.ui_portrait) {
            unsigned width=31,height=47,line=32;put(image+16,width);put(image+20,line);bytes=line*height*(f.selected_pixel==1?1:3);memset(image+24,0xe7,bytes);
            for(unsigned y=0;y<height;y++)for(unsigned x=0;x<width;x++)for(unsigned c=0;c<(f.selected_pixel==1?1u:3u);c++) {
                unsigned plane=c==0?1:c==1?2:0;image[24+y*line*(f.selected_pixel==1?1:3)+(f.selected_pixel==1?0:plane*line)+x]=(unsigned char)(x*31+y*79+c*53);
            }
        }
        if(f.high_failure==3) {assert(f.selected_pixel==2);put(image+16,400);put(image+20,400);bytes=2400;memset(image+24,128,bytes);}
        if(f.ui_large_image) {
            unsigned width=f.ui_large_image==2?1296:f.ui_large_image==3?5:150,height=f.ui_large_image==2?9:f.ui_large_image==3?1760:150,line=width,channels=f.selected_pixel==1?1:3;put(image+16,width);put(image+20,line);bytes=line*height*channels;assert(bytes+24<=sizeof(image));
            for(unsigned y=0;y<height;y++)for(unsigned x=0;x<width;x++)for(unsigned c=0;c<channels;c++) {
                unsigned plane=c==0?1:c==1?2:0;image[24+y*line*channels+(channels==1?0:plane*line)+x]=(unsigned char)(x*17+y*31+c*53);
            }
        }
        append(5,image,24+bytes-(f.scenario==MISSING_ROW?1:0));
        append(14,NULL,0);
        if(f.stream_extra_page) {append(11,NULL,0);append(5,image,24+bytes);append(14,NULL,0);}
        append(13,NULL,0);if(f.stream_new_page) {append(24,NULL,0);}append(12,NULL,0);
    } else if(op==3) {f.stream_cancel_commands++;append(3,NULL,0);}
    else {assert(op==1);f.releases++;append(1,NULL,0);}
}
void *GetProcessHeap(void) {return opaque(10);}
void *HeapAlloc(void *heap,uint32_t flags,size_t size) {
    if(CAPTURE_ALLOC_HOOK(size))return NULL;
    if(f.ui_rotation_alloc_fail && !f.in_worker) {f.ui_rotation_alloc_fail=0;return NULL;}
    if(f.orientation_active && f.in_worker && !flags && ++f.orientation_allocs==(f.streaming?6u:4u) && f.orientation_alloc_fail)return NULL;
    if(f.ui_mode && strstr(f.ui_mode,"view-alloc") && !f.in_worker && !f.ui_alloc_fail++)return NULL;
    assert(heap==opaque(10) && (flags==0 || flags==8));if(f.high_failure==2 && !f.heap_calls++)return NULL;void *p=flags?calloc(1,size):malloc(size);assert(p);
    if(f.ui_mode && strstr(f.ui_mode,"ui-list-") && !f.in_worker && !f.ui_master)f.ui_master=p;
    if(f.orientation_active && f.in_worker && !flags && f.orientation_allocs==(f.streaming?6u:4u))f.orientation_temporary=p;
    for(unsigned i=0;i<32;i++)if(!f.allocations[i]) {f.allocations[i]=p;f.live++;return p;}
    abort();
}
int HeapFree(void *heap,uint32_t flags,void *p) {
    if(CAPTURE_FREE_HOOK(p))return 0;
    assert(heap==opaque(10) && !flags);
    if(f.orientation_active && f.in_worker && f.orientation_free_fail && f.orientation_allocs==(f.streaming?6u:4u) && p==f.orientation_temporary) {assert(f.starts==1 && (f.streaming?(!f.releases && !f.closes):(f.releases==1 && f.closes==2)));return 0;}
    if(f.ui_free_fail)return 0;
    if(p==f.ui_master && f.ui_master_fail) {f.ui_master_attempts++;return 0;}
    if(f.ui_mode && strstr(f.ui_mode,"free-paint") && !f.in_worker && f.settings_alive) {
        f.ui_freeing=p;struct ts_draw_item item={.type=5,.id=1019,.window=opaque(152),.dc=opaque(153),.area={0,0,34,26}};
        assert(f.settings_dialog(opaque(151),0x2b,1019,(intptr_t)&item)==1);f.ui_paint_frees++;f.ui_freeing=NULL;
    }
    for(unsigned i=0;i<32;i++)if(f.allocations[i]==p) {if(p==f.ui_master) {f.ui_master=NULL;f.ui_master_releases++;}free(p);f.allocations[i]=NULL;f.live--;return 1;}
    abort();
}
uint32_t GetLastError(void) {return f.error;}
void SetLastError(uint32_t error) {f.error=error;}
void *LocalFree(void *descriptor) {assert(descriptor==opaque(192));return NULL;}
int ConvertStringSecurityDescriptorToSecurityDescriptorW(const uint16_t *acl,uint32_t version,void **descriptor,uint32_t *length) {
    assert(acl[0]=='D' && version==1 && !length);
    *descriptor=opaque(192);return 1;
}
void *CreateMutexExW(struct sw_security_attributes *attributes,const uint16_t *name,uint32_t flags,uint32_t access) {
    static const uint16_t expected[]=u"Global\\M1136-Independent-USBSCAN-Reservation-v1";
    assert(attributes->length==sizeof(*attributes) && attributes->descriptor==opaque(192) && !attributes->inherit);
    assert(!memcmp(name,expected,sizeof(expected)) && !flags && access==0x00100000);
    if(f.reservation_refs++)f.error=183;
    return opaque(191);
}

uint32_t GetCurrentThreadId(void) {return f.in_worker?77:f.ui_wrong_thread?99:41;}
uint32_t GetTickCount(void) {f.clock+=f.scenario==PENDING_FOREVER?1000:1;return f.clock;}
int InitializeCriticalSectionAndSpinCount(void *p,uint32_t spin) {
    assert(p && !spin && !f.in_worker && f.module_owned);
    if(!f.critical[0] && !f.critical[1]) {f.stream_events=0;f.streaming=1;}
    for(unsigned i=0;i<2;i++)if(!f.critical[i]) {f.critical[i]=p;f.critical_depth[i]=0;f.critical_gets++;return 1;}
    abort();
}
void EnterCriticalSection(void *p) {for(unsigned i=0;i<2;i++)if(f.critical[i]==p) {f.critical_depth[i]++;return;}abort();}
void LeaveCriticalSection(void *p) {for(unsigned i=0;i<2;i++)if(f.critical[i]==p) {assert(f.critical_depth[i]);f.critical_depth[i]--;return;}abort();}
void DeleteCriticalSection(void *p) {
    assert(!f.worker_active && !f.in_worker);
    for(unsigned i=0;i<2;i++)if(f.critical[i]==p) {assert(!f.critical_depth[i]);f.critical[i]=NULL;f.critical_frees++;if(!f.critical[0] && !f.critical[1])f.streaming=0;return;}
    abort();
}
void *CreateFileW(const uint16_t *path,uint32_t access,uint32_t share,void *security,uint32_t disposition,uint32_t flags,void *template) {
    if(flags==0x80) {
        assert(path[0]=='C' && access==0xc0000000 && !share && !security && disposition==2 && !template && !f.file_open);
        f.file_open=1;f.file_creates++;f.file_used=0;return opaque(60);
    }
    assert(path[0]=='\\' && access==0xc0000000 && share==1 && !security && disposition==3 && flags==0x40000000 && !template);f.opens++;return opaque(20);
}
void *CreateEventW(void *security,int manual,int initial,const uint16_t *name) {
    assert(!security && manual && !initial && !name);
    if(!f.in_worker && f.streaming && f.stream_events<2) {
        if(!f.stream_events++) {assert(!f.changed_owned);f.changed_owned=1;f.changed_signalled=0;return opaque(122);}
        assert(!f.space_owned);f.space_owned=1;f.space_signalled=0;return opaque(123);
    }
    if(!f.in_worker) {assert(f.module_owned && !f.cancel_owned);f.cancel_owned=1;f.cancel_signalled=0;return opaque(120);}
    return opaque(30);
}
void *CreateThread(void *security,size_t stack,uint32_t (*entry)(void *),void *context,uint32_t flags,uint32_t *id) {
    assert(!security && stack==0x100000 && entry && (uintptr_t)entry==f.module_entry && f.module_owned && !flags && id && !f.worker_active && f.cancel_owned && !f.in_worker);
    f.worker_active=1;f.worker_done=0;f.worker_entry=entry;f.worker_context=context;*id=77;return opaque(121);
}
int SetEvent(void *event) {
    if(event==opaque(122)) {assert(f.changed_owned);f.changed_signalled=1;return 1;}
    if(event==opaque(123)) {assert(f.space_owned);f.space_signalled=1;return 1;}
    assert(event==opaque(120) && f.cancel_owned && !f.in_worker);f.cancel_signalled=1;return 1;
}
static void run_worker(void) {
    assert(f.worker_active && !f.worker_done && !f.in_worker);f.in_worker=1;assert(!f.worker_entry(f.worker_context));f.in_worker=0;f.worker_done=1;
}
int ResetEvent(void *event) {
    if(event==opaque(122)) {assert(f.changed_owned);f.changed_signalled=0;return 1;}
    if(event==opaque(123)) {assert(f.space_owned);f.space_signalled=0;return 1;}
    assert(event==opaque(30));return 1;
}
int CloseHandle(void *handle) {
    if(handle==opaque(191)) {assert(f.reservation_refs);f.reservation_refs--;return 1;}
    if(handle==opaque(122)) {assert(f.changed_owned && !f.worker_active && !f.in_worker);f.changed_owned=0;return 1;}
    if(handle==opaque(123)) {assert(f.space_owned && !f.worker_active && !f.in_worker);f.space_owned=0;return 1;}
    if(handle==opaque(121)) {assert(f.worker_active && f.worker_done && !f.in_worker);f.worker_active=0;f.worker_closes++;return 1;}
    if(handle==opaque(120)) {assert(f.cancel_owned && !f.worker_active && !f.in_worker);f.cancel_owned=0;f.worker_closes++;return 1;}
    if(handle==opaque(60)) {assert(f.file_open);f.file_open=0;f.file_closes++;return 1;}
    assert(handle==opaque(20) || handle==opaque(30));f.closes++;return 1;
}
static int pending(void *h,void *data,uint32_t size,uint32_t *count,struct sw_overlapped *operation,uint32_t kind) {
    assert(h==opaque(20) && data && count && operation->event==opaque(30));f.calls++;f.buffer=data;f.size=size;f.count=count;f.operation=operation;f.kind=kind;
    *count=0xfefefefe;f.error=997;return 0;
}
int ReadFile(void *h,void *p,uint32_t n,uint32_t *count,struct sw_overlapped *o) {return pending(h,p,n,count,o,SW_READ);}
int WriteFile(void *h,const void *p,uint32_t n,uint32_t *count,struct sw_overlapped *o) {
    if(h==opaque(60)) {assert(f.file_open && !o && n<=sizeof(f.file)-f.file_used);memcpy(f.file+f.file_used,p,n);f.file_used+=n;*count=n;return 1;}
    return pending(h,(void *)p,n,count,o,SW_WRITE);
}
int MultiByteToWideChar(uint32_t cp,uint32_t flags,const char *p,int n,uint16_t *out,int cap) {
    assert(!cp && !flags && n==(int)strlen(p)+1 && cap==260);
    for(int i=0;i<n;i++)out[i]=(unsigned char)p[i];
    return n;
}
uint32_t GetTempPathW(uint32_t n,uint16_t *p) {(void)n;(void)p;abort();}
uint32_t GetTempFileNameW(const uint16_t *p,const uint16_t *prefix,uint32_t u,uint16_t *out) {(void)p;(void)prefix;(void)u;(void)out;abort();}
int DeviceIoControl(void *h,uint32_t c,void *in,uint32_t n,void *out,uint32_t m,uint32_t *count,struct sw_overlapped *o) {
    (void)h;(void)c;(void)in;(void)n;(void)out;(void)m;(void)count;(void)o;abort();
}
uint32_t WaitForSingleObject(void *event,uint32_t ms) {
    if(event==opaque(122)) {assert(ms==5000 && !f.in_worker && f.changed_owned);if(!f.changed_signalled && f.worker_active && !f.worker_done)run_worker();return f.changed_signalled?0:258;}
    if(event==opaque(123)) {assert(ms==100 && f.in_worker && f.space_owned);return f.space_signalled?0:258;}
    if(event==opaque(120)) {assert(!ms && f.cancel_owned && f.in_worker);return f.cancel_signalled?0:258;}
    if(event==opaque(121)) {assert(f.worker_active && !f.in_worker && (!ms || ms==5000));if(ms && !f.worker_done)run_worker();return f.worker_done?0:258;}
    assert(event==opaque(30) && ms==100 && f.in_worker);return f.scenario==PENDING_FOREVER?258:0;
}
int GetOverlappedResult(void *h,struct sw_overlapped *o,uint32_t *count,int wait) {
    assert(h==opaque(20) && o==f.operation && o->event==opaque(30) && !wait);*f.count=0xedededed;
    if(f.kind==SW_WRITE) {
        *count=f.size;
        if(f.scenario==SHORT_SET && f.size==100)*count=99;
        completed_write();
    } else {
        static const uint32_t chunks[]={1,3,7,20,64,2,11};assert(f.offset<f.queued);
        uint32_t n=f.stream_coalesced?65536:f.ui_large_image?4096:chunks[f.read_index++%7];if(n>f.queued-f.offset)n=f.queued-f.offset;if(n>f.size)n=f.size;
        memcpy(f.buffer,f.queue+f.offset,n);f.offset+=n;*count=n;
    }
    return 1;
}
int CancelIo(void *h) {assert(h==opaque(20));f.cancels++;return 1;}
void *SetupDiGetClassDevsW(const struct sw_guid *g,const uint16_t *e,void *w,uint32_t flags) {assert(g->a==0x6bdd1fc6 && !e && !w && flags==0x12);return opaque(40);}
int SetupDiEnumDeviceInterfaces(void *set,void *d,const struct sw_guid *g,uint32_t index,struct sw_interface *item) {
    assert(set==opaque(40) && !d && g->a==0x6bdd1fc6 && item->size==sizeof(*item));item->reserved=index;
    if(index<(f.scenario==MULTIPLE?2u:1u))return 1;
    f.error=259;return 0;
}
int SetupDiGetDeviceInterfaceDetailW(void *set,struct sw_interface *item,void *detail,uint32_t cap,uint32_t *needed,void *d) {
    const char path[]="\\\\?\\usb#vid_03f0&pid_042a&mi_02#instance-0#{6bdd1fc6-810f-11d0-bec7-08002be2092f}";
    assert(set==opaque(40) && !d);*needed=4+2*sizeof(path);
    if(!detail) {assert(!cap);f.error=122;return 0;}
    assert(cap==*needed && *(uint32_t *)detail==(sizeof(void *)==4?6u:8u));uint16_t *p=(void *)((unsigned char *)detail+4);
    for(unsigned i=0;i<sizeof(path);i++)p[i]=(unsigned char)path[i];
    if(item->reserved)p[strlen("\\\\?\\usb#vid_03f0&pid_042a&mi_02#instance-")]='1';
    return 1;
}
int SetupDiDestroyDeviceInfoList(void *set) {assert(set==opaque(40));return 1;}
void *GlobalAlloc(uint32_t flags,size_t n) {
    assert(flags==0x42);
    for(unsigned i=0;i<16;i++)if(!f.global[i]) {
        f.global[i]=calloc(1,n);assert(f.global[i]);f.global_live++;return opaque(70+i);
    }
    abort();
}
void *GlobalLock(void *h) {
    if(h==opaque(69)) {assert(f.memory_handle && f.memory_output && !f.memory_locked);f.memory_locked=1;f.memory_locks++;return f.memory_output;}
    for(unsigned i=0;i<16;i++)if(h==opaque(70+i)) {assert(f.global[i]);return f.global[i];}
    return h; /* Application-owned input ONEVALUE lives in ordinary memory. */
}
size_t GlobalSize(void *h) {
    assert(h==opaque(69) && f.memory_locked);return 16384;
}
int GlobalUnlock(void *h) {
    if(h==opaque(69)) {assert(f.memory_handle && f.memory_locked);f.memory_locked=0;f.memory_unlocks++;return 0;}
    assert(GlobalLock(h));return 0;
}
void *GlobalFree(void *h) {
    for(unsigned i=0;i<16;i++)if(h==opaque(70+i)) {
        assert(f.global[i] && f.global_live);free(f.global[i]);f.global[i]=NULL;f.global_live--;return NULL;
    }
    abort();
}
int PostMessageW(void *h,uint32_t message,uintptr_t w,intptr_t l) {
    if(h==opaque(141)) {assert(f.window_owned && f.window_alive && message==0x40a && (w==0x6aa || w==0x6ad));f.window_posts++;return 1;}
    if(f.ui_mode && message>=0x108b && message<=0x1090) {assert(h==opaque(50) && w && l && !f.in_worker);f.ui_posts++;if(strstr(f.ui_mode,"post-fail"))return 0;f.ui_action=message;f.ui_session=w;f.ui_generation=l;return 1;}
    assert(h==opaque(50) && message==0x108a && w && l && f.in_worker);f.posts++;f.ready_session=w;f.ready_generation=l;return 1;
}
int IsWindow(void *h) {return f.scenario!=INVALID_WINDOW && h==opaque(50);}
static struct tw_identity app={.id=42},identity={.id=77};
static uint16_t call(uint32_t dg,uint16_t dat,uint16_t msg,void *p) {return DS_Entry(&app,dg,dat,msg,p);}
static uint16_t dsm(const struct tw_identity *src,const struct tw_identity *dst,uint32_t dg,uint16_t dat,uint16_t msg,void *data) {
    assert(src->id==identity.id && dst->id==app.id && !memcmp(dst,&app,sizeof(app)) && dg==1 && !dat && (msg==0x101 || msg==0x102) && !data && !f.in_worker);f.dsm_calls++;if(msg==0x101)f.dsm_ready++;else f.dsm_close++;return 0;
}
void *LoadLibraryW(const uint16_t *name) {const char expected[]="TWAIN_32.DLL";for(unsigned i=0;i<sizeof(expected);i++)assert(name[i]==(unsigned char)expected[i]);f.dsm_loads++;return opaque(110);}
tw_dsm_entry GetProcAddress(void *module,const char *name) {assert(module==opaque(110) && !strcmp(name,"DSM_Entry"));f.dsm_gets++;return dsm;}
int GetModuleHandleExW(uint32_t flags,const uint16_t *address,void **out) {
    assert(flags==4 && address && out && !f.in_worker && !f.worker_active);
    if((uintptr_t)address==(uintptr_t)tw_progress_win32_procedure) {assert(!f.window_owned);f.window_owned=1;f.window_gets++;*out=opaque(140);return 1;}
    if((uintptr_t)address==(uintptr_t)tw_settings_win32_procedure) {
        assert(f.ui_mode && !f.settings_owned);f.settings_gets++;
        if(strstr(f.ui_mode,"module-fail"))return 0;
        f.settings_owned=1;*out=opaque(150);return !strstr(f.ui_mode,"module-dirty");
    }
    assert(!f.module_owned);f.module_owned=1;f.module_gets++;f.module_entry=(uintptr_t)address;*out=opaque(130);return 1;
}
int FreeLibrary(void *module) {
    if(module==opaque(140)) {assert(f.window_owned && !f.window_alive && !f.worker_active && !f.module_owned && (!f.live || (f.settings_owned && f.live==f.ui_nav_total+1)) && !f.in_worker);f.window_owned=0;f.window_frees++;return 1;}
    if(module==opaque(130)) {assert(f.module_owned && !f.in_worker && !f.worker_active && !f.cancel_owned && (!f.live || (f.settings_owned && f.live==f.ui_nav_total+1)));f.module_owned=0;f.module_frees++;return 1;}
    if(module==opaque(150)) {assert(f.settings_owned && !f.settings_alive && !f.live && !f.worker_active && !f.in_worker);f.settings_owned=0;f.settings_frees++;return 1;}
    assert(module==opaque(110));f.dsm_frees++;return 1;
}
int InitCommonControlsEx(const struct tw_common_controls *c) {assert(c->size==8 && !f.in_worker && ((c->classes==0x20 && f.window_owned) || (c->classes==0x10 && f.settings_owned)));return 1;}
void *CreateDialogIndirectParamW(void *module,const void *template,void *parent,tw_dialog_procedure proc,intptr_t init) {
    if(module==opaque(150)) {
        const uint16_t *words=template;assert(parent==opaque(50) && proc==tw_settings_win32_procedure && init && words[4]==58 && f.settings_owned && !f.settings_alive);f.settings_creates++;
        if(strstr(f.ui_mode,"create-fail"))return NULL;
        f.settings_dialog=proc;f.settings_alive=1;assert(proc(opaque(151),0x110,0,init)==1);
        const struct tw_identity origin={.id=42};assert(DS_Entry(&origin,1,3,TWC_CLOSEDS,NULL)==TWC_FAILURE);f.ui_reentries++;
        return strstr(f.ui_mode,"create-dirty")?NULL:opaque(151);
    }
    const uint16_t *p=template;assert(module==opaque(140) && parent==(f.ui_mode?opaque(151):opaque(50)) && proc==tw_progress_win32_procedure && init && p[4]==3 && !f.in_worker && !f.window_alive);
    f.dialog=proc;f.window_creates++;f.window_alive=1;assert(proc(opaque(141),0x110,0,init)==1);
    if(f.reenter_window) {const struct tw_identity origin={.id=42};assert(DS_Entry(&origin,1,3,TWC_CLOSEDS,NULL)==TWC_FAILURE && !f.window_destroys && f.window_owned);f.reentered_window++;}
    return opaque(141);
}
int DestroyWindow(void *window) {
    if(window==opaque(151)) {
        assert(f.settings_owned && f.settings_alive && !f.worker_active && !f.module_owned && !f.in_worker);f.settings_destroys++;
        if(strstr(f.ui_mode,"destroy-fail"))return 0;
        if(f.pane_proc && !strstr(f.ui_mode,"child-ncdestroy-missing"))assert(!f.pane_proc(opaque(152),0x82,0,0,f.pane_id,f.pane_data));
        if(!strstr(f.ui_mode,"ncdestroy-missing") || strstr(f.ui_mode,"child-ncdestroy-missing"))assert(!f.settings_dialog(window,0x82,0,0));
        f.settings_alive=0;return 1;
    }
    assert(window==opaque(141) && f.window_owned && f.window_alive && !f.worker_active && !f.module_owned && (!f.live || (f.settings_owned && f.live==f.ui_nav_total+1)) && !f.in_worker);f.window_destroys++;assert(!f.dialog(window,0x82,0,0));f.window_alive=0;return 1;}
int ShowWindow(void *window,int show) {
    if(window==opaque(190) || window==opaque(191) || window==opaque(192) || window==opaque(193)) {assert(f.settings_alive && !f.in_worker && (show==0 || show==1));unsigned bit=1u<<(unsigned)((uintptr_t)window-(uintptr_t)opaque(190));if(show)f.ui_nav_visible|=bit;else f.ui_nav_visible&=~bit;return 0;}
    if(window==opaque(151)) {assert(f.settings_alive && !f.in_worker && (show==0 || show==1));f.settings_show=(unsigned)show;return 0;}
    assert(window==opaque(141) && f.window_alive && (show==0 || show==1) && !f.in_worker);f.window_show=(unsigned)show;return 0;}
int IsWindowVisible(void *window) {assert(window && !f.in_worker);return 1;}
void *SetActiveWindow(void *window) {assert(window==opaque(141) && f.window_alive && !f.in_worker);return NULL;}
int IsDialogMessageW(void *window,struct tw_win32_message *message) {assert((window==opaque(141) || (f.ui_mode && window==opaque(151))) && message && !f.in_worker);return 0;}
intptr_t SendDlgItemMessageW(void *window,int id,uint32_t message,uintptr_t w,intptr_t l) {
    if(window==opaque(151)) {
        assert(f.settings_alive && !f.in_worker);
        if(id==1067) {assert(!w && (message==0x465 || message==0x467) && l>=0 && l<8);if(message==0x467)f.ui_nav_position=(unsigned)l;return 0;}
        if(id==1007 || id==1008) {
            if(message==0xc5) {assert(w==65535 && !l);f.ui_size_limits++;return 0;}
            assert(message==0xb1 && !w && l==-1);f.ui_size_select=(unsigned)id;return 0;
        }
        if(id==1123) {if(message==0xf1) {f.ui_keep_ratio=(unsigned)w;return 0;}assert(message==0xf0);return f.ui_keep_ratio;}
        if(id==1130) {if(message==0xf1) {f.ui_invert=(unsigned)w;return 0;}assert(message==0xf0);return f.ui_invert;}
        if(id>=1101 && id<=1104) {if(message==0xf1) {if(w)f.ui_pixel=(unsigned)(id-1101);return 0;}assert(message==0xf0);return (unsigned)(id-1101)==f.ui_pixel;}
        assert(id==1016 || id==1014 || id==1020 || id==1150);if(message==0x143) {assert(l);return 0;}
        if(message==0x14e) {if(id==1016)f.ui_dpi=(unsigned)w;else if(id==1020)f.ui_scale=(unsigned)w;else if(id==1150)f.ui_dimension_unit=(unsigned)w;else f.ui_palette=(unsigned)w;return (intptr_t)w;}
        assert(message==0x147);return (intptr_t)(id==1016?f.ui_dpi:id==1020?f.ui_scale:id==1150?f.ui_dimension_unit:f.ui_palette);
    }
    assert(window==opaque(141) && f.window_alive && id==1026 && (message==0x406 || message==0x2001 || message==0x409 || message==0x402) && !f.in_worker);(void)w;(void)l;return 0;}
static void size_readout(void) {
    unsigned n=0;memset(f.ui_size_text[0],0,128);
    for(unsigned i=0;f.ui_size_fields[0][i] && n<60;i++)f.ui_size_text[0][n++]=f.ui_size_fields[0][i];
    f.ui_size_text[0][n++]=' ';f.ui_size_text[0][n++]='x';f.ui_size_text[0][n++]=' ';
    for(unsigned i=0;f.ui_size_fields[1][i] && n<63;i++)f.ui_size_text[0][n++]=f.ui_size_fields[1][i];
}
int SetDlgItemTextW(void *window,int id,const uint16_t *value) {
    if(window==opaque(151) && (id==1007 || id==1008)) {
        assert(f.settings_alive && value && !f.in_worker);unsigned i=0;memset(f.ui_size_fields[id-1007],0,sizeof(f.ui_size_fields[0]));
        do {assert(i<511);f.ui_size_fields[id-1007][i]=value[i];}while(value[i++]);size_readout();return 1;
    }
    if(window==opaque(151)) {assert(f.settings_alive && value && !f.in_worker);if(id>=1110 && id<=1113) {unsigned i=0;do {assert(i<39);f.ui_dimensions[id-1110][i]=value[i];}while(value[i++]);}else if(id==1151 || id==1152) {unsigned i=0;memset(f.ui_size_text[id-1151],0,sizeof(f.ui_size_text[0]));do {assert(i<63);f.ui_size_text[id-1151][i]=value[i];}while(value[i++]);}else assert(id==1012);return 1;}
    assert(window==opaque(141) && f.window_alive && id==1027 && value && !f.in_worker);return 1;}
int PeekMessageW(struct tw_win32_message *message,void *window,uint32_t min,uint32_t max,uint32_t remove) {assert(message && window==opaque(141) && !min && !max && remove==1 && !f.in_worker);return 0;}
int TranslateMessage(const struct tw_win32_message *message) {(void)message;abort();}
intptr_t DispatchMessageW(const struct tw_win32_message *message) {(void)message;abort();}
void *GetDlgItem(void *window,int id) {assert(window==opaque(151) && (id==1019 || id==1007 || id==1008 || id==1026 || id==1067 || id==1068 || id==1069 || id==1071 || (id>=1140 && id<=1144)) && f.settings_alive);return opaque(id==1019?152:id==1007?180:id==1008?181:id==1026?195:id==1067?190:id==1068?191:id==1069?192:id==1071?193:160+(uintptr_t)(id-1140));}
int GetClientRect(void *window,struct ts_rect *area) {assert(window==opaque(152) && area);if(f.ui_bad_viewport)return 0;*area=(struct ts_rect){0,0,f.ui_thin?4:f.ui_crop_pane?340:34,f.ui_thin?40:f.ui_crop_pane?260:26};return 1;}
int EnableWindow(void *window,int enabled) {assert(f.settings_alive);for(unsigned i=0;i<4;i++)if(window==opaque(160+i)) {f.ui_channels_enabled[i]=(unsigned)!!enabled;return 1;}if(window==opaque(164)) {f.ui_sharpen_enabled=(unsigned)!!enabled;return 1;}if(window==opaque(195)) {f.ui_contrast_enabled=(unsigned)!!enabled;return 1;}assert(window==opaque(151));f.settings_enabled=(unsigned)!!enabled;return 1;}
int MessageBoxW(void *window,const uint16_t *text,const uint16_t *caption,uint32_t flags) {
    assert(window==opaque(151) && text && text[0] && caption && caption[0] && flags==0x31 && f.settings_owned && !f.worker_active && !f.in_worker);
    f.ui_message_calls++;if(f.ui_message_hook)f.ui_message_hook();return f.ui_message_reply;
}
uintptr_t SetTimer(void *window,uintptr_t id,uint32_t ms,ts_timer_procedure proc) {assert(window==opaque(151) && id==0x72be && ms==400 && !proc);f.ui_timer=1;return id;}
int KillTimer(void *window,uintptr_t id) {assert(window==opaque(151) && id==0x72be);f.ui_timer=0;return 1;}
int16_t GetKeyState(int key) {assert(key==0xa2 || key==0xa3);return strstr(f.ui_mode,"ctrl")?(int16_t)-32768:0;}
int InvalidateRect(void *window,const struct ts_rect *area,int erase) {assert(window==opaque(152) && f.settings_alive && !area && (erase==0 || erase==1));return 1;}
uint32_t GetDlgItemInt(void *window,int id,int *good,int sign) {assert(window==opaque(151) && good && sign==1 && (id==1025 || id==1026 || (id>=1140 && id<=1144)));*good=!strstr(f.ui_mode,"invalid-settings");return (uint32_t)(id==1025?f.ui_brightness:id==1026?f.ui_contrast:id==1144?f.ui_sharpen:f.ui_rgb[id-1140]);}
int SetDlgItemInt(void *window,int id,uint32_t value,int sign) {if(id==1068 || id==1069) {assert(window==opaque(151) && !sign && value<=8);if(id==1068)f.ui_nav_current=value;else f.ui_nav_total=value;return 1;}assert(window==opaque(151) && sign==1 && (id==1025 || id==1026 || (id>=1140 && id<=1144)));if(id==1025)f.ui_brightness=(int32_t)value;else if(id==1026)f.ui_contrast=(int32_t)value;else if(id==1144)f.ui_sharpen=(int32_t)value;else f.ui_rgb[id-1140]=(int32_t)value;return 1;}
static intptr_t native_dialog_result;
intptr_t SetWindowLongPtrW(void *window,int index,intptr_t value) {assert(window==opaque(151) && !index && value==1);intptr_t old=native_dialog_result;native_dialog_result=value;return old;}
int FillRect(void *dc,const struct ts_rect *area,void *brush) {assert(dc==opaque(153) && area && (brush==opaque(154) || brush==opaque(158)));native_dialog_result=0;return 1;}
void *GetStockObject(int index) {assert(index==2 || index==4);return opaque(index==2?154:158);}
uint32_t GetDlgItemTextW(void *window,int id,uint16_t *text,int capacity) {
    if(id==1007 || id==1008) {
        assert(window==opaque(151) && f.settings_alive && text && capacity==65536 && !f.in_worker);unsigned i=0;
        do {assert(i<512);text[i]=f.ui_size_fields[id-1007][i];}while(text[i++]);return i-1;
    }
    assert(window==opaque(151) && f.settings_alive && id>=1110 && id<=1113 && text && capacity==32 && !f.in_worker);
    unsigned i=0;while(i+1<(unsigned)capacity && f.ui_dimensions[id-1110][i]) {text[i]=f.ui_dimensions[id-1110][i];i++;}text[i]=0;return i;
}
int GetWindowTextLengthW(void *window) {
    assert((window==opaque(180) || window==opaque(181)) && f.settings_alive && !f.in_worker);
    if(f.ui_size_long)return 65536;
    unsigned n=0;while(f.ui_size_fields[window==opaque(180)?0:1][n]) {n++;assert(n<512);}return (int)n;
}
int GetStringTypeW(uint32_t kind,const uint16_t *text,int count,uint16_t *category) {
    assert(kind==1 && text && count==1 && category && f.settings_alive && !f.in_worker);f.ui_size_unicode++;*category=text[0]==0x3000?8:0;return 1;
}
int SetWindowSubclass(void *window,ts_subclass_procedure proc,uintptr_t id,uintptr_t data) {
    assert(window==opaque(152) && proc==tw_settings_win32_pane_procedure && id==0x1136 && data && f.settings_owned && !f.pane_proc && !f.in_worker);f.subclass_gets++;
    if(strstr(f.ui_mode,"subclass-fail"))return 0;
    f.pane_proc=proc;f.pane_id=id;f.pane_data=data;return 1;
}
int RemoveWindowSubclass(void *window,ts_subclass_procedure proc,uintptr_t id) {
    assert(window==opaque(152) && proc==f.pane_proc && id==f.pane_id && f.settings_owned && !f.in_worker);f.subclass_removes++;
    if(strstr(f.ui_mode,"remove-fail"))return 0;
    f.pane_proc=NULL;return 1;
}
intptr_t DefSubclassProc(void *window,uint32_t msg,uintptr_t w,intptr_t l) {(void)msg;(void)w;(void)l;assert(window==opaque(152) && f.settings_owned && !f.in_worker);return 0;}
void *SetCapture(void *window) {
    assert(window==opaque(152) && f.settings_owned && !f.in_worker);f.capture_gets++;void *old=f.capture;
    if(!strstr(f.ui_mode,"capture-fail"))f.capture=window;
    return old;
}
void *GetCapture(void) {assert(!f.in_worker);return f.capture;}
int ReleaseCapture(void) {
    assert(f.capture==opaque(152) && f.pane_proc && f.settings_owned && !f.in_worker);f.capture=NULL;f.capture_releases++;
    assert(!f.pane_proc(opaque(152),0x215,0,0,f.pane_id,f.pane_data));return 1;
}
void *SetFocus(void *window) {assert((window==opaque(152) || window==opaque(180) || window==opaque(181)) && f.settings_owned && !f.in_worker);if(window!=opaque(152))f.ui_size_focus=window==opaque(180)?1007:1008;return NULL;}
void *LoadCursorW(void *module,const uint16_t *id) {assert(!module && !f.in_worker);f.ui_cursor=(unsigned)(uintptr_t)id;return opaque(157);}
void *SetCursor(void *cursor) {assert(cursor==opaque(157) && !f.in_worker);return NULL;}
int DrawFocusRect(void *dc,const struct ts_rect *rect) {assert(dc==opaque(153) && rect && f.settings_owned && !f.in_worker);f.ui_tracker=*rect;f.ui_focus_rect++;return 1;}
static uint32_t ui_le32(const unsigned char *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
int StretchDIBits(void *dc,int x,int y,int w,int h,int sx,int sy,int sw,int sh,const void *pixels,const void *info,uint32_t usage,uint32_t operation) {
    const unsigned char *p=info;assert(dc==opaque(153) && x>=0 && y>=0 && w>0 && h>0 && sw>0 && sh>0 && x+w<=(f.ui_thin?4:f.ui_crop_pane?340:34) && y+h<=(f.ui_thin?40:f.ui_crop_pane?260:26) && !sx && !sy && !usage && operation==0xcc0020 && p[0]==40 && ui_le32(p+4)==(unsigned)sw && ui_le32(p+8)==(unsigned)sh && !f.worker_active && f.live>=2 && info!=f.ui_freeing);
    uint32_t args[6]={(uint32_t)x,(uint32_t)y,(uint32_t)w,(uint32_t)h,(uint32_t)sw,(uint32_t)sh};memcpy(f.ui_draw_args,args,sizeof(args));
    uint32_t header=40+4*ui_le32(p+32),bytes=header+ui_le32(p+20);assert(pixels==p+header && bytes<=sizeof(f.ui_dib));
    if(f.ui_drawn && !strstr(f.ui_mode,"orientation-") && !strstr(f.ui_mode,"ui-live-") && !strstr(f.ui_mode,"ui-color-") && !strstr(f.ui_mode,"ui-sat-") && !strstr(f.ui_mode,"ui-pipe-") && !strstr(f.ui_mode,"ui-crop-"))assert(f.ui_dib_bytes==bytes && !memcmp(f.ui_dib,p,bytes));else {memcpy(f.ui_dib,p,bytes);f.ui_dib_bytes=bytes;}
    f.ui_drawn++;
    assert(call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==TWC_FAILURE && f.settings_alive && f.settings_owned);f.ui_reentries++;
    return h;
}
static void set(unsigned cap,unsigned type,uint32_t item) {
    struct tw_onevalue value={(uint16_t)type,item};struct tw_capability c={(uint16_t)cap,5,&value};assert(call(1,1,TWC_SET,&c)==0);
}
static uint32_t current(unsigned cap) {
    struct tw_capability c={(uint16_t)cap,0,NULL};assert(call(1,1,TWC_GETCURRENT,&c)==0);
    unsigned char *value=GlobalLock(c.handle);uint32_t item=0;
    if(c.container==5)memcpy(&item,value+2,4);
    else {assert(c.container==4);uint16_t type;uint32_t count,index;memcpy(&type,value,2);memcpy(&count,value+2,4);memcpy(&index,value+6,4);
        unsigned size=type==7?4:2;assert(index<count);memcpy(&item,value+14+index*size,size);}GlobalUnlock(c.handle);GlobalFree(c.handle);return item;
}
static void region(unsigned left,unsigned top,unsigned right,unsigned bottom) {
    const unsigned coordinates[]={left,top,right,bottom};struct tw_image_layout layout={0};struct tw_fix values[4];
    for(unsigned i=0;i<4;i++) {uint32_t raw=(coordinates[i]*65536+500)/1000;values[i].whole=(int16_t)(raw>>16);values[i].fraction=(uint16_t)raw;}
    memcpy(&layout.frame,values,sizeof(values));assert(call(2,TWC_IMAGE_LAYOUT,TWC_SET,&layout)==0);
}
/* Compare each transfer's decoded canonical RGB pixels to frozen output
 * from actual acquired SDK resize instructions, with explicit edit fixtures. */
static uint32_t le32(const unsigned char *p) {uint32_t n;memcpy(&n,p,4);return n;}
static uint64_t high_hash(const unsigned char *data,uint32_t width,uint32_t height,
                          uint32_t stride,unsigned pixel,int bottom_up,int bgr,const unsigned char *palette,unsigned padding) {
    uint64_t hash=UINT64_C(14695981039346656037);
    for(uint32_t y=0;y<height;y++) {
        const unsigned char *row=data+(bottom_up?height-1-y:y)*stride;
        for(uint32_t x=0;x<width;x++)for(unsigned c=0;c<3;c++) {
            unsigned index=pixel==0?((row[x/8]&(128u>>(x&7)))?1u:0u):row[x];
            unsigned value=palette?palette[4*index+2-c]:pixel==0?((row[x/8]&(128u>>(x&7)))?255u:0u):pixel==1?row[x]:row[3*x+(bgr?2-c:c)];
            hash=(hash^value)*UINT64_C(1099511628211);
        }
        uint32_t used=pixel==0?(width+7)/8:width*(pixel==1?1:3);
        for(uint32_t i=used;i<stride;i++)assert(row[i]==padding);
        if(pixel==0 && (width&7))assert(!(row[used-1]&((1u<<(8-(width&7)))-1)));
    }
    return hash;
}
static void high_transfer(unsigned repeat,struct tw_ui *ui) {
    unsigned factor=f.high_dpi>1200?f.high_dpi/1200:1,index=factor==2?0:factor==4?1:factor==8?2:3;
    unsigned width=3*factor,height=2*factor,pixel=f.high_pixel;
    unsigned edit_index=factor==1?0:index+1;
    uint64_t expected=f.edit?contrast_vectors[pixel][edit_index][f.high_xfer][f.high_brightness][f.contrast_index]:high_vectors[pixel][index][f.high_xfer][f.high_brightness];
    struct tw_image_info info={0};assert(!call(2,0x101,TWC_GET,&info));
    assert(info.width==(int32_t)width && info.height==(int32_t)height && info.pixel_type==(int16_t)pixel);
    assert(info.x_dpi.whole==(int16_t)f.high_dpi && info.y_dpi.whole==(int16_t)f.high_dpi && !info.x_dpi.fraction && !info.y_dpi.fraction);
    assert(info.samples==(pixel==2?3:1) && info.bits_per_pixel==(pixel==0?1:pixel==1?8:24));
    assert(f.starts==repeat+1 && f.releases==repeat+1 && f.live==(f.streaming?1u:3u));
    void *dib=NULL;
    if(f.high_xfer==2) {
        unsigned char out[16384];memset(out,0xa5,sizeof(out));struct tw_image_memory m={0};
        m.memory=(struct tw_memory){9,sizeof(out),out};assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&m)==6);
        unsigned stride=((pixel==0?(width+7)/8:width*(pixel==1?1:3))+3)&~3u;
        assert(m.columns==width && m.rows==height && !m.x_offset && !m.y_offset && m.bytes_per_row==stride && m.bytes_written==stride*height && out[m.bytes_written]==0xa5);
        assert(high_hash(out,width,height,stride,pixel,0,0,NULL,pixel==0?0:0xa5)==expected);
    } else {
        unsigned char *p;unsigned header,stride,encoded_pixel;
        if(f.high_xfer==1) {
            assert(call(2,TWC_IMAGE_FILE,TWC_GET,NULL)==6 && f.file[0]=='B' && f.file[1]=='M');p=f.file+14;
            assert(f.file_used==le32(f.file+2) && le32(f.file+10)==54 && f.file_creates==2*(repeat+1) && f.file_closes==f.file_creates && !f.file_open);
            header=40;encoded_pixel=2;
        } else {
            assert(call(2,TWC_IMAGE_NATIVE,TWC_GET,&dib)==6 && dib);p=GlobalLock(dib);
            header=40+(pixel==0?8:pixel==1?1024:0);encoded_pixel=pixel;
            if(pixel==0) {assert(le32(p+32)==2);for(unsigned i=0;i<2;i++)assert(le32(p+40+4*i)==(f.edit?contrast_levels[f.contrast_index][255*i]:255*i)*0x010101u);}
            if(pixel==1)for(unsigned i=0;i<256;i++) {unsigned value=gray_brightness_levels[f.high_brightness][i];assert(le32(p+40+4*i)==(f.edit?contrast_levels[f.contrast_index][value]:value)*0x010101u);}
        }
        stride=(((width*(encoded_pixel==0?1:encoded_pixel==1?8:24)+7)/8)+3)&~3u;
        assert(le32(p)==40 && le32(p+4)==width && le32(p+8)==height && p[12]==1 && !p[13] && p[14]==(encoded_pixel==0?1:encoded_pixel==1?8:24));
        assert(le32(p+24)==(f.high_dpi*10000+127)/254 && le32(p+28)==le32(p+24));
        assert(high_hash(p+header,width,height,stride,encoded_pixel,1,1,encoded_pixel<=1?p+40:NULL,0)==expected);
        if(f.high_xfer==1)assert(f.file_used==54+stride*height);
        else GlobalUnlock(dib);
    }
    struct tw_pending pending={0};assert(!call(1,5,TWC_ENDXFER,&pending) && !pending.count && !f.live);
    assert(!call(1,9,TWC_DISABLEDS,ui) && !call(1,3,TWC_CLOSEDS,NULL));
    if(dib) {
        unsigned char *p=GlobalLock(dib);assert(le32(p+4)==width && le32(p+8)==height);
        unsigned header=40+(pixel==0?8:pixel==1?1024:0),stride=((((width*(pixel==0?1:pixel==1?8:24)+7)/8)+3)&~3u);
        assert(high_hash(p+header,width,height,stride,pixel,1,1,pixel<=1?p+40:NULL,0)==expected);
        GlobalUnlock(dib);GlobalFree(dib);
    }
    assert(!f.global_live);
}
static uint64_t indexed_hash(const void *data,uint32_t bytes) {
    const unsigned char *p=data;uint64_t h=UINT64_C(14695981039346656037);for(uint32_t i=0;i<bytes;i++)h=(h^p[i])*UINT64_C(1099511628211);return h;
}
static void run_indexed(void) {
    const struct indexed_vector *v=indexed_vectors+f.indexed_index;
    for(unsigned repeat=0;repeat<(f.scenario==INDEXED?2u:1u);repeat++) {
        assert(!call(1,TWC_IDENTITY,TWC_OPENDS,&identity));set(0x101,4,3);set(0x103,4,f.indexed_xfer);set(0x1118,7,v->dpi);set(0x1101,4,(uint32_t)v->brightness);
        assert(!twain_capture_set_contrast(v->contrast) && !twain_capture_set_palette_selector(v->selector));region(0,0,100,100);
        f.selected_dpi=v->dpi>1200?1200:v->dpi;f.selected_pixel=2;f.top=f.left=0;f.bottom=f.right=10;
        if(f.indexed_xfer==1) {struct tw_setup_file setup={0};memcpy(setup.name,"C:\\scan\\output.bmp",19);setup.format=2;assert(!call(1,TWC_SETUP_FILE,TWC_SET,&setup));}
        struct tw_ui ui={0,0,opaque(50)};uint16_t enabled=call(1,TWC_UI,TWC_ENABLEDS,&ui);
        if(!enabled)run_worker();
        if(f.scenario==INDEXED_BAD_SYSTEM) {
            struct tw_status status;assert(enabled==0 && !f.live && f.opens==1 && f.starts==1 && f.releases==1 && f.closes==2 && f.posts==1 && f.system_reads==2 && f.palette_gets==2 && f.palette_releases==2);assert(!call(1,TWC_STATUS,TWC_GET,&status) && status.condition==5);assert(!call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL));return;
        }
        if(f.indexed_failure) {
            struct tw_status status;assert(enabled==0 && !f.live && f.posts==1 && !call(1,TWC_STATUS,TWC_GET,&status) && status.condition==2);
            if(f.indexed_failure==1)assert(!f.calls && !f.opens && !f.starts);
            else {
                assert(f.opens==1 && f.starts==1 && f.releases==1 && f.closes==2);assert(!twain_capture_set_palette_selector(1002));struct tw_palette8 cache;
                assert(!call(2,TWC_PALETTE8,TWC_GET,&cache) && cache.count==256 && !cache.colors[1].red && !cache.colors[1].green && cache.colors[1].blue==51);
            }
            assert(!call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL));return;
        }
        assert(!enabled && f.live==(f.streaming?1u:3u) && f.starts==repeat+1 && f.releases==repeat+1 && f.posts==repeat+1 && f.closes==2*(repeat+1));
        assert(f.palette_gets==(repeat+1)*(v->selector==1004?2u:1u) && f.palette_releases==f.palette_gets);
        assert(twain_capture_set_contrast(0)==11 && twain_capture_set_palette_selector(0)==11);
        struct tw_palette8 visible;assert(!call(2,TWC_PALETTE8,TWC_GET,&visible) && visible.count==256 && !visible.type && indexed_hash(&visible,sizeof(visible))==v->cache);
        struct {void *window;uint32_t message;uintptr_t w;intptr_t l;} message={opaque(50),0x108a,f.ready_session,f.ready_generation};struct tw_event event={&message,0x5a5a};assert(call(1,TWC_EVENT,TWC_PROCESSEVENT,&event)==5 && event.message==0x5a5a && f.dsm_ready==repeat+1 && f.dsm_loads==f.dsm_calls && f.dsm_gets==f.dsm_calls && f.dsm_frees==f.dsm_calls);
        struct tw_image_info info;assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info) && info.width==(int32_t)v->width && info.height==(int32_t)v->height && info.pixel_type==3 && info.samples==1 && info.bits[0]==8 && info.bits_per_pixel==8 && info.x_dpi.whole==(int16_t)v->dpi && info.y_dpi.whole==(int16_t)v->dpi);
        uint32_t total=v->width*v->height,memory_stride=(v->width+3)&~3u,payload_bytes=0;unsigned char *indices=malloc(memory_stride*v->height),*payload=NULL;void *dib=NULL;assert(indices);
        if(f.indexed_xfer==2) {
            uint32_t rows=0,at=0;
            while(rows<v->height) {
                unsigned char chunk[16416];memset(chunk,0xa5,sizeof(chunk));struct tw_image_memory x={0};f.memory_output=chunk+16;x.memory=(struct tw_memory){f.memory_handle?17u:9u,16384,f.memory_handle?opaque(69):chunk+16};uint16_t result=call(2,TWC_IMAGE_MEMORY,TWC_GET,&x);
                assert((result==0 || result==6) && x.columns==v->width && x.rows && x.bytes_per_row==memory_stride && x.y_offset==rows && !x.x_offset && x.bytes_written==x.rows*memory_stride && x.bytes_written<=memory_stride*v->height-at);memcpy(indices+at,chunk+16,x.bytes_written);at+=x.bytes_written;rows+=x.rows;
                for(unsigned y=0;y<x.rows;y++)for(unsigned k=v->width;k<memory_stride;k++)assert(chunk[16+y*memory_stride+k]==0xa5);
                assert(!f.memory_locked && f.memory_locks==f.memory_unlocks);f.memory_output=NULL;
                for(unsigned k=0;k<16;k++)assert(chunk[k]==0xa5 && chunk[16+x.bytes_written+k]==0xa5);
                assert((result==6)==(rows==v->height));
            }
            uint64_t hash=UINT64_C(14695981039346656037);for(unsigned y=0;y<v->height;y++)for(unsigned x=0;x<v->width;x++)hash=(hash^indices[y*memory_stride+x])*UINT64_C(1099511628211);
            assert(hash==v->indices);payload=indices;payload_bytes=memory_stride*v->height;
        } else if(!f.indexed_xfer) {
            assert(call(2,TWC_IMAGE_NATIVE,TWC_GET,&dib)==6 && dib);unsigned char *p=GlobalLock(dib);uint32_t count=le32(p+32),header=40+4*count,stride=(v->width+3)&~3u;
            assert(le32(p)==40 && le32(p+4)==v->width && le32(p+8)==v->height && p[12]==1 && p[14]==8 && count==v->count && le32(p+20)==stride*v->height && le32(p+24)==(v->dpi*10000+127)/254);
            assert(indexed_hash(p+40,count*4)==v->palette);
            for(unsigned y=0;y<v->height;y++) {const unsigned char *row=p+header+(v->height-1-y)*stride;memcpy(indices+y*v->width,row,v->width);for(unsigned x=v->width;x<stride;x++)assert(!row[x]);}
            assert(indexed_hash(indices,total)==v->indices && high_hash(p+header,v->width,v->height,stride,1,1,0,p+40,0)==v->rgb);GlobalUnlock(dib);payload=p;payload_bytes=header+stride*v->height;
        } else {
            assert(call(2,TWC_IMAGE_FILE,TWC_GET,NULL)==6 && f.file[0]=='B' && f.file[1]=='M' && f.file_used==le32(f.file+2) && le32(f.file+10)==54);uint32_t stride=(v->width*3+3)&~3u;
            assert(f.file_used==54+stride*v->height && f.file[28]==24 && high_hash(f.file+54,v->width,v->height,stride,2,1,1,NULL,0)==v->rgb);payload=f.file;payload_bytes=f.file_used;
        }
        struct tw_pending pending;assert(!call(1,TWC_PENDING,TWC_ENDXFER,&pending) && !pending.count && !f.live);
        assert(!f.module_owned && f.module_gets==f.module_frees);
        assert(!twain_capture_set_palette_selector(v->selector==1004?1004:1002));struct tw_palette8 published;assert(!call(2,TWC_PALETTE8,TWC_GET,&published) && indexed_hash(&published,sizeof(published))==v->cache);
        assert(!call(1,TWC_UI,TWC_DISABLEDS,&ui) && !call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL));
        if(f.indexed_dump) {
            uint32_t header[8]={UINT32_C(0x31445849),repeat,f.indexed_xfer,(uint32_t)info.width,(uint32_t)info.height,(uint32_t)info.x_dpi.whole,payload_bytes,sizeof(visible)};
            assert(fwrite(header,1,sizeof(header),stdout)==sizeof(header));assert(fwrite(&visible,1,sizeof(visible),stdout)==sizeof(visible));assert(fwrite(&published,1,sizeof(published),stdout)==sizeof(published));assert(fwrite(payload,1,payload_bytes,stdout)==payload_bytes);
        }
        if(dib) {unsigned char *p=GlobalLock(dib);assert(le32(p+32)==v->count && indexed_hash(p+40,v->count*4)==v->palette);GlobalUnlock(dib);GlobalFree(dib);}free(indices);assert(!f.global_live);
    }
    if(f.memory_handle)assert(f.indexed_xfer==2 && f.memory_locks && f.memory_locks==f.memory_unlocks && !f.memory_locked);
}
static void ui_event(uint32_t message,uintptr_t session,intptr_t generation) {
    struct tw_win32_message m={0};m.window=opaque(50);m.message=message;m.w=session;m.l=generation;struct tw_event event={&m,0x6767};assert(call(1,TWC_EVENT,TWC_PROCESSEVENT,&event)==TWC_NOTDSEVENT && event.message==0x6767);
}
static void ui_dispatch(void) {unsigned message=f.ui_action;f.ui_action=0;assert(message>=0x108b && message<=0x1090);ui_event(message,f.ui_session,f.ui_generation);}
static void ui_button(unsigned id) {if(id==1123)f.ui_keep_ratio=!f.ui_keep_ratio;if(id>=1101 && id<=1104)f.ui_pixel=id-1101;assert(f.settings_dialog(opaque(151),0x111,id,(intptr_t)opaque(159))==1);}
static void ui_draw(void) {assert(!f.worker_active && !f.module_owned);native_dialog_result=0;struct ts_draw_item item={.type=5,.id=1019,.window=opaque(152),.dc=opaque(153),.area={0,0,f.ui_thin?4:f.ui_crop_pane?340:34,f.ui_thin?40:f.ui_crop_pane?260:26}};assert(f.settings_dialog(opaque(151),0x2b,1019,(intptr_t)&item)==1 && native_dialog_result==1);}
static void ui_text(unsigned field,const char *value) {unsigned i=0;assert(field<4);do {assert(i<39);f.ui_dimensions[field][i]=(unsigned char)value[i];}while(value[i++]);}
static void ui_assert_roi(unsigned left,unsigned top,unsigned right,unsigned bottom) {
    struct tw_image_layout layout={0};assert(!call(2,TWC_IMAGE_LAYOUT,TWC_GET,&layout));struct tw_fix coordinates[4];memcpy(coordinates,&layout.frame,sizeof(coordinates));
    const unsigned expected[]={left,top,right,bottom};for(unsigned i=0;i<4;i++) {uint32_t raw=((uint32_t)(uint16_t)coordinates[i].whole<<16)|coordinates[i].fraction;assert((raw*UINT64_C(1000)+32768)/65536==expected[i]);}
}
static void ui_mouse(uint32_t message,uintptr_t buttons,int x,int y) {
    assert(f.pane_proc && f.settings_owned);intptr_t position=(intptr_t)((uint32_t)(uint16_t)x|((uint32_t)(uint16_t)y<<16));
    assert(!f.pane_proc(opaque(152),message,buttons,position,f.pane_id,f.pane_data));
}
static void ui_selection(const char *name) {
    if(strstr(name,"dimensions") || strstr(name,"invalid") || strstr(name,"truncated") || strstr(name,"stale") || strstr(name,"supersede")) {
        ui_text(0,"1.009");ui_text(1,"2.009");ui_text(2,"2.010");ui_text(3,"3.020");
        if(strstr(name,"invalid"))ui_text(2,"0.000");
        if(strstr(name,"truncated"))ui_text(2,"0000000000000000000000000000001.0");
        ui_button(1115);assert(f.ui_action==0x108e && f.ui_posts==1 && !f.worker_active && !f.starts);ui_button(1115);assert(f.ui_posts==1);
        if(strstr(name,"stale")) {ui_event(0x108e,f.ui_session+1,f.ui_generation);ui_event(0x108e,f.ui_session,f.ui_generation+1);ui_assert_roi(1000,2000,3000,5000);}
        if(strstr(name,"supersede")) {uintptr_t session=f.ui_session;intptr_t generation=f.ui_generation;ui_button(1018);assert(f.ui_action==0x108b && f.ui_posts==2);ui_event(0x108e,session,generation);ui_assert_roi(1000,2000,3000,5000);}
        ui_dispatch();
        if(strstr(name,"invalid") || strstr(name,"truncated")) {ui_assert_roi(1000,2000,3000,5000);ui_button(1003);ui_dispatch();assert(!f.worker_active && !f.opens && !f.starts);return;}
        ui_assert_roi(1009,2009,3019,5029);
        if(!strstr(name,"supersede")) {assert(!f.opens && !f.starts);return;}
        assert(f.worker_active);run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);ui_assert_roi(0,0,20,13);return;
    }
    ui_button(1018);ui_dispatch();assert(f.worker_active && !f.starts);run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);
    assert(!f.worker_active && f.starts==1 && !f.dsm_ready && f.live==2);ui_draw();assert(f.ui_focus_rect && f.ui_tracker.left==2 && f.ui_tracker.top==3 && f.ui_tracker.right==32 && f.ui_tracker.bottom==22);
    if(strstr(name,"remove-fail") || strstr(name,"child-ncdestroy-missing"))return;
    ui_mouse(0x200,0,31,21);assert(f.ui_cursor==32642);
    ui_mouse(0x201,1,31,21);
    if(strstr(name,"capture-fail")) {assert(!f.capture && f.capture_gets==1);ui_mouse(0x200,1,25,20);ui_assert_roi(0,0,20,13);assert(!f.ui_action);return;}
    assert(f.capture==opaque(152) && f.capture_gets==1);ui_mouse(0x200,1,25,20);assert(f.ui_action==0x108e);ui_dispatch();ui_assert_roi(0,0,16,12);
    if(strstr(name,"close-drag"))return;
    if(strstr(name,"escape") || strstr(name,"capture-lost") || strstr(name,"cancel-mode") || strstr(name,"focus-lost") || strstr(name,"resize-window") || strstr(name,"lost-button")) {
        if(strstr(name,"event-escape")) {
            struct tw_win32_message m={.window=opaque(152),.message=0x100,.w=0x1b};struct tw_event e={&m,99};assert(call(1,TWC_EVENT,TWC_PROCESSEVENT,&e)==TWC_DSEVENT && !e.message);
        } else if(strstr(name,"escape"))assert(!f.pane_proc(opaque(152),0x100,0x1b,0,f.pane_id,f.pane_data));
        else if(strstr(name,"capture-lost")) {f.capture=opaque(160);assert(!f.pane_proc(opaque(152),0x215,0,(intptr_t)opaque(160),f.pane_id,f.pane_data));}
        else if(strstr(name,"cancel-mode"))assert(!f.pane_proc(opaque(152),0x1f,0,0,f.pane_id,f.pane_data));
        else if(strstr(name,"focus-lost"))assert(!f.pane_proc(opaque(152),8,0,0,f.pane_id,f.pane_data));
        else if(strstr(name,"resize-window"))assert(!f.pane_proc(opaque(152),5,0,0,f.pane_id,f.pane_data));
        else ui_mouse(0x200,0,25,20);
        assert(f.ui_action==0x108e && f.capture!=opaque(152));ui_dispatch();ui_assert_roi(0,0,20,13);assert(!f.dsm_close && f.starts==1);
        assert(f.capture_releases==!strstr(name,"capture-lost"));return;
    }
    ui_mouse(0x202,0,25,20);assert(!f.capture && f.capture_releases==1);ui_dispatch();ui_assert_roi(0,0,16,12);
    if(strstr(name,"move")) {ui_mouse(0x201,1,16,11);assert(f.capture==opaque(152) && f.ui_cursor==32649);ui_mouse(0x200,1,19,12);ui_mouse(0x202,0,19,12);ui_dispatch();ui_assert_roi(2,1,18,13);return;}
    if(strstr(name,"reset")) {ui_mouse(0x201,1,-1,-1);assert(!f.capture && f.capture_gets==1);ui_dispatch();ui_assert_roi(0,0,20,13);ui_button(1114);ui_dispatch();ui_assert_roi(0,0,20,13);return;}
    if(strstr(name,"scan")) {
        f.selected_dpi=300;f.left=f.top=0;f.right=f.bottom=1;ui_button(1003);assert(f.ui_action==0x108c);ui_dispatch();assert(f.worker_active && !f.live);
        run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);assert(f.dsm_ready==1 && f.starts==2 && f.live==(f.streaming?1u:3u) && f.module_owned);
        struct tw_image_info info;assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info) && info.x_dpi.whole==300);unsigned char output[16384];struct tw_image_memory x={0};x.memory=(struct tw_memory){9,sizeof(output),output};assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&x)==TWC_XFERDONE);struct tw_pending p;assert(!call(1,TWC_PENDING,TWC_ENDXFER,&p) && !p.count && !f.live && !f.module_owned);return;
    }
    assert(strstr(name,"resize"));
}
static void ui_orientation_set(unsigned flag) {
    assert(flag<8);if(flag&4)ui_button(1122);for(unsigned i=0;i<(flag&3);i++)ui_button(1121);
}
static void ui_orientation_preview(void) {
    f.selected_dpi=150;f.top=f.left=0;f.bottom=1169;f.right=850;ui_button(1018);ui_dispatch();assert(f.worker_active);run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);assert(!f.worker_active && !f.module_owned && f.live==2);ui_draw();
}
static void ui_orientation_final(unsigned pixel,unsigned flag,struct tw_rect_mils roi) {
    ui_assert_roi(roi.left,roi.top,roi.right,roi.bottom);f.selected_dpi=300;f.left=roi.left/10;f.top=roi.top/10;f.right=roi.right/10;f.bottom=roi.bottom/10;
    ui_button(1003);ui_dispatch();assert(f.worker_active && !f.live);run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);assert(f.dsm_ready==1 && f.live==(f.streaming?1u:3u) && !f.worker_active);
    unsigned w=flag&1?2:3,h=flag&1?3:2;struct tw_image_info info;assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info) && info.width==(int32_t)w && info.height==(int32_t)h && info.pixel_type==(int16_t)pixel && info.x_dpi.whole==300);
    struct tw_palette8 palette;if(pixel==3)assert(!call(2,TWC_PALETTE8,TWC_GET,&palette));
    unsigned char out[16384];memset(out,0xa5,sizeof(out));struct tw_image_memory x={0};x.memory=(struct tw_memory){9,sizeof(out),out};assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&x)==6 && x.rows==h && x.columns==w);
    static const unsigned order[8][6]={{0,1,2,3,4,5},{3,0,4,1,5,2},{5,4,3,2,1,0},{2,5,1,4,0,3},{2,1,0,5,4,3},{5,2,4,1,3,0},{3,4,5,0,1,2},{0,3,1,4,2,5}};
    for(unsigned y=0;y<h;y++)for(unsigned j=0;j<w;j++) {
        unsigned i=order[flag][y*w+j];const unsigned char *row=out+y*x.bytes_per_row;
        if(pixel==0)assert(((row[j/8]>>(7-j%8))&1)==(i==1 || i==2 || i==4));
        else if(pixel==1)assert(row[j]=='a'+i);
        else for(unsigned c=0;c<3;c++) {unsigned actual=pixel==2?row[3*j+c]:c==0?palette.colors[row[j]].red:c==1?palette.colors[row[j]].green:palette.colors[row[j]].blue;assert(actual=='a'+3*i+c);}
    }
    struct tw_pending pending;assert(!call(1,TWC_PENDING,TWC_ENDXFER,&pending) && !pending.count && !f.live && !f.module_owned);
}
static void ui_orientation(const char *name,unsigned pixel) {
    const struct tw_rect_mils selected=strstr(name,"no-preview")?(struct tw_rect_mils){1000,2000,3000,5000}:(struct tw_rect_mils){0,0,20,13};unsigned flag;
    if(pixel==0)f.scenario=MEMORY_BW;
    if(strstr(name,"no-preview")) {ui_orientation_set(1);ui_dispatch();assert(!f.live && !f.starts && !f.opens);ui_orientation_final(pixel,1,selected);return;}
    ui_orientation_preview();
    if(sscanf(name,"ui-orientation-%u-",&flag)==1) {
        assert(flag<8);ui_orientation_set(flag);if(flag)ui_dispatch();assert(f.live==2 && f.starts==1 && !f.worker_active);ui_draw();assert(ui_le32(f.ui_dib+4)==(flag&1?21u:32u) && ui_le32(f.ui_dib+8)==(flag&1?32u:21u));ui_assert_roi(0,0,20,13);
        if(strstr(name,"final")) {ui_orientation_final(pixel,flag,selected);}
        return;
    }
    if(strstr(name,"thin")) {assert(ui_le32(f.ui_dib+4)==2 && ui_le32(f.ui_dib+8)==1 && !f.ui_focus_rect);ui_mouse(0x201,1,1,19);ui_mouse(0x200,1,3,18);ui_mouse(0x202,0,3,18);assert(!f.capture_gets && !f.ui_action);return;}
    if(strstr(name,"memory-fail") || strstr(name,"cleanup-fail") || strstr(name,"viewport-fail")) {
        unsigned drawn=f.ui_drawn,focus=f.ui_focus_rect;
        if(strstr(name,"memory-fail"))f.ui_rotation_alloc_fail=1;
        if(strstr(name,"cleanup-fail"))f.ui_free_fail=1;
        if(strstr(name,"viewport-fail"))f.ui_bad_viewport=1;
        ui_orientation_set(1);ui_dispatch();ui_draw();assert(f.ui_drawn==drawn && f.ui_focus_rect==focus && f.starts==1 && !f.worker_active);
        if(strstr(name,"cleanup-fail")) {assert(f.live==2 && twain_capture_set_orientation(0)==11);return;}
        /* A new original image owns empty edits even when job defaults keep
         * the previous rotation. Re-scanning restores an unedited preview. */
        assert(f.live==1);f.ui_bad_viewport=0;ui_orientation_preview();assert(f.live==2 && ui_le32(f.ui_dib+4)==32 && ui_le32(f.ui_dib+8)==21);return;
    }
    if(strstr(name,"sequence")) {
        unsigned char original[65536];unsigned bytes=f.ui_dib_bytes;memcpy(original,f.ui_dib,bytes);
        ui_button(1121);ui_dispatch();ui_draw();ui_button(1122);ui_dispatch();ui_draw();ui_button(1120);ui_dispatch();ui_draw();ui_button(1122);ui_dispatch();ui_draw();ui_button(1121);ui_button(1121);ui_dispatch();ui_draw();assert(f.ui_dib_bytes==bytes && !memcmp(original,f.ui_dib,bytes) && f.starts==1);ui_orientation_final(pixel,0,selected);return;
    }
    if(strstr(name,"ratio")) {
        ui_button(1123);assert(f.ui_keep_ratio);ui_mouse(0x201,1,31,21);ui_mouse(0x200,1,25,20);ui_mouse(0x202,0,25,20);ui_dispatch();ui_assert_roi(0,0,19,12);
        ui_button(1123);assert(!f.ui_keep_ratio);ui_mouse(0x201,1,29,19);ui_mouse(0x200,1,23,18);ui_mouse(0x202,0,23,18);ui_dispatch();ui_assert_roi(0,0,15,11);return;
    }
    if(strstr(name,"rotate-drag")) {
        ui_mouse(0x201,1,31,21);ui_mouse(0x200,1,25,20);assert(f.capture==opaque(152));ui_button(1121);assert(!f.capture && f.ui_action==0x108e);ui_dispatch();ui_assert_roi(0,0,16,12);ui_draw();assert(f.ui_tracker.left==11 && f.ui_tracker.top==2 && f.ui_tracker.right==24 && f.ui_tracker.bottom==19);ui_orientation_final(pixel,1,(struct tw_rect_mils){0,0,16,12});return;
    }
    if(strstr(name,"pending-block")) {
        ui_button(1121);ui_mouse(0x201,1,31,21);assert(!f.capture_gets && f.ui_action==0x108e);ui_dispatch();ui_draw();assert(ui_le32(f.ui_dib+4)==21);return;
    }
    if(strstr(name,"preview-again")) {
        ui_button(1121);assert(f.ui_action==0x108e);ui_orientation_preview();assert(f.starts==2 && ui_le32(f.ui_dib+4)==32 && ui_le32(f.ui_dib+8)==21);ui_orientation_final(pixel,1,selected);return;
    }
    assert(!"unhandled orientation UI scenario");
}
static void ui_live_change(int32_t brightness,int32_t contrast) {
    f.ui_brightness=brightness;f.ui_contrast=contrast;
    assert(f.settings_dialog(opaque(151),0x111,1025u|0x300u<<16,(intptr_t)opaque(159))==1);
    assert(f.settings_dialog(opaque(151),0x111,1026u|0x300u<<16,(intptr_t)opaque(159))==1);
}
static void ui_live(const char *name,unsigned pixel) {
    unsigned flag,level;const int32_t b[]={37,-37,1000,0},c[]={683,-683,0,0};
    if(pixel==0)f.scenario=MEMORY_BW;
    if(strstr(name,"no-preview")) {ui_live_change(37,-683);ui_dispatch();assert(!f.starts && !f.opens && !f.live && !f.worker_active);return;}
    if(strstr(name,"initial")) {f.ui_brightness=1000;f.ui_contrast=683;}
    ui_orientation_preview();unsigned bytes=f.ui_dib_bytes;unsigned char baseline[65536];memcpy(baseline,f.ui_dib,bytes);
    if(sscanf(name,"ui-live-%u-%u-",&flag,&level)==2) {
        assert(flag<8 && level<4);ui_orientation_set(flag);ui_live_change(b[level],c[level]);assert(f.ui_action==0x108f);ui_dispatch();ui_draw();assert(f.starts==1 && !f.worker_active && f.live==2);return;
    }
    if(strstr(name,"initial")) {
        ui_live_change(0,0);ui_dispatch();ui_draw();unsigned header=40+4*ui_le32(f.ui_dib+32),stride=((32*f.ui_dib[14]+31)/32)*4;const unsigned char *first=f.ui_dib+header+20*stride;
        if(pixel==0)assert(f.ui_dib[40+4*first[0]]==0);
        else assert(first[0]==(pixel==1?'a':'c'));
        assert(f.starts==1 && f.live==2);return;
    }
    if(strstr(name,"type")) {
        ui_button(1102);ui_dispatch();ui_draw();assert(f.ui_dib[14]==8);ui_button(1103);ui_dispatch();ui_draw();assert(f.ui_dib[14]==8);ui_button(1104);ui_dispatch();ui_draw();assert(f.ui_dib[14]==24);ui_button(1101);ui_dispatch();ui_draw();assert(f.ui_dib_bytes==bytes && !memcmp(baseline,f.ui_dib,bytes) && f.starts==1);return;
    }
    if(strstr(name,"memory-fail") || strstr(name,"cleanup-fail")) {
        unsigned drawn=f.ui_drawn;
        if(strstr(name,"cleanup-fail"))f.ui_free_fail=1;else f.ui_rotation_alloc_fail=1;
        ui_live_change(1000,-683);ui_dispatch();ui_draw();assert(f.ui_drawn==drawn && f.starts==1 && !f.worker_active);
        if(f.ui_free_fail) {assert(f.live==2 && twain_capture_set_contrast(0)==11);return;}
        assert(f.live==1);ui_live_change(0,0);ui_dispatch();ui_draw();assert(f.live==2 && f.ui_dib_bytes==bytes && !memcmp(baseline,f.ui_dib,bytes) && f.starts==1);return;
    }
    unsigned posts=f.ui_posts;ui_live_change(1000,-683);assert(f.ui_action==0x108f && f.ui_posts==posts+1 && !f.worker_active);
    if(strstr(name,"cancel-queued")) {uintptr_t session=f.ui_session;intptr_t generation=f.ui_generation;ui_button(2);ui_event(0x108f,session,generation);ui_dispatch();assert(!f.settings_show && f.dsm_close==1 && f.starts==1);return;}
    if(strstr(name,"stale")) {ui_event(0x108f,f.ui_session+1,f.ui_generation);ui_event(0x108f,f.ui_session,f.ui_generation+1);ui_draw();assert(f.ui_dib_bytes==bytes && !memcmp(f.ui_dib,baseline,bytes));}
    if(strstr(name,"invalid")) {ui_live_change(1001,-683);ui_dispatch();ui_draw();assert(current(0x1101)==0 && f.ui_dib_bytes==bytes && !memcmp(f.ui_dib,baseline,bytes));ui_live_change(0,0);ui_dispatch();return;}
    if(strstr(name,"coalesced")) {ui_live_change(-37,683);ui_button(1121);ui_live_change(0,0);assert(f.ui_action==0x108f && f.ui_posts==posts+1);ui_dispatch();ui_draw();assert(ui_le32(f.ui_dib+4)==21 && ui_le32(f.ui_dib+8)==32 && f.starts==1);return;}
    if(strstr(name,"final")) {
        f.selected_dpi=300;f.top=0;f.left=0;f.bottom=1;f.right=2;ui_button(1003);assert(f.ui_action==0x108c);ui_dispatch();assert(f.worker_active && !f.live);run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);assert(f.starts==2 && f.dsm_ready==1 && f.live==(f.streaming?1u:3u));
        struct tw_image_info info;assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info) && info.pixel_type==(int16_t)pixel && info.width==3 && info.height==2 && info.x_dpi.whole==300);
        unsigned char out[16384];struct tw_image_memory x={0};x.memory=(struct tw_memory){9,sizeof(out),out};assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&x)==6 && x.rows==2);
        for(unsigned y=0;y<2;y++)for(unsigned j=0;j<3;j++) {
            const unsigned char *row=out+y*x.bytes_per_row;
            if(pixel==0)assert(row[0]==0xe0);
            else if(pixel==1)assert(row[j]==225+3*y+j);
            else if(pixel==2)for(unsigned channel=0;channel<3;channel++)assert(row[3*j+channel]==contrast_levels[1][255]);
            else assert(row[j]==3*y+j);
        }
        struct tw_pending pending;assert(!call(1,TWC_PENDING,TWC_ENDXFER,&pending) && !pending.count && !f.live);return;
    }
    ui_dispatch();ui_draw();assert(f.ui_dib_bytes!=bytes || memcmp(baseline,f.ui_dib,bytes));ui_live_change(0,0);ui_dispatch();ui_draw();assert(f.ui_dib_bytes==bytes && !memcmp(baseline,f.ui_dib,bytes) && f.starts==1 && f.live==2);
}
static void ui_colors(const char *name,unsigned pixel) {
    unsigned flag=0,variant=0;int reset=strstr(name,"reset")!=NULL,type=strstr(name,"type")!=NULL;
    if(!reset && !type)assert(sscanf(name,"ui-color-%u-%u-",&flag,&variant)==2 && flag<8 && variant<3);
    if(pixel==0)f.scenario=MEMORY_BW;
    ui_orientation_preview();unsigned bytes=f.ui_dib_bytes;unsigned char baseline[65536];memcpy(baseline,f.ui_dib,bytes);
    for(unsigned i=0;i<3;i++) {
        assert(f.ui_channels_enabled[i]==(pixel>=2));f.ui_rgb[i]=variant==0?0:i==0?683:i==1?-37:-500;
        if(pixel>=2)assert(f.settings_dialog(opaque(151),0x111,(1140u+i)|0x300u<<16,(intptr_t)opaque(159))==1);
    }
    f.ui_invert=variant!=1;ui_button(1130);if(variant==2)ui_live_change(-37,683);ui_orientation_set(flag);ui_dispatch();ui_draw();assert(f.starts==1 && !f.worker_active && f.live==2);
    if(type) {
        ui_button(1102);ui_dispatch();for(unsigned i=0;i<3;i++)assert(!f.ui_channels_enabled[i] && !f.ui_rgb[i]);
        ui_button(1101);ui_dispatch();for(unsigned i=0;i<3;i++)assert(f.ui_channels_enabled[i] && !f.ui_rgb[i]);return;
    }
    if(reset) {
        f.ui_invert=0;ui_button(1130);for(unsigned i=0;i<3;i++) {f.ui_rgb[i]=0;assert(f.settings_dialog(opaque(151),0x111,(1140u+i)|0x300u<<16,(intptr_t)opaque(159))==1);}
        ui_live_change(0,0);ui_dispatch();ui_draw();assert(f.ui_dib_bytes==bytes && !memcmp(baseline,f.ui_dib,bytes) && f.starts==1);
    }
}
static void ui_sat_change(int32_t value) {f.ui_rgb[3]=value;assert(f.settings_dialog(opaque(151),0x111,1143u|0x300u<<16,(intptr_t)opaque(159))==1);}
static void ui_saturation(const char *name,unsigned pixel) {
    unsigned order=0;int reset=strstr(name,"reset")!=NULL,type=strstr(name,"type")!=NULL,invalid=strstr(name,"invalid")!=NULL;
    if(!reset && !type && !invalid)assert(sscanf(name,"ui-sat-%u-",&order)==1 && order<4);
    f.saturation_active=1;ui_orientation_preview();unsigned bytes=f.ui_dib_bytes;unsigned char baseline[65536];memcpy(baseline,f.ui_dib,bytes);assert(f.ui_channels_enabled[3]==(pixel>=2));
    int32_t sat=order<2?683:-1000,c=order==3?1000:-683;
    if(order&1) {ui_sat_change(sat);ui_live_change(0,c);}else {ui_live_change(0,c);ui_sat_change(sat);}
    ui_orientation_set((unsigned[]){0,1,5,0}[order]);ui_dispatch();ui_draw();assert(f.starts==1 && !f.worker_active && f.live==2);
    if(type) {ui_button(1102);ui_dispatch();assert(!f.ui_rgb[3] && !f.ui_channels_enabled[3]);ui_button(1101);ui_dispatch();assert(!f.ui_rgb[3] && f.ui_channels_enabled[3]);return;}
    if(invalid) {unsigned n=f.ui_dib_bytes;unsigned char prior[65536];memcpy(prior,f.ui_dib,n);ui_sat_change(1001);ui_dispatch();ui_draw();assert(f.ui_dib_bytes==n && !memcmp(prior,f.ui_dib,n));ui_sat_change(sat);ui_dispatch();return;}
    if(reset) {ui_sat_change(0);ui_live_change(0,0);ui_dispatch();ui_draw();assert(f.ui_dib_bytes==bytes && !memcmp(baseline,f.ui_dib,bytes) && f.starts==1);}
}
static void ui_sharp_change(int32_t value) {f.ui_sharpen=value;assert(f.settings_dialog(opaque(151),0x111,1144u|0x300u<<16,(intptr_t)opaque(159))==1);}
static void ui_pipeline(const char *name,unsigned pixel) {
    unsigned order=0;int reset=strstr(name,"reset")!=NULL,invalid=strstr(name,"invalid")!=NULL,type=strstr(name,"type")!=NULL;
    if(!reset && !invalid && !type)assert(sscanf(name,"ui-pipe-%u-",&order)==1 && order<4);
    f.saturation_active=1;if(pixel==0)f.scenario=MEMORY_BW;ui_orientation_preview();unsigned n=f.ui_dib_bytes;unsigned char original[65536];memcpy(original,f.ui_dib,n);
    if(reset || invalid || type) {
        ui_sharp_change(683);ui_dispatch();ui_draw();assert(f.ui_sharpen==683 && f.starts==1 && f.live==2);
        if(reset) {ui_sharp_change(0);ui_dispatch();ui_draw();assert(f.ui_dib_bytes==n && !memcmp(f.ui_dib,original,n));return;}
        if(invalid) {n=f.ui_dib_bytes;memcpy(original,f.ui_dib,n);ui_sharp_change(1001);ui_dispatch();ui_draw();assert(f.ui_dib_bytes==n && !memcmp(f.ui_dib,original,n));ui_sharp_change(683);ui_dispatch();return;}
        ui_button(1102);ui_dispatch();assert(f.ui_sharpen==683);ui_button(1103);ui_dispatch();assert(!f.ui_sharpen && !f.ui_sharpen_enabled);ui_button(1101);ui_dispatch();assert(!f.ui_sharpen && f.ui_sharpen_enabled);return;
    }
    if(order==0 || order==3)ui_sharp_change(order==0?683:1000);
    if(order==1) {ui_live_change(0,-683);if(pixel>=2)ui_sat_change(683);}
    if(order==3)ui_live_change(0,-683);
    ui_orientation_set((unsigned[]){5,5,1,3}[order]);
    if(order==1)ui_sharp_change(683);
    if(order==2) {ui_sharp_change(-1000);ui_live_change(0,1000);}
    if(order==0)ui_live_change(0,-683);
    if(order!=1 && pixel>=2)ui_sat_change(order==2?-1000:683);
    ui_dispatch();ui_draw();assert(f.starts==1 && !f.worker_active && f.live==2);
}
static void ui_dimensions(const char *name,unsigned pixel) {
    unsigned edge=strstr(name,"edge")!=NULL,width=edge?8470:2000,height=edge?11660:3000;
    if(edge) {ui_text(0,"0.000");ui_text(1,"0.000");ui_text(2,"8.470");ui_text(3,"11.660");ui_button(1115);ui_dispatch();}
    static const unsigned dpi[]={75,100,150,200,300,600,1200,2400,4800,9600,19200},percent[]={50,100,150,200,300,400,600};
    for(unsigned flag=0;flag<8;flag++) {
        ui_orientation_set(flag);if(f.ui_action)ui_dispatch();
        for(unsigned d=0;d<11;d++)for(unsigned p=0;p<7;p++) {
            f.ui_dpi=d;f.ui_scale=p;
            assert(f.settings_dialog(opaque(151),0x111,1016u|1u<<16,0)==1 && f.settings_dialog(opaque(151),0x111,1020u|1u<<16,0)==1);ui_dispatch();
            for(unsigned unit=0;unit<4;unit++) {
                f.ui_dimension_unit=unit;assert(f.settings_dialog(opaque(151),0x111,1150u|1u<<16,0)==1);
                assert(!f.ui_action && !f.starts && !f.opens && !f.live && !f.worker_active && f.ui_size_text[0][0] && f.ui_size_text[1][0]);
                if(f.ui_dimension_dump) {uint32_t fields[7]={width,height,dpi[d],percent[p],unit,flag,pixel};assert(fwrite(fields,4,7,stdout)==7 && fwrite(f.ui_size_text,128,2,stdout)==2);}
            }
        }
        for(unsigned i=0;i<(flag&3);i++)ui_button(1120);
        if(flag&4)ui_button(1122);
        if(f.ui_action)ui_dispatch();
    }
    uint16_t before[2][64];memcpy(before,f.ui_size_text,sizeof(before));f.ui_dimension_unit=4;
    assert(f.settings_dialog(opaque(151),0x111,1150u|1u<<16,0)==1 && !f.ui_action && !memcmp(before,f.ui_size_text,sizeof(before)));f.ui_dimension_unit=3;
    f.ui_dpi=11;assert(f.settings_dialog(opaque(151),0x111,1016u|1u<<16,0)==1);if(f.ui_action)ui_dispatch();assert(!memcmp(before,f.ui_size_text,sizeof(before)));f.ui_dpi=10;
    f.ui_scale=7;assert(f.settings_dialog(opaque(151),0x111,1020u|1u<<16,0)==1);ui_dispatch();assert(!memcmp(before,f.ui_size_text,sizeof(before)));
    ui_assert_roi(edge?0:1000,edge?0:2000,edge?8470:3000,edge?11660:5000);
    f.ui_dpi=2;f.ui_scale=1;assert(f.settings_dialog(opaque(151),0x111,1016u|1u<<16,0)==1);ui_dispatch();
    ui_orientation_preview();unsigned bytes=f.ui_dib_bytes;unsigned char image[65536];memcpy(image,f.ui_dib,bytes);
    for(unsigned unit=0;unit<4;unit++) {f.ui_dimension_unit=unit;assert(f.settings_dialog(opaque(151),0x111,1150u|1u<<16,0)==1 && !f.ui_action && f.starts==1 && !f.worker_active && f.ui_dib_bytes==bytes && !memcmp(image,f.ui_dib,bytes));}
}
static void ui_size_input(unsigned axis,const char *text) {
    unsigned n=0;assert(axis<2);memset(f.ui_size_fields[axis],0,sizeof(f.ui_size_fields[axis]));
    do {assert(n<511);f.ui_size_fields[axis][n]=(unsigned char)text[n];}while(text[n++]);
}
static void ui_size_focus(unsigned axis) {assert(f.settings_dialog(opaque(151),0x111,(1007u+axis)|0x200u<<16,0)==1);}
static void ui_size_check(void) {
    assert(!f.starts && !f.opens && !f.worker_active && !f.ui_action);
}
static void ui_size_special(const char *name) {
    if(strstr(name,"numeric-frame")) {
        f.ui_large_image=1;ui_text(0,"0");ui_text(1,"0");ui_text(2,"1");ui_text(3,"1");ui_button(1115);ui_dispatch();ui_assert_roi(0,0,1000,1000);ui_orientation_preview();
        struct ts_rect before=f.ui_tracker;unsigned n=f.ui_dib_bytes;unsigned char image[65536];assert(n<sizeof(image));memcpy(image,f.ui_dib,n);
        ui_size_input(0,"1");ui_size_input(1,"1");ui_size_focus(0);ui_draw();struct ts_rect resized=f.ui_tracker;
        assert(resized.left==before.left && resized.top==before.top && resized.right==before.right+1 && resized.bottom==before.bottom+1);
        ui_size_focus(0);ui_draw();assert(!memcmp(&resized,&f.ui_tracker,16));
        ui_size_input(0,"0.99");ui_size_focus(0);ui_draw();ui_assert_roi(0,0,990,990);assert(!memcmp(&resized,&f.ui_tracker,16));
        assert(f.starts==1 && !f.worker_active && !f.ui_action && f.ui_dib_bytes==n && !memcmp(image,f.ui_dib,n));
        f.ui_dimension_unit=1;assert(f.settings_dialog(opaque(151),0x111,1150u|1u<<16,0)==1);ui_draw();assert(!memcmp(&resized,&f.ui_tracker,16) && f.starts==1);
        return;
    }
    if(strstr(name,"tolerance") || strstr(name,"negative") || strstr(name,"reset")) {
        ui_button(1114);ui_dispatch();if(f.ui_keep_ratio)ui_button(1123);
        if(strstr(name,"negative")) {ui_orientation_set(2);ui_dispatch();ui_size_input(0,"2");ui_size_input(1,strstr(name,"tiny")?"11.699":"11.70");ui_size_focus(1);}
        else {ui_size_input(0,"8.51");ui_size_input(1,"11.69");ui_size_focus(0);}
        const uint32_t *expected=strstr(name,"negative")?(strstr(name,"tiny")?roi_tiny_negative_layout:roi_negative_layout):roi_tolerance_layout;
        struct tw_image_layout layout;assert(!call(2,TWC_IMAGE_LAYOUT,TWC_GET,&layout) && !memcmp(&layout,expected,28));ui_size_check();
        if(strstr(name,"reopen")) {
            struct tw_ui ui={1,1,opaque(50)};assert(!call(1,TWC_UI,TWC_DISABLEDS,&ui));
            assert(!f.settings_owned && !f.window_owned && !f.starts);
            assert(!call(1,TWC_UI,TWC_ENABLEDS,&ui) && f.settings_alive && f.ui_size_limits==4);
            assert(!call(2,TWC_IMAGE_LAYOUT,TWC_GET,&layout) && !memcmp(&layout,expected,28));ui_size_check();
        }
        /* A queued settings edit must retain the published raw coordinates. */
        for(unsigned i=0;i<2;i++) {f.ui_scale=i;assert(f.settings_dialog(opaque(151),0x111,1020u|1u<<16,0)==1);ui_dispatch();assert(!call(2,TWC_IMAGE_LAYOUT,TWC_GET,&layout) && !memcmp(&layout,expected,28));ui_size_check();}
        if(strstr(name,"reset")) {
            ui_button(1114);ui_dispatch();ui_assert_roi(0,0,8500,11690);
        }
        ui_button(1003);ui_dispatch();
        if(strstr(name,"negative") && !strstr(name,"tiny")) {ui_size_check();ui_button(1018);ui_dispatch();}
        assert(f.worker_active && !f.starts && !f.opens);
        if(strstr(name,"-final-")) {
            f.selected_dpi=300;f.top=0;f.left=strstr(name,"negative")?650:0;f.bottom=1169;f.right=850;
            run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);
            assert(f.starts==1 && f.dsm_ready==1 && !f.worker_active);
            struct tw_image_info info;assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info) && info.width==3 && info.height==2);
            unsigned char pixels[16384];struct tw_image_memory transfer={0};transfer.memory=(struct tw_memory){9,sizeof(pixels),pixels};assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&transfer)==TWC_XFERDONE);
            struct tw_pending pending;assert(!call(1,TWC_PENDING,TWC_ENDXFER,&pending) && !pending.count && !f.live && !f.module_owned);
            return;
        }
        ui_button(2);ui_dispatch();assert(!f.worker_active && !f.starts && !f.opens);
        return;
    }
    if(strstr(name,"preview-reject")) {
        ui_orientation_preview();unsigned n=f.ui_dib_bytes;unsigned char before[65536];assert(n<sizeof(before));memcpy(before,f.ui_dib,n);ui_size_input(0,"2.5");ui_size_input(1,"3");ui_size_focus(0);
        assert(f.ui_size_focus==1007 && f.ui_size_select==1007 && f.starts==1 && !f.worker_active && f.ui_dib_bytes==n && !memcmp(before,f.ui_dib,n));ui_assert_roi(0,0,20,13);return;
    }
    if(strstr(name,"deferred-rotate")) {
        ui_button(1121);ui_size_input(0,"4");ui_size_input(1,"2");ui_size_focus(0);ui_assert_roi(1000,2000,3000,5000);ui_dispatch();ui_assert_roi(1000,1000,3667,5000);ui_size_check();return;
    }
    if(strstr(name,"coalesced")) {
        ui_text(2,"2.100");ui_button(1115);ui_size_input(0,"2.5");ui_size_input(1,"3");ui_size_focus(0);ui_assert_roi(1000,2000,3000,5000);ui_dispatch();ui_assert_roi(1000,2000,3500,5571);ui_size_check();return;
    }
    if(strstr(name,"deferred")) {
        f.ui_scale=0;assert(f.settings_dialog(opaque(151),0x111,1020u|1u<<16,0)==1);unsigned posts=f.ui_posts;ui_size_input(0,"2.5");ui_size_input(1,"3");ui_size_focus(0);assert(f.ui_posts==posts);ui_assert_roi(1000,2000,3000,5000);ui_dispatch();ui_assert_roi(1000,2000,3500,5750);ui_size_check();return;
    }
    if(strstr(name,"before-rotate")) {
        ui_size_input(0,"2.5");ui_size_input(1,"3");ui_size_focus(0);ui_assert_roi(1000,2000,3500,5750);ui_button(1121);ui_dispatch();ui_size_input(0,"4");ui_size_input(1,"2.5");ui_size_focus(0);ui_assert_roi(1000,1750,3667,5750);ui_size_check();return;
    }
    ui_size_input(0,strstr(name,"primary")?"0.5":strstr(name,"aspect")?"7":"2.5");ui_size_input(1,strstr(name,"secondary")?"0.5":"3");
    if(strstr(name,"secondary")) {ui_button(1123);ui_size_input(0,"2");}
    if(strstr(name,"long"))f.ui_size_long=1;
    if(strstr(name,"unicode")) {memmove(f.ui_size_fields[0]+1,f.ui_size_fields[0],8);f.ui_size_fields[0][0]=0x3000;}
    ui_size_focus(0);f.ui_size_long=0;ui_size_check();
    if(strstr(name,"unicode")) {assert(f.ui_size_unicode==1);ui_assert_roi(1000,2000,3500,5750);return;}
    ui_assert_roi(1000,2000,3000,5000);
    if(strstr(name,"secondary"))assert(!f.ui_size_focus && !f.ui_size_select);else assert(f.ui_size_focus==1007 && f.ui_size_select==1007);
    ui_button(1018);ui_dispatch();ui_size_check();
}
static void ui_size(const char *name) {
    assert(f.ui_dpi==4); /* The application fixture configured300dpi before ShowUI. */
    if(strstr(name,"ui-size-special-")) {ui_size_special(name);return;}
    const struct capture_size_vector *v=NULL;
    for(unsigned i=0;i<sizeof(capture_size_vectors)/sizeof(capture_size_vectors[0]);i++)if(!strcmp(name,capture_size_vectors[i].name))v=capture_size_vectors+i;
    assert(v);ui_orientation_set(v->orientation);if(f.ui_action)ui_dispatch();
    f.ui_dimension_unit=v->unit;assert(f.settings_dialog(opaque(151),0x111,1150u|1u<<16,0)==1);
    if(f.ui_keep_ratio!=v->constrain)ui_button(1123);
    memset(f.ui_size_fields,0,sizeof(f.ui_size_fields));for(unsigned i=0;i<2;i++)memcpy(f.ui_size_fields[i],v->input[i],sizeof(v->input[0]));
    unsigned posts=f.ui_posts;assert(!f.settings_dialog(opaque(151),0x111,(1007u+v->axis)|0x300u<<16,0) && f.ui_posts==posts);ui_size_focus(v->axis);
    ui_size_check();assert(f.ui_posts==posts && !f.ui_size_focus && !f.ui_size_select);ui_assert_roi(v->region[0],v->region[1],v->region[2],v->region[3]);
    for(unsigned i=0;i<2;i++)assert(!memcmp(f.ui_size_fields[i],v->field[i],sizeof(v->field[0])));
    assert(!memcmp(f.ui_size_text[1],v->output,sizeof(v->output)));
    if(f.ui_size_dump) {struct tw_image_layout actual;uint32_t region[4];assert(!call(2,TWC_IMAGE_LAYOUT,TWC_GET,&actual));const struct tw_fix *field=&actual.frame.left;for(unsigned i=0;i<4;i++) {uint32_t raw=((uint32_t)(uint16_t)field[i].whole<<16)|field[i].fraction;region[i]=(uint32_t)((raw*UINT64_C(1000)+32768)/65536);}assert(fwrite(region,4,4,stdout)==4);for(unsigned i=0;i<2;i++)assert(fwrite(f.ui_size_fields[i],2,24,stdout)==24);assert(fwrite(f.ui_size_text[1],2,64,stdout)==64);}
}
static void run_ui(const char *name) {
    f.ui_mode=name;f.scenario=NORMAL;f.selected_dpi=150;f.selected_pixel=2;f.bottom=1169;f.right=850;
    f.ui_thin=strstr(name,"ui-orientation-thin")!=NULL;
    f.ui_portrait=strstr(name,"portrait")!=NULL;
    unsigned pixel=strstr(name,"gray")?1u:strstr(name,"-bw")?0u:strstr(name,"indexed")?3u:2u;
    f.selected_pixel=pixel<=1?1:2;f.scenario=f.selected_pixel==2?DEFAULT_RGB:NORMAL;
    assert(!call(1,TWC_IDENTITY,TWC_OPENDS,&identity));set(0x101,4,pixel);set(0x103,4,2);set(0x1118,7,300);region(1000,2000,3000,5000);
    struct tw_ui ui={1,1,opaque(50)};uint16_t rc=call(1,TWC_UI,TWC_ENABLEDS,&ui);
    if(strstr(name,"module-") || strstr(name,"create-") || strstr(name,"subclass-fail")) {
        assert(rc==TWC_FAILURE && !f.starts && !f.worker_active);
        if(strstr(name,"dirty")) {assert(f.settings_owned && call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==TWC_FAILURE && !f.settings_destroys);}
        else {assert(!f.settings_owned && !call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL));}
        return;
    }
    assert(!rc && !ui.modal_ui && f.settings_owned && f.settings_alive && f.settings_show==1 && f.window_owned && !f.window_show && !f.worker_active && !f.starts);
    assert(f.ui_timer==!strstr(name,"ctrl"));
    assert(f.ui_keep_ratio && f.ui_size_limits==2);
    if(!strstr(name,"ui-size-"))ui_button(1123); /* Existing gesture scenarios explicitly exercise unconstrained mode. */
    if(strstr(name,"ui-crop-")) {
        unsigned flag=0;char shape[12],format[12];int end=0;
        assert(sscanf(name,"ui-crop-%11[^-]-%u-%11s%n",shape,&flag,format,&end)==3 && !name[end] && flag<8);
        f.ui_large_image=!strcmp(shape,"wide")?2:3;assert(!strcmp(shape,"wide") || !strcmp(shape,"tall"));f.ui_crop_pane=1;
        /* Pixel references describe edits to the newly selected cropped
         * master. Its original constructor resets edits on each New Scan. */
        ui_orientation_preview();ui_orientation_set(flag);if(f.ui_action)ui_dispatch();ui_draw();
        unsigned physical_w=f.ui_large_image==2?8500u:33u,physical_h=f.ui_large_image==2?60u:11691u;
        ui_assert_roi(0,0,physical_w,physical_h);
        /* Full image must retain EndPage mils, not recompute the pixel/DPI
         * extent (the tall case differs at its physical bottom edge). */
        ui_text(0,"0");ui_text(1,"0");ui_text(2,"0.010");ui_text(3,"0.020");ui_button(1115);ui_dispatch();ui_assert_roi(0,0,10,20);
        ui_button(1114);ui_dispatch();ui_assert_roi(0,0,physical_w,physical_h);
        unsigned count=f.ui_dib_bytes;unsigned char first[65536];memcpy(first,f.ui_dib,count);ui_draw();assert(f.ui_dib_bytes==count && !memcmp(first,f.ui_dib,count) && f.starts==1);
        /* Regenerate from the same retained cropped master. */
        ui_button(1121);ui_dispatch();ui_draw();ui_button(1121);ui_button(1121);ui_button(1121);ui_dispatch();ui_draw();
        assert(f.ui_dib_bytes==count && !memcmp(first,f.ui_dib,count) && f.starts==1 && !f.worker_active);goto close_ui;
    }
    if(strstr(name,"ui-list-")) {
        ui_orientation_preview();assert(f.ui_master && !f.ui_master_releases && !f.ui_master_attempts && f.live==2);
        if(strstr(name,"master-fail"))f.ui_master_fail=1;
        ui_button(1018);ui_dispatch();
        if(f.ui_master_fail) {
            assert(f.ui_master_attempts==1 && !f.ui_master_releases && f.live==1 && f.starts==1 && !f.worker_active && f.settings_owned);
            f.ui_master_fail=0;assert(call(1,TWC_UI,TWC_DISABLEDS,&ui)==1 && call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==1 && f.ui_master_attempts==1 && !f.ui_master_releases);return;
        }
        assert(f.worker_active && !f.live && f.ui_master_releases==1);run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);ui_draw();
        assert(f.starts==2 && !f.worker_active && f.live==2 && f.ui_master && f.ui_master_releases==1);ui_assert_roi(0,0,20,13);goto close_ui;
    }
    if(strstr(name,"selection-")) {ui_selection(name);goto close_ui;}
    if(strstr(name,"ui-size-")) {ui_size(name);goto close_ui;}
    if(pixel==3)f.ui_palette=1; /* exact short identity palette, independently retained */
    if(strstr(name,"ui-dimensions-")) {ui_dimensions(name,pixel);goto close_ui;}
    if(strstr(name,"ui-pipe-")) {ui_pipeline(name,pixel);goto close_ui;}
    if(strstr(name,"ui-sat-")) {ui_saturation(name,pixel);goto close_ui;}
    if(strstr(name,"ui-color-")) {ui_colors(name,pixel);goto close_ui;}
    if(strstr(name,"ui-live-")) {ui_live(name,pixel);goto close_ui;}
    if(strstr(name,"ui-orientation-")) {ui_orientation(name,pixel);goto close_ui;}
    if(strstr(name,"idle-cancel")) {ui_button(2);ui_dispatch();assert(f.dsm_close==1 && !f.starts && !f.settings_show);goto close_ui;}
    if(strstr(name,"auto")) {assert(f.settings_dialog(opaque(151),0x113,0x72be,0)==1 && !f.ui_timer);assert(f.settings_dialog(opaque(151),0x113,0x72be,0)==0);}
    else ui_button(1018);
    if(strstr(name,"post-fail")) {assert(!f.ui_action && !f.starts && !f.worker_active);goto close_ui;}
    assert(f.ui_posts==1 && f.ui_action==0x108b && !f.starts && !f.worker_active);
    if(strstr(name,"cancel-queued")) {uintptr_t session=f.ui_session;intptr_t generation=f.ui_generation;ui_button(2);assert(f.ui_action==0x108d);ui_event(0x108b,session,generation);assert(!f.starts && !f.worker_active);ui_dispatch();assert(f.dsm_close==1 && !f.starts);goto close_ui;}
    ui_button(1018);assert(f.ui_posts==1); /* no duplicate physical job from queued double-click */
    if(strstr(name,"stale")) {ui_event(f.ui_action,f.ui_session+1,f.ui_generation);ui_event(f.ui_action,f.ui_session,f.ui_generation+1);assert(!f.worker_active && !f.starts);}
    ui_dispatch();
    if(strstr(name,"invalid-settings")) {assert(!f.starts && !f.worker_active);goto close_ui;}
    assert(f.worker_active && !f.settings_enabled && f.window_show && !f.starts);
    if(strstr(name,"cancel-acquiring")) {ui_button(2);ui_dispatch();assert(!f.worker_active && !f.module_owned && !f.starts && !f.opens && !f.live && f.dsm_close==1);goto close_ui;}
    ui_button(1018);assert(!f.ui_action && f.ui_posts==1);
    run_worker();assert(f.posts==1 && f.starts==1 && f.module_owned && f.live==(f.streaming?1u:3u));ui_event(0x108a,f.ready_session,f.ready_generation);
    assert(!f.worker_active && !f.module_owned && !f.dsm_ready && f.settings_enabled && !f.window_show);
    if(strstr(name,"view-alloc")) {assert(!f.live);ui_draw();assert(!f.ui_drawn);goto close_ui;}
    assert(f.live==2);unsigned prior_draws=f.ui_drawn;ui_draw();ui_draw();assert(f.ui_drawn==prior_draws+2 && f.ui_dib_bytes && f.settings_owned);
    if(strstr(name,"free-paint"))assert(f.ui_paint_frees>=2);
    struct tw_image_info blocked;assert(call(2,TWC_IMAGE_INFO,TWC_GET,&blocked)==TWC_FAILURE);
    struct tw_palette8 palette;assert(!call(2,TWC_PALETTE8,TWC_GET,&palette) && palette.count==256);
    if(pixel==1)for(unsigned i=0;i<256;i++)assert(palette.colors[i].red==i && palette.colors[i].green==i && palette.colors[i].blue==i);
    if(strstr(name,"ui-scale-")) {
        unsigned n=f.ui_dib_bytes;unsigned char before[65536];memcpy(before,f.ui_dib,n);
        for(unsigned index=0;index<7;index++) {
            f.ui_scale=index;assert(f.settings_dialog(opaque(151),0x111,1020u|1u<<16,0)==1);ui_dispatch();ui_draw();
            assert(f.ui_dib_bytes==n && !memcmp(before,f.ui_dib,n) && f.starts==1 && f.live==2 && !f.worker_active);
        }
        f.ui_scale=7;assert(f.settings_dialog(opaque(151),0x111,1020u|1u<<16,0)==1);ui_dispatch();ui_draw();
        assert(f.ui_dib_bytes==n && !memcmp(before,f.ui_dib,n) && f.starts==1);f.ui_scale=6;
        if(!strstr(name,"final")) {
            ui_button(1018);ui_dispatch();assert(f.worker_active && !f.live);run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);ui_draw();
            assert(f.starts==2 && !f.worker_active && f.live==2 && f.ui_dib_bytes==n && !memcmp(before,f.ui_dib,n));
        }
    }
    if(strstr(name,"final")) {
        f.selected_dpi=300;f.top=0;f.left=0;f.bottom=1;f.right=2;ui_button(1003);assert(f.ui_action==0x108c);ui_dispatch();assert(f.worker_active && f.live==0);
        run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);assert(f.dsm_ready==1 && f.live==(f.streaming?1u:3u) && !f.settings_show && !f.worker_active && f.module_owned);
        unsigned factor=strstr(name,"ui-scale-")?6:1;
        struct tw_image_info info;assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info) && info.width==(int32_t)(3*factor) && info.height==(int32_t)(2*factor) && info.pixel_type==(int16_t)pixel && info.x_dpi.whole==300);
        unsigned char output[16384];struct tw_image_memory m={0};m.memory=(struct tw_memory){9,sizeof(output),output};assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&m)==TWC_XFERDONE && m.rows==2*factor);
        struct tw_pending p;assert(!call(1,TWC_PENDING,TWC_ENDXFER,&p) && !p.count && !f.live && !f.module_owned);
    }
close_ui:
    if(strstr(name,"free-fail"))f.ui_free_fail=1;
    if(strstr(name,"wrong-thread"))f.ui_wrong_thread=1;
    rc=call(1,TWC_UI,TWC_DISABLEDS,&ui);
    if(strstr(name,"free-fail") || strstr(name,"destroy-fail") || strstr(name,"ncdestroy-missing") || strstr(name,"wrong-thread") || strstr(name,"remove-fail") || strstr(name,"cleanup-fail")) {assert(rc==1 && f.settings_owned && call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==1);return;}
    assert(!rc && !f.live && !f.module_owned && !f.window_owned && !f.settings_owned && f.settings_gets==f.settings_frees && f.settings_creates==f.settings_destroys && f.window_gets==f.window_frees);
    assert(!f.pane_proc && f.subclass_gets==f.subclass_removes && f.capture!=opaque(152));
    if(strstr(name,"ui-crop-"))ui_assert_roi(1000,2000,3000,5000);
    if(strstr(name,"ui-list-"))assert(f.ui_master_releases==2 && !f.ui_master && !f.ui_master_attempts);
    assert(!call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL));
}
static void run_orientation(const char *name,int dump) {
    unsigned pixel=2,flag=1,xfer=2,high=0,variant=0,invert=0,level=0,percent=100;int end=0,color=!strncmp(name,"color-",6),graypal=!strncmp(name,"graypal-",8),satcase=!strncmp(name,"sat-",4),scalecase=!strncmp(name,"scale-",6),pipecase=!strncmp(name,"pipe-",5) || scalecase;
    int alloc=!strcmp(name,"orient-alloc"),free_fail=!strcmp(name,"orient-free"),preflight=!strcmp(name,"orient-preflight");
    if(scalecase) {assert(sscanf(name,"scale-%u-%u-%u-%u-%u%n",&pixel,&xfer,&high,&percent,&variant,&end)==5 && !name[end] && pixel<4 && xfer<3 && high<2 && percent>=33 && percent<=600 && variant<2);flag=5;}
    else if(pipecase) {assert(sscanf(name,"pipe-%u-%u-%u-%u%n",&pixel,&xfer,&high,&variant,&end)==4 && !name[end] && pixel<4 && xfer<3 && high<2 && variant<4);flag=(unsigned[]){5,5,1,3}[variant];}
    else if(satcase) {assert(sscanf(name,"sat-%u-%u-%u-%u%n",&pixel,&xfer,&high,&variant,&end)==4 && !name[end] && pixel<4 && xfer<3 && high<2 && variant<4);flag=(unsigned[]){0,1,5,0}[variant];}
    else if(graypal) {assert(sscanf(name,"graypal-%u-%u-%u-%u%n",&xfer,&high,&invert,&level,&end)==4 && !name[end] && xfer<3 && high<2 && invert<2 && level<6);pixel=1;flag=level%3==0?0:level%3==1?1:5;}
    else if(color) {assert(sscanf(name,"color-%u-%u-%u-%u-%u%n",&pixel,&flag,&xfer,&high,&variant,&end)==5 && !name[end] && pixel<4 && flag<8 && xfer<3 && high<2 && variant<3);}
    else if(!alloc && !free_fail && !preflight) {assert(sscanf(name,"orient-%u-%u-%u-%u%n",&pixel,&flag,&xfer,&high,&end)==4 && !name[end] && pixel<4 && flag<8 && xfer<3 && high<2);}
    f.orientation_active=1;f.orientation_alloc_fail=(unsigned)alloc;f.orientation_free_fail=(unsigned)free_fail;f.gray_palette_active=(unsigned)graypal;f.saturation_active=(unsigned)(satcase || pipecase);
    f.scenario=pixel==0?MEMORY_BW:pixel==1?NORMAL:DEFAULT_RGB;f.selected_pixel=pixel<=1?1:2;f.selected_dpi=high?1200:150;f.right=f.bottom=10;
    unsigned dpi=high?(scalecase?2400u:19200u):150u;
    assert(twain_capture_set_orientation(0)==11);assert(!call(1,TWC_IDENTITY,TWC_OPENDS,&identity));set(0x101,4,pixel);set(0x103,4,xfer);set(0x1118,7,dpi);region(0,0,100,100);
    if(scalecase && !variant)assert(!twain_capture_set_edit(6,(int32_t)percent));
    if(pixel==3)assert(!twain_capture_set_palette_selector(1004));
    if(satcase) {
        int32_t sat=variant<2?683:-1000,c=variant==3?1000:-683;
        if(variant&1) {assert(!twain_capture_set_edit(10,sat));assert(!twain_capture_set_contrast(c));}else {assert(!twain_capture_set_contrast(c));assert(!twain_capture_set_edit(10,sat));}
        assert(twain_capture_set_edit(10,1001)==TWC_CC_BADVALUE);
    }
    if(graypal) {
        static const int32_t values[]={0,-1000,-37,1,500,1000};
        assert(!twain_capture_set_edit(0,(int32_t)invert));set(0x1101,7,(uint32_t)values[level]);assert(!twain_capture_set_contrast(level==2 || level==4?-683:0));
    }
    if(color) {
        assert(!twain_capture_set_edit(0,variant!=1));
        for(unsigned i=0;i<3;i++)assert(!twain_capture_set_edit(7+i,variant==0?0:i==0?683:i==1?-37:-500));
        assert(twain_capture_set_edit(7,1001)==TWC_CC_BADVALUE && twain_capture_set_edit(3,1001)==TWC_CC_BADVALUE);
        if(variant==2) {set(0x1101,7,(uint32_t)(int32_t)-37);assert(!twain_capture_set_contrast(683));}
    }
    if(pipecase) {
        if(variant==0 || variant==3)assert(!twain_capture_set_edit(3,variant==0?683:1000));
        if(variant==1)assert(!twain_capture_set_contrast(-683) && !twain_capture_set_edit(10,683));
        if(variant==3)assert(!twain_capture_set_contrast(-683));
        assert(!twain_capture_set_orientation((uint16_t)flag));
        if(variant==1)assert(!twain_capture_set_edit(3,683));
        if(variant==2)assert(!twain_capture_set_edit(3,-1000) && !twain_capture_set_contrast(1000));
        if(variant==0)assert(!twain_capture_set_contrast(-683));
        if(variant!=1)assert(!twain_capture_set_edit(10,variant==2?-1000:683));
    } else assert(!twain_capture_set_orientation((uint16_t)flag));
    if(scalecase && variant)assert(!twain_capture_set_edit(6,(int32_t)percent));
    assert(twain_capture_set_orientation(8)==10);
    if(preflight) {set(0x1118,7,1200);region(0,0,100,7500);}
    struct tw_setup_file file={"C:\\DriverLab\\orientation.bmp",0,0};if(xfer==1)assert(!call(1,TWC_SETUP_FILE,TWC_SET,&file));
    struct tw_ui ui={0,1,opaque(50)};uint16_t rc=call(1,TWC_UI,TWC_ENABLEDS,&ui);
    if(preflight) {assert(rc==1 && !f.starts && !f.opens && !f.live && !f.worker_active);assert(!call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL) && !f.window_owned);return;}
    assert(!rc && f.worker_active && f.module_owned && !f.starts);assert(twain_capture_set_orientation(0)==11);run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);
    assert(f.orientation_allocs==(f.streaming?((alloc || free_fail)?6u:flag?7u:6u):(flag?4u:3u))); /* Raw/work buffers and compact stream lease; USB owners use zero-init flags. */
    if(free_fail) {assert(!f.worker_active && f.module_owned && f.live==(f.streaming?6u:4u) && f.window_owned && call(1,TWC_UI,TWC_DISABLEDS,&ui)==1 && call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL)==1);return;}
    if(alloc) {assert(!f.worker_active && !f.live && f.starts==1 && f.releases==1);assert(!call(1,TWC_UI,TWC_DISABLEDS,&ui) && !call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL) && !f.module_owned && !f.window_owned);return;}
    unsigned factor=high?16:1,w=(flag&1?2u:3u)*factor,h=(flag&1?3u:2u)*factor;
    if(scalecase) {factor=high?2:1;w=((flag&1?2u:3u)*factor*percent+50)/100;h=((flag&1?3u:2u)*factor*percent+50)/100;}
    struct tw_image_info info;
    assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info) && info.width==(int32_t)w && info.height==(int32_t)h && info.pixel_type==(int16_t)pixel && info.x_dpi.whole==(int16_t)dpi && f.live==(f.streaming?1u:3u) && f.starts==1 && f.releases==1);
    unsigned char palette[768];for(unsigned i=0;i<256;i++)palette[3*i]=palette[3*i+1]=palette[3*i+2]=(unsigned char)i;
    if(pixel==3) {struct tw_palette8 p;assert(!call(2,TWC_PALETTE8,TWC_GET,&p));for(unsigned i=0;i<256;i++) {palette[3*i]=p.colors[i].red;palette[3*i+1]=p.colors[i].green;palette[3*i+2]=p.colors[i].blue;}}
    unsigned char memory[16384];memset(memory,0xa5,sizeof(memory));const unsigned char *payload,*image,*colors=NULL;unsigned bytes,stride,bits,bgr,bottom;void *dib=NULL;
    if(xfer==0) {
        assert(call(2,TWC_IMAGE_NATIVE,TWC_GET,&dib)==6 && dib);payload=GlobalLock(dib);unsigned count=le32(payload+32);bits=payload[14];stride=((w*bits+31)/32)*4;bytes=40+4*count+stride*h;image=payload+40+4*count;colors=bits<=8?payload+40:NULL;bgr=1;bottom=1;
    } else if(xfer==1) {
        assert(call(2,TWC_IMAGE_FILE,TWC_GET,NULL)==6);payload=f.file;bytes=f.file_used;assert(payload[0]=='B' && payload[1]=='M' && le32(payload+2)==bytes && le32(payload+18)==w && le32(payload+22)==h);bits=24;stride=(w*3+3)&~3u;image=payload+54;bgr=1;bottom=1;
    } else {
        struct tw_image_memory transfer={0};transfer.memory=(struct tw_memory){9,sizeof(memory),memory};assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&transfer)==6 && transfer.rows==h && transfer.columns==w);bits=pixel==0?1:pixel==2?24:8;stride=((w*bits+31)/32)*4;bytes=stride*h;assert(transfer.bytes_written==bytes && transfer.bytes_per_row==stride);payload=image=memory;bgr=bottom=0;
    }
    static const unsigned order[8][6]={{0,1,2,3,4,5},{3,0,4,1,5,2},{5,4,3,2,1,0},{2,5,1,4,0,3},{2,1,0,5,4,3},{5,2,4,1,3,0},{3,4,5,0,1,2},{0,3,1,4,2,5}};
    for(unsigned y=0;y<h;y++) {
        const unsigned char *row=image+(bottom?h-1-y:y)*stride;unsigned logical=(w*bits+7)/8;
        for(unsigned x=logical;x<stride;x++)assert(row[x]==(xfer==2 && pixel!=0?0xa5:0));
        if(!high && !color && !graypal && !satcase && !pipecase)for(unsigned x=0;x<w;x++) {
            unsigned i=order[flag][y*w+x];for(unsigned c=0;c<3;c++) {
                unsigned actual;
                if(bits==24)actual=row[3*x+(bgr?2-c:c)];
                else {unsigned index=bits==1?(row[x/8]>>(7-x%8))&1:row[x];actual=colors?colors[4*index+2-c]:pixel==0?255*index:pixel==3?palette[3*index+c]:index;}
                unsigned expected=pixel==0?255u*((i==1 || i==2 || i==4)?1u:0u):pixel==1?'a'+i:'a'+3*i+c;assert(actual==expected);
            }
        }
    }
    struct tw_pending pending;assert(!call(1,TWC_PENDING,TWC_ENDXFER,&pending) && !pending.count && !f.live && !f.module_owned);assert(!call(1,TWC_UI,TWC_DISABLEDS,&ui) && !call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL) && !f.window_owned);
    if(dump) {uint32_t header[8]={0x3144524f,w,h,pixel,flag,xfer,stride,bytes};assert(fwrite(header,1,sizeof(header),stdout)==sizeof(header) && fwrite(palette,1,768,stdout)==768 && fwrite(payload,1,bytes,stdout)==bytes);}
    if(dib) {GlobalUnlock(dib);GlobalFree(dib);}assert(!f.global_live);
}
static void run_crop_hidden(const char *name) {
    unsigned pixel=0;char shape[12];int end=0;assert(sscanf(name,"crop-hidden-%11[^-]-%u%n",shape,&pixel,&end)==2 && !name[end] && pixel<4);
    f.ui_large_image=!strcmp(shape,"wide")?2:3;assert(!strcmp(shape,"wide") || !strcmp(shape,"tall"));
    f.selected_dpi=150;f.selected_pixel=pixel<=1?1:2;f.scenario=f.selected_pixel==1?NORMAL:DEFAULT_RGB;f.top=f.left=0;f.bottom=1169;f.right=850;
    assert(!call(1,TWC_IDENTITY,TWC_OPENDS,&identity));set(0x101,4,pixel);set(0x103,4,2);set(0x1118,7,150);region(0,0,8500,11690);
    struct tw_ui ui={0,1,opaque(50)};assert(!call(1,TWC_UI,TWC_ENABLEDS,&ui) && f.worker_active);run_worker();ui_event(0x108a,f.ready_session,f.ready_generation);
    unsigned w=f.ui_large_image==2?1296:5,h=f.ui_large_image==2?9:1760;struct tw_image_info info;assert(!call(2,TWC_IMAGE_INFO,TWC_GET,&info) && info.width==(int32_t)w && info.height==(int32_t)h && info.pixel_type==(int16_t)pixel);
    unsigned rows=0;unsigned char output[16384];
    while(rows<h) {struct tw_image_memory transfer={0};transfer.memory=(struct tw_memory){9,sizeof(output),output};uint16_t rc=call(2,TWC_IMAGE_MEMORY,TWC_GET,&transfer);assert((rc==TWC_SUCCESS || rc==TWC_XFERDONE) && transfer.columns==w && transfer.rows && transfer.y_offset==rows);rows+=transfer.rows;assert((rc==TWC_XFERDONE)==(rows==h));}
    struct tw_pending pending;assert(!call(1,TWC_PENDING,TWC_ENDXFER,&pending) && !pending.count && !f.live && !f.module_owned);
    assert(!call(1,TWC_UI,TWC_DISABLEDS,&ui) && !call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL) && !f.window_owned && f.starts==1);
}
static void run_stream_boundary(const char *name) {
    f.scenario=NORMAL;f.stream_new_page=1;f.stream_coalesced=strcmp(name,"stream-new-page")!=0;f.stream_extra_page=!strcmp(name,"stream-two-pages");
    assert(!call(1,TWC_IDENTITY,TWC_OPENDS,&identity));set(0x103,4,2);set(0x101,4,1);
    f.selected_dpi=150;f.selected_pixel=1;f.bottom=1169;f.right=850;
    struct tw_ui ui={0,0,opaque(50)};assert(!call(1,TWC_UI,TWC_ENABLEDS,&ui));run_worker();
    struct {void *window;uint32_t message;uintptr_t w;intptr_t l;} message={opaque(50),0x108a,f.ready_session,f.ready_generation};struct tw_event event={&message,0x5a5a};
    assert(call(1,TWC_EVENT,TWC_PROCESSEVENT,&event)==TWC_NOTDSEVENT && f.dsm_ready==1);
    for(unsigned i=0;i<1+f.stream_extra_page;i++) {
        unsigned char output[16384];memset(output,0xa5,sizeof(output));struct tw_image_memory x={0};x.memory=(struct tw_memory){9,sizeof(output),output};
        assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,&x)==TWC_XFERDONE && x.rows==2 && x.columns==3 && !memcmp(output,"abc",3) && !memcmp(output+4,"def",3) && output[3]==0xa5 && output[7]==0xa5);
        struct tw_pending p={42,0xdecafbad};assert(!call(1,TWC_PENDING,TWC_ENDXFER,&p) && p.count==f.stream_extra_page-i && p.eoj==0xdecafbad && !f.stream_cancel_commands);
        assert(f.module_owned==(i<f.stream_extra_page));
    }
    assert(!f.live && !f.module_owned && f.critical_gets==f.critical_frees && !f.changed_owned && !f.space_owned);
    assert(!call(1,TWC_UI,TWC_DISABLEDS,&ui) && !call(1,TWC_IDENTITY,TWC_CLOSEDS,NULL) && !f.window_owned);
}
int main(int argc,char **argv) {
    if(argc==2 && !strncmp(argv[1],"stream-",7)) {run_stream_boundary(argv[1]);printf("%s bound capture passed; synthetic API only\n",argv[1]);return 0;}
    const char *request=argv[1];if(argc>=2 && !strncmp(request,"handle-",7)) {f.memory_handle=1;request+=7;}
    if(argc>=2 && !strncmp(request,"crop-hidden-",12)) {assert(argc==2);run_crop_hidden(request);printf("%s bound capture passed; synthetic API only\n",request);return 0;}
    if(argc>=2 && !strncmp(request,"ui-",3)) {
        assert(argc==2 || (argc==3 && (!strcmp(argv[2],"--dump-ui") || !strcmp(argv[2],"--dump-ui-layout") || !strcmp(argv[2],"--dump-dimensions") || !strcmp(argv[2],"--dump-size"))));f.ui_dimension_dump=argc==3 && !strcmp(argv[2],"--dump-dimensions");f.ui_size_dump=argc==3 && !strcmp(argv[2],"--dump-size");f.ui_dump=argc==3 && !f.ui_dimension_dump && !f.ui_size_dump;run_ui(request);
        if(f.ui_dump) {assert(f.ui_dib_bytes);if(!strcmp(argv[2],"--dump-ui-layout"))assert(fwrite(f.ui_draw_args,4,6,stdout)==6);assert(fwrite(f.ui_dib,1,f.ui_dib_bytes,stdout)==f.ui_dib_bytes);}else if(!f.ui_dimension_dump && !f.ui_size_dump)printf("%s bound capture passed; synthetic API only\n",request);return 0;
    }
    if(argc>=2 && (!strncmp(request,"orient-",7) || !strncmp(request,"color-",6) || !strncmp(request,"graypal-",8) || !strncmp(request,"sat-",4) || !strncmp(request,"pipe-",5) || !strncmp(request,"scale-",6))) {assert(argc==2 || (argc==3 && !strcmp(argv[2],"--dump-orientation")));run_orientation(request,argc==3);if(argc==2)printf("%s bound capture passed; synthetic API only\n",request);return 0;}
    assert(argc==2 || (argc==3 && !strcmp(argv[2],"--dump-indexed")));assert(twain_capture_set_palette_selector(0)==11);
    if(!strcmp(request,"progress-cancel-click") || !strcmp(request,"progress-cancel-key") || !strcmp(request,"progress-hidden") || !strcmp(request,"progress-create-reentry")) {
        f.reenter_window=!strcmp(request,"progress-create-reentry");
        assert(!call(1,3,TWC_OPENDS,&identity));unsigned hidden=!strcmp(request,"progress-hidden");
        if(hidden)set(0x100b,65535,0);
        assert(current(0x100b)==!hidden);
        struct tw_ui ui={0,1,opaque(50)};assert(!call(1,9,TWC_ENABLEDS,&ui) && !ui.modal_ui && f.worker_active && f.module_owned && f.window_owned && f.window_show==!hidden);
        if(!hidden) {
            assert(f.dialog(opaque(141),0x111,2,!strcmp(request,"progress-cancel-key")?0:(intptr_t)opaque(142))==1 && f.cancel_signalled);
            struct tw_pending p={0};assert(!call(1,TWC_PENDING,TWC_GET,&p) && !p.count && !f.worker_active && !f.live && f.module_owned && f.window_owned);
            assert(call(2,TWC_IMAGE_MEMORY,TWC_GET,NULL)==TWC_CANCEL);
        }
        assert(!call(1,9,TWC_DISABLEDS,&ui) && !call(1,3,TWC_CLOSEDS,NULL));
        assert(!f.opens && !f.starts && !f.calls && !f.live && !f.module_owned && !f.window_owned && f.module_gets==1 && f.module_frees==1 && f.window_gets==1 && f.window_frees==1 && f.window_destroys==1);
        assert(f.reentered_window==f.reenter_window);
        printf("%s bound capture passed; synthetic API only\n",argv[1]);return 0;
    }
    if(!strcmp(request,"indexed-alloc") || !strcmp(request,"indexed-observed")) {
        f.scenario=INDEXED;f.indexed_index=9;f.indexed_xfer=2;f.indexed_failure=!strcmp(request,"indexed-alloc")?1:2;f.high_failure=f.indexed_failure==1?2:0;
        assert(indexed_vectors[9].selector==0 && indexed_vectors[9].dpi==19200);run_indexed();printf("%s bound capture passed; synthetic API only\n",argv[1]);return 0;
    }
    if(!strcmp(request,"indexed-bad-system")) {
        f.scenario=INDEXED_BAD_SYSTEM;
        for(unsigned i=0;i<sizeof(indexed_vectors)/sizeof(*indexed_vectors);i++)if(indexed_vectors[i].selector==1004 && indexed_vectors[i].reserved==20) {f.indexed_index=i;break;}
        run_indexed();printf("%s bound capture passed; synthetic API only\n",argv[1]);return 0;
    }
    if(!strncmp(request,"indexed-",8)) {
        int end=0;assert(sscanf(request,"indexed-%u-%u%n",&f.indexed_index,&f.indexed_xfer,&end)==2 && !request[end] && f.indexed_index<sizeof(indexed_vectors)/sizeof(*indexed_vectors) && f.indexed_xfer<3);f.indexed_dump=argc==3;f.scenario=INDEXED;run_indexed();if(!f.indexed_dump)printf("%s bound capture passed; synthetic API only\n",argv[1]);return 0;
    }
    assert(argc==2);const char *names[]={"normal","short-set","missing-row","pending","multiple","bad-window","default-rgb","configured","region-gray","oversize","native-rgb","native-gray","file-rgb","file-gray","memory-bw","native-bw","file-bw","bright-gray-memory","dark-gray-memory","dark-gray-native","bright-rgb-file","dark-bw-memory","bright-bw-native","dark-rgb-memory","reset-axis","high","unit-regular","unit-office","unit-path-fail","unit-path-long","unit-explicit"};
    int found=0;for(unsigned i=0;i<sizeof(names)/sizeof(names[0]);i++)if(!strcmp(request,names[i])) {f.scenario=(int)i;found=1;}
    assert(twain_capture_set_contrast(0)==11);
    if(!strncmp(request,"high-",5) || !strncmp(request,"edit-",5)) {
        char pixel[8],xfer[8];int end=0;f.edit=!strncmp(request,"edit-",5);assert(sscanf(request+5,"%7[^-]-%u-%7[^-]%n",pixel,&f.high_dpi,xfer,&end)==3);end+=5;
        f.high_pixel=!strcmp(pixel,"bw")?0:!strcmp(pixel,"gray")?1:2;assert(f.high_pixel!=2 || !strcmp(pixel,"rgb"));
        f.high_xfer=!strcmp(xfer,"native")?0:!strcmp(xfer,"file")?1:2;assert(f.high_xfer!=2 || !strcmp(xfer,"memory"));
        const char *suffix=request+end;
        if(f.edit) {
            if(!strncmp(suffix,"-pos",4)) {f.contrast_index=0;f.contrast=1000;}
            else {assert(!strncmp(suffix,"-neg",4));f.contrast_index=1;f.contrast=-683;}
            suffix+=4;if(!strcmp(suffix,"-bright"))f.high_brightness=1;else assert(!*suffix);
        } else if(!strcmp(suffix,"-bright"))f.high_brightness=1;
        else if(!strcmp(suffix,"-dark"))f.high_brightness=2;
        else if(!strcmp(suffix,"-oversize"))f.high_failure=1;
        else if(!strcmp(suffix,"-alloc"))f.high_failure=2;
        else if(!strcmp(suffix,"-observed"))f.high_failure=3;
        else assert(!*suffix);
        assert((f.edit && f.high_dpi==150) || f.high_dpi==2400 || f.high_dpi==4800 || f.high_dpi==9600 || f.high_dpi==19200);
        f.scenario=HIGH_DPI;found=1;
    }
    assert(found);
    f.clock=0xfffffff0u;
    for(unsigned repeat=0;repeat<(f.scenario==NORMAL || (f.scenario==HIGH_DPI && !f.high_failure)?2u:1u);repeat++) {
        assert(call(1,3,TWC_OPENDS,&identity)==0);
        assert(current(0x101)==2 && current(0x1118)==150 && current(0x1119)==150 && current(0x112b)==24 && current(0x103)==0 && current(0x1101)==0);
        if(f.scenario>=UNIT_REGULAR) {
            uint16_t preferred=f.scenario==UNIT_EXPLICIT?4:0;
            struct tw_capability cap={0x102,preferred,NULL};unsigned before=f.path_calls;
            assert(!call(1,1,TWC_GETCURRENT,&cap));uint16_t expected=f.scenario==UNIT_OFFICE || preferred==4?4:5;
            assert(cap.container==expected && f.path_calls==before+(preferred?0u:1u) && f.module_calls==f.path_calls);
            unsigned char *p=GlobalLock(cap.handle);assert(p[0]==(expected==4?1:4) && !p[1]);GlobalUnlock(cap.handle);GlobalFree(cap.handle);
            struct tw_identity foreign={.id=99};cap=(struct tw_capability){0x102,0,NULL};before=f.path_calls;
            assert(DS_Entry(&foreign,1,1,TWC_GET,&cap)==1 && f.path_calls==before);
            cap=(struct tw_capability){0x102,5,NULL};assert(!call(1,1,TWC_GETDEFAULT,&cap) && cap.container==5 && f.path_calls==before);
            GlobalFree(cap.handle);assert(!call(1,3,TWC_CLOSEDS,NULL) && !f.live && !f.global_live && !f.opens && !f.calls);
            printf("%s bound capture passed; synthetic API only\n",argv[1]);return 0;
        }
        if(f.scenario==RESET_AXIS) {
            set(0x1118,7,300);struct tw_capability cap={0x1118,5,NULL};
            assert(!call(1,1,TWC_RESET,&cap) && cap.container==4);GlobalFree(cap.handle);
            assert(current(0x1118)==150 && current(0x1119)==300);
            struct tw_ui blocked={0,0,opaque(50)};struct tw_status status={0};
            assert(call(1,9,TWC_ENABLEDS,&blocked)==1 && !f.calls && !f.opens && !f.starts);
            assert(!call(1,8,TWC_GET,&status) && status.condition==10);
            cap=(struct tw_capability){0x1119,5,NULL};assert(!call(1,1,TWC_RESET,&cap) && cap.container==4);GlobalFree(cap.handle);
            assert(current(0x1118)==150 && current(0x1119)==150);
        }
        int bw=is_bw(f.scenario),adjusted=f.scenario>=BRIGHT_GRAY_MEMORY && f.scenario<=DARK_RGB_MEMORY;
        int native=(f.scenario==HIGH_DPI && f.high_xfer==0) || f.scenario==NATIVE_RGB || f.scenario==NATIVE_GRAY || f.scenario==NATIVE_BW || f.scenario==DARK_GRAY_NATIVE || f.scenario==BRIGHT_BW_NATIVE;
        int file=(f.scenario==HIGH_DPI && f.high_xfer==1) || f.scenario==FILE_RGB || f.scenario==FILE_GRAY || f.scenario==FILE_BW || f.scenario==BRIGHT_RGB_FILE;
        if(file) {set(0x103,4,1);struct tw_setup_file setup={0};memcpy(setup.name,"C:\\scan\\output.bmp",19);setup.format=2;assert(call(1,TWC_SETUP_FILE,TWC_SET,&setup)==0);}
        else if(!native)set(0x103,4,2);
        f.selected_dpi=150;f.selected_pixel=1;f.top=f.left=0;f.bottom=1169;f.right=850;
        if(f.scenario!=DEFAULT_RGB && f.scenario!=NATIVE_RGB && f.scenario!=FILE_RGB)set(0x101,4,1);
        if(f.scenario==DEFAULT_RGB || f.scenario==NATIVE_RGB || f.scenario==FILE_RGB)f.selected_pixel=2;
        if(f.scenario==BRIGHT_RGB_FILE || f.scenario==DARK_RGB_MEMORY) {set(0x101,4,2);f.selected_pixel=2;}
        if(bw) {set(0x112b,4,1);assert(current(0x101)==0 && current(0x112b)==1);}
        int brightness=0;
        if(f.scenario==BRIGHT_GRAY_MEMORY || f.scenario==BRIGHT_RGB_FILE)brightness=500;
        if(f.scenario==DARK_GRAY_MEMORY || f.scenario==DARK_GRAY_NATIVE || f.scenario==DARK_BW_MEMORY)brightness=-1000;
        if(f.scenario==BRIGHT_BW_NATIVE)brightness=1000;
        if(f.scenario==DARK_RGB_MEMORY)brightness=-4;
        if(adjusted) {set(0x1101,7,(uint32_t)(int32_t)brightness);assert(current(0x1101)==(uint32_t)(int32_t)brightness);}
        if(f.scenario==CONFIGURED) {
            set(0x1118,7,300);assert(current(0x1119)==300);set(0x112b,4,24);assert(current(0x101)==2);
            region(500,250,2500,2250);f.selected_dpi=300;f.selected_pixel=2;f.top=25;f.left=50;f.bottom=225;f.right=250;
        }
        if(f.scenario==REGION_GRAY) {
            set(0x1119,7,600);assert(current(0x1118)==600);region(100,200,1100,1200);
            f.selected_dpi=600;f.top=20;f.left=10;f.bottom=120;f.right=110;
        }
        if(f.scenario==HIGH_DPI) {
            set(0x101,4,f.high_pixel);f.selected_pixel=f.high_pixel==2?2:1;
            set(0x1118,7,f.high_dpi);f.selected_dpi=f.high_dpi>1200?1200:f.high_dpi;
            brightness=f.high_brightness==1?500:f.high_brightness==2?-1000:0;
            set(0x1101,4,(uint32_t)(int32_t)brightness);
            if(f.high_failure!=1) {region(0,0,100,100);f.bottom=f.right=10;}
            if(f.edit) {assert(!twain_capture_set_contrast(f.contrast));assert(twain_capture_set_contrast(1001)==10);}
        }
        if(f.scenario==OVERSIZE) {set(0x101,4,2);set(0x1118,7,600);}
        struct tw_ui ui={0,0,opaque(50)};uint16_t enabled=call(1,9,TWC_ENABLEDS,&ui);
        if(!enabled)run_worker();
        if(f.scenario==HIGH_DPI && f.high_failure) {
            struct tw_status status={0};assert(enabled==(f.high_failure==1?1:0) && f.posts==(f.high_failure==1?0u:1u) && !f.live && !f.global_live);
            assert(!call(1,8,TWC_GET,&status) && status.condition==2);
            if(f.high_failure==3)assert(f.starts==1 && f.releases==1 && f.opens==1 && f.closes==2);
            else assert(!f.calls && !f.opens && !f.starts);
            assert(!call(1,3,TWC_CLOSEDS,NULL));break;
        }
        if(f.scenario!=HIGH_DPI && f.scenario!=NORMAL && f.scenario!=DEFAULT_RGB && f.scenario!=CONFIGURED && f.scenario!=REGION_GRAY && f.scenario!=RESET_AXIS && !native && !file && !bw && !adjusted) {
            int early=f.scenario==INVALID_WINDOW || f.scenario==OVERSIZE;
            assert(enabled==(early?1:0) && f.posts==(early?0u:1u));struct tw_status status={0};assert(call(1,8,1,&status)==0);
            if(f.scenario==MULTIPLE || f.scenario==INVALID_WINDOW || f.scenario==OVERSIZE) {
                assert(status.condition==(f.scenario==MULTIPLE?3:f.scenario==OVERSIZE?2:10) && !f.calls && !f.opens && !f.live);
                if(f.scenario==INVALID_WINDOW) {
                    struct tw_palette8 palette;assert(!call(2,TWC_PALETTE8,TWC_GET,&palette));
                    assert(palette.count==256 && !palette.type && palette.colors[215].red==255 &&
                        palette.colors[215].blue==255 && !palette.colors[216].red && f.palette_gets==1 && f.palette_releases==1);
                }
                assert(call(1,3,TWC_CLOSEDS,NULL)==0);
            } else {
                assert(status.condition==5 && call(1,3,TWC_CLOSEDS,NULL)==1 && !f.releases && f.live>=3 && f.module_owned && !f.module_frees);
                if(f.scenario==SHORT_SET)assert(f.starts==0 && !f.closes && f.reservation_refs==1);
                if(f.scenario==PENDING_FOREVER)assert(f.cancels==1 && !f.closes && f.live==4 && f.reservation_refs==1);
            }
            break;
        }
        assert(enabled==0 && f.posts==repeat+1 && f.live==(f.streaming?1u:3u) && f.opens==repeat+1 && f.closes==2*(repeat+1));
        assert(twain_capture_set_contrast(0)==11);
        struct {void *window;uint32_t message;uintptr_t w;intptr_t l;} message={opaque(50),0x108a,f.ready_session,f.ready_generation};struct tw_event event={&message,0x5a5a};
        assert(call(1,2,TWC_PROCESSEVENT,&event)==5 && event.message==0x5a5a && f.dsm_ready==repeat+1 && f.dsm_loads==f.dsm_calls && f.dsm_gets==f.dsm_calls && f.dsm_frees==f.dsm_calls);
        struct tw_image_info info={0};
        if(f.scenario==HIGH_DPI) {
            high_transfer(repeat,&ui);
            continue;
        }
        assert(call(2,0x101,1,&info)==0 && info.width==3 && info.height==2 && info.pixel_type==(int16_t)(bw?0:f.selected_pixel) && info.x_dpi.whole==(int16_t)f.selected_dpi && info.y_dpi.whole==(int16_t)f.selected_dpi);
        if(bw)assert(info.samples==1 && info.bits[0]==1 && info.bits_per_pixel==1);
        void *dib=NULL;
        if(file) {
            assert(call(2,TWC_IMAGE_FILE,TWC_GET,NULL)==6 && f.file_used==78 && f.file[0]=='B' && f.file[1]=='M');
            assert(f.file[28]==24 && f.file_creates==2 && f.file_closes==2 && !f.file_open);
            if(bw) {const unsigned char pixels[24]={0,0,0,255,255,255,0,0,0,0,0,0,0,0,0,255,255,255,255,255,255,0,0,0};assert(!memcmp(f.file+54,pixels,24));}
            else if(f.selected_pixel==1)assert(!memcmp(f.file+54,"dddeeefff\0\0\0aaabbbccc\0\0",24));
            else if(f.scenario==BRIGHT_RGB_FILE) {const unsigned char order[24]="lkjonmrqp\0\0\0cbafedihg\0\0";for(unsigned i=0;i<24;i++)assert(f.file[54+i]==(i%12<9?order[i]+128:0));}
            else assert(!memcmp(f.file+54,"lkjonmrqp\0\0\0cbafedihg\0\0",24));
        } else if(native) {
            assert(call(2,TWC_IMAGE_NATIVE,TWC_GET,&dib)==6 && dib);
            unsigned char *p=GlobalLock(dib);assert(p[0]==40 && p[4]==3 && p[8]==2 && p[12]==1 && p[14]==(bw?1:f.selected_pixel==1?8:24));
            if(bw) {unsigned char pixels[8]={0x40,0,0,0,0x60,0,0,0};if(f.scenario==BRIGHT_BW_NATIVE)pixels[0]=pixels[4]=0xe0;assert(p[32]==2 && p[44]==255 && !memcmp(p+48,pixels,8));}
            else if(f.scenario==DARK_GRAY_NATIVE) {const unsigned char pixels[8]={255,129,254,0,0,126,128,0};assert(!memcmp(p+1064,pixels,8));for(unsigned i=0;i<256;i++)assert(le32(p+40+4*i)==(i==255?0x010101u:0));}
            else if(f.selected_pixel==1)assert(!memcmp(p+1064,"def\0abc\0",8));
            else {const char pixels[24]="lkjonmrqp\0\0\0cbafedihg\0\0";assert(!memcmp(p+40,pixels,24));}
            GlobalUnlock(dib);
        } else {
            unsigned char output[16384];memset(output,0xa5,sizeof(output));struct tw_image_memory transfer={0};f.memory_output=output;transfer.memory=(struct tw_memory){f.memory_handle?17u:9u,sizeof(output),f.memory_handle?opaque(69):output};
            unsigned logical=bw?4:f.selected_pixel==1?3:9,stride=(logical+3)&~3u,bytes=2*stride;
            assert(call(2,0x103,1,&transfer)==6 && transfer.bytes_written==bytes && transfer.rows==2 && transfer.columns==3);
            if(bw) {unsigned char pixels[8]={0x60,0,0,0,0x40,0,0,0};if(f.scenario==DARK_BW_MEMORY) {pixels[0]=0;pixels[4]=0x40;}assert(transfer.bytes_per_row==4 && !memcmp(output,pixels,8));}
            else {
                const unsigned char bright[6]={64,190,192,255,193,255},dark[6]={0,0,0,127,1,126};
                const unsigned char *expected=f.scenario==BRIGHT_GRAY_MEMORY?bright:f.scenario==DARK_GRAY_MEMORY?dark:(const unsigned char *)(f.selected_pixel==1?"abcdef":"abcdefghijklmnopqr");
                for(unsigned y=0;y<2;y++) {assert(!memcmp(output+y*stride,expected+y*logical,logical));for(unsigned k=logical;k<stride;k++)assert(output[y*stride+k]==0xa5);}
            }
            assert(output[bytes]==0xa5 && !f.memory_locked && f.memory_locks==f.memory_unlocks);f.memory_output=NULL;
            if(f.memory_handle)assert(f.memory_locks);
        }
        struct tw_pending pending={0};assert(call(1,5,TWC_ENDXFER,&pending)==0 && !pending.count && !f.live);
        assert(!f.module_owned && f.module_gets==f.module_frees);
        assert(call(1,9,TWC_DISABLEDS,&ui)==0 && call(1,3,TWC_CLOSEDS,NULL)==0);
        assert(!f.window_owned && f.window_gets==f.window_frees && f.window_creates==f.window_destroys);
        if(dib) {unsigned char *p=GlobalLock(dib);assert(p[4]==3 && p[8]==2);GlobalUnlock(dib);GlobalFree(dib);}
    }
    if(f.scenario==NORMAL)assert(f.starts==2 && f.releases==2 && f.clock<0xfffffff0u);
    assert(!f.global_live);
    printf("%s bound capture passed; synthetic API only\n",argv[1]);return 0;
}
