/* SPDX-License-Identifier: GPL-2.0-or-later. Real CP/SW/AC; synthetic Win32 APIs. */
#include "scanner_capture_port_win32.h"
#include "scanner_win32_api.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
enum {NORMAL,SHORT_SET,MISSING_ROW,PENDING_FOREVER,SHORT_GET,DEVICE_ABORT,TRAILING,LARGE_READ,RESET_GET,CANCEL_REPLY_PENDING};
static struct {
    int scenario;uint32_t error,clock,kind,size,queued,offset,read_index,await_settings;
    unsigned reservation_refs,calls,opens,closes,posts,cancels,starts,releases,live,freeze_clock,advance_clock_on_end;
    uint32_t start_ack_end,image_end,protocol_cancels,cancel_at_offset;
    uint32_t selected_dpi,selected_pixel,top,left,bottom,right,image_width,image_height;
    void *allocations[32];
    unsigned char *buffer;uint32_t *count;struct sw_overlapped *operation;
    unsigned char queue[80000],settings[100];
    unsigned alloc_attempts,fail_alloc,free_attempts,fail_free,callback_calls;
} f;
static void put(unsigned char *p,uint32_t v) {p[0]=(unsigned char)(v>>24);p[1]=(unsigned char)(v>>16);p[2]=(unsigned char)(v>>8);p[3]=(unsigned char)v;}
static uint32_t get(const unsigned char *p) {return (uint32_t)p[0]<<24|(uint32_t)p[1]<<16|(uint32_t)p[2]<<8|p[3];}
static void append(unsigned op,const unsigned char *data,unsigned size) {
    assert(f.queued+32+size<=sizeof(f.queue));unsigned char *p=f.queue+f.queued;memset(p,0,32);
    put(p,0x41535001);put(p+4,op);put(p+20,size);if(size)memcpy(p+32,data,size);f.queued+=32+size;
}
static void completed_write(void) {
    if(f.offset==f.queued)f.offset=f.queued=0;else assert(!f.await_settings && f.size==32 && get(f.buffer+4)==3);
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
        f.starts++;append(2,NULL,0);f.start_ack_end=f.queued;
        append(9,f.settings,100);append(10,NULL,0);append(11,NULL,0);
        unsigned char image[72024]={0};unsigned width=f.image_width?f.image_width:3,height=f.image_height?f.image_height:2,stride=(width+3)&~3u,components=f.selected_pixel==1?1:3;
        unsigned bytes=stride*height*components;assert(bytes<=sizeof(image)-24);
        put(image,f.selected_pixel==1?6:10);put(image+4,99);put(image+8,77);put(image+12,1);put(image+16,width);put(image+20,stride);
        for(unsigned y=0;y<height;y++)for(unsigned plane=0;plane<components;plane++)for(unsigned x=0;x<width;x++) {
            unsigned channel=components==1?0:plane==0?2:plane==1?0:1;
            image[24+(y*components+plane)*stride+x]=(unsigned char)((97+(y*width+x)*components+channel)%251);
        }
        if(f.scenario==DEVICE_ABORT)append(4,NULL,0);
        else {append(5,image,24+bytes-(f.scenario==MISSING_ROW?1:0));f.image_end=f.queued;append(14,NULL,0);append(13,NULL,0);append(12,NULL,0);}
    } else if(op==3) {f.protocol_cancels++;f.cancel_at_offset=f.offset;append(4,NULL,0);}
    else {assert(op==1);f.releases++;append(1,NULL,0);if(f.scenario==TRAILING)append(99,NULL,0);}
}
void *GetProcessHeap(void) {return (void *)10;}
void *HeapAlloc(void *heap,uint32_t flags,size_t size) {
    assert(heap==(void *)10 && (flags==0 || flags==8));if(++f.alloc_attempts==f.fail_alloc)return NULL;void *p=flags?calloc(1,size):malloc(size);assert(p);
    for(unsigned i=0;i<32;i++)if(!f.allocations[i]) {f.allocations[i]=p;f.live++;return p;}
    abort();
}
int HeapFree(void *heap,uint32_t flags,void *p) {
    assert(heap==(void *)10 && !flags);if(++f.free_attempts==f.fail_free) {f.error=8;return 0;}
    for(unsigned i=0;i<32;i++)if(f.allocations[i]==p) {free(p);f.allocations[i]=NULL;f.live--;return 1;}
    abort();
}
uint32_t GetLastError(void) {return f.error;}
void SetLastError(uint32_t error) {f.error=error;}
void *LocalFree(void *descriptor) {assert(descriptor==(void *)51);return NULL;}
int ConvertStringSecurityDescriptorToSecurityDescriptorW(const uint16_t *acl,uint32_t version,void **descriptor,uint32_t *length) {
    assert(acl[0]=='D' && version==1 && !length);
    *descriptor=(void *)51;return 1;
}
void *CreateMutexExW(struct sw_security_attributes *attributes,const uint16_t *name,uint32_t flags,uint32_t access) {
    static const uint16_t expected[]=u"Global\\M1136-Independent-USBSCAN-Reservation-v1";
    assert(attributes->length==sizeof(*attributes) && attributes->descriptor==(void *)51 && !attributes->inherit);
    assert(!memcmp(name,expected,sizeof(expected)) && !flags && access==0x00100000);
    if(f.reservation_refs++)f.error=183;
    return (void *)50;
}
uint32_t GetCurrentThreadId(void) {return 41;}
static int stalled(void) {
    return f.scenario==PENDING_FOREVER || (f.scenario==CANCEL_REPLY_PENDING && f.protocol_cancels && f.kind==SW_READ);
}
uint32_t GetTickCount(void) {
    if(stalled())f.clock+=1000;
    else if(f.advance_clock_on_end && f.starts && !f.releases && f.offset==f.queued)f.clock+=100;
    else if(!f.freeze_clock)f.clock++;
    return f.clock;
}
void *CreateFileW(const uint16_t *p,uint32_t a,uint32_t b,void *c,uint32_t d,uint32_t e,void *g) {(void)p;(void)a;(void)b;(void)c;(void)d;(void)e;(void)g;abort();}
void *CreateEventW(void *a,int b,int c,const uint16_t *d) {(void)a;(void)b;(void)c;(void)d;abort();}
int ResetEvent(void *event) {assert(event==(void *)30);if(f.scenario==RESET_GET) {f.error=6;return 0;}return 1;}
int CloseHandle(void *p) {assert(p==(void *)50 && f.reservation_refs);f.reservation_refs--;return 1;}
static int pending(void *h,void *data,uint32_t size,uint32_t *count,struct sw_overlapped *operation,uint32_t kind) {
    assert(h==(void *)20 && data && count && operation->event==(void *)30);f.calls++;f.buffer=data;f.size=size;f.count=count;f.operation=operation;f.kind=kind;
    *count=0xfefefefe;f.error=997;return 0;
}
int ReadFile(void *h,void *p,uint32_t n,uint32_t *count,struct sw_overlapped *o) {return pending(h,p,n,count,o,SW_READ);}
int WriteFile(void *h,const void *p,uint32_t n,uint32_t *count,struct sw_overlapped *o) {return pending(h,(void *)p,n,count,o,SW_WRITE);}
int DeviceIoControl(void *h,uint32_t c,void *in,uint32_t n,void *out,uint32_t m,uint32_t *count,struct sw_overlapped *o) {
    (void)h;(void)c;(void)in;(void)n;(void)out;(void)m;(void)count;(void)o;abort();
}
uint32_t WaitForSingleObject(void *event,uint32_t ms) {assert(event==(void *)30 && ms==100);return stalled()?258:0;}
int GetOverlappedResult(void *h,struct sw_overlapped *o,uint32_t *count,int wait) {
    assert(h==(void *)20 && o==f.operation && o->event==(void *)30 && !wait);*f.count=0xedededed;
    if(f.kind==SW_WRITE) {
        *count=f.size;
        if(f.scenario==SHORT_SET && f.size==100)*count=99;
        if(f.scenario==SHORT_GET && f.size==32 && get(f.buffer+4)==6)*count=31;
        completed_write();
    } else {
        static const uint32_t chunks[]={1,3,7,20,64,2,11};assert(f.offset<f.queued);
        uint32_t n=f.scenario==LARGE_READ || f.scenario==TRAILING?2048:chunks[f.read_index++%7];if(n>f.queued-f.offset)n=f.queued-f.offset;if(n>f.size)n=f.size;
        memcpy(f.buffer,f.queue+f.offset,n);f.offset+=n;*count=n;
    }
    return 1;
}
int CancelIo(void *h) {assert(h==(void *)20);f.cancels++;return 1;}
void *SetupDiGetClassDevsW(const struct sw_guid *a,const uint16_t *b,void *c,uint32_t d) {(void)a;(void)b;(void)c;(void)d;abort();}
int SetupDiEnumDeviceInterfaces(void *a,void *b,const struct sw_guid *c,uint32_t d,struct sw_interface *e) {(void)a;(void)b;(void)c;(void)d;(void)e;abort();}
int SetupDiGetDeviceInterfaceDetailW(void *a,struct sw_interface *b,void *c,uint32_t d,uint32_t *e,void *g) {(void)a;(void)b;(void)c;(void)d;(void)e;(void)g;abort();}
int SetupDiDestroyDeviceInfoList(void *a) {(void)a;abort();}
static int callback_mode;
static int progress(void *context,const struct cp_progress *p) {
    assert(context==&f && p->action>=AC_WRITE && p->action<=AC_ABORTED);f.callback_calls++;
    if(callback_mode==1)return 1;
    if(callback_mode==2 && f.calls)return 1;
    if(callback_mode==3 && f.await_settings)return 1;
    if((callback_mode==4 || callback_mode==5) && f.starts)return callback_mode==5?-1:1;
    if(callback_mode>=6 && f.releases)return callback_mode==7?-1:1;
    return 0;
}
int main(int argc,char **argv) {
    assert(argc==2);const char *name=argv[1];struct cp_state *owner=NULL;
    struct cp_page page={0};struct cp_result result={0};f.clock=0xfffffff0u;
    struct cp_request request={(void *)20,(void *)30,{150,AC_GRAY8,0,0,100,100,3,2,30000,30000,180000},4096,4096,4096};
    f.selected_dpi=150;f.selected_pixel=1;f.bottom=f.right=100;
    if(!strcmp(name,"rgb")) {f.selected_pixel=2;request.config.layout=AC_BRG8;}
    else if(!strcmp(name,"short-get"))f.scenario=SHORT_GET;
    else if(!strcmp(name,"short-set"))f.scenario=SHORT_SET;
    else if(!strcmp(name,"missing-row"))f.scenario=MISSING_ROW;
    else if(!strcmp(name,"pending"))f.scenario=PENDING_FOREVER;
    else if(!strcmp(name,"abort"))f.scenario=DEVICE_ABORT;
    else if(!strcmp(name,"trailing"))f.scenario=TRAILING;
    else if(!strcmp(name,"large-read"))f.scenario=LARGE_READ;
    else if(!strcmp(name,"pixel-budget"))request.pixel_capacity=5;
    else if(!strcmp(name,"wrong-width"))request.config.expected_width=4;
    else if(!strcmp(name,"cancel-before"))callback_mode=1;
    else if(!strcmp(name,"cancel-get"))callback_mode=2;
    else if(!strcmp(name,"cancel-set"))callback_mode=3;
    else if(!strcmp(name,"cancel-start"))callback_mode=4;
    else if(!strcmp(name,"callback-error"))callback_mode=5;
    else if(!strcmp(name,"late-cancel"))callback_mode=6;
    else if(!strcmp(name,"late-error"))callback_mode=7;
    else if(!strcmp(name,"reset-before-write"))f.scenario=RESET_GET;
    else if(!strncmp(name,"alloc-",6))f.fail_alloc=(unsigned)(name[6]-'0');
    else if(!strncmp(name,"free-",5))f.fail_free=(unsigned)(name[5]-'0');
    else assert(!strcmp(name,"gray") || !strcmp(name,"invalid") || !strcmp(name,"repeat"));
    if(!strcmp(name,"repeat")) {
        f.reservation_refs=1;
        assert(cp_acquire(&owner,&request,&page,&result,progress,&f)==CP_BUSY);
        assert(!owner && !page.data && !f.live && !f.calls && f.reservation_refs==1);
        f.reservation_refs=0;
    }
    if(!strcmp(name,"invalid")) {
        request.frame_capacity=99;assert(cp_acquire(&owner,&request,&page,&result,NULL,NULL)==CP_ARGUMENT && !owner && !f.alloc_attempts);
        request.frame_capacity=4096;request.config.dpi=0;assert(cp_acquire(&owner,&request,&page,&result,NULL,NULL)==CP_ARGUMENT && !owner && !f.calls && !f.live);
    } else for(unsigned repeat=0;repeat<(!strcmp(name,"repeat")?2u:1u);repeat++) {
        int answer=cp_acquire(&owner,&request,&page,&result,progress,&f);
        if(f.fail_alloc)assert(answer==CP_NOMEM && !owner && !f.live && !f.calls);
        else if(callback_mode>=1 && callback_mode<=4)assert(answer==CP_CANCELLED && !owner && !f.live && !page.data && !result.ownership && !result.job_possible);
        else if(callback_mode==5 || callback_mode==7 || f.scenario==DEVICE_ABORT || f.scenario==RESET_GET)assert(answer==CP_FAILED && !owner && !f.live && !result.ownership && !result.job_possible);
        else if(f.scenario==SHORT_GET || f.scenario==SHORT_SET || f.scenario==MISSING_ROW || f.scenario==PENDING_FOREVER || f.scenario==TRAILING || request.pixel_capacity==5 || request.config.expected_width==4 || f.fail_free==1) {
            assert(answer==CP_UNKNOWN && owner && f.live && !page.data && f.reservation_refs==(f.fail_free?0u:1u));unsigned frees=f.free_attempts,calls=f.calls;
            assert(cp_release(&owner)==CP_UNKNOWN && cp_acquire(&owner,&request,&page,&result,NULL,NULL)==CP_BUSY && f.free_attempts==frees && f.calls==calls);
            if(f.scenario==PENDING_FOREVER)assert(f.cancels==1 && result.pending_io && !f.starts);
            if(f.scenario==SHORT_GET)assert(!result.ownership && !result.job_possible && !f.starts);
        } else {
            assert(answer==CP_OK && owner && page.data && page.width==3 && page.height==2 && !result.ownership && !result.job_possible && f.live==4 && !f.reservation_refs);
            assert(page.bytes==(f.selected_pixel==1?6u:18u) && page.stride==(f.selected_pixel==1?3u:9u) && !memcmp(page.data,f.selected_pixel==1?"abcdef":"abcdefghijklmnopqr",page.bytes));
            unsigned calls=f.calls;assert(cp_acquire(&owner,&request,&page,&result,NULL,NULL)==CP_BUSY && calls==f.calls);
            if(f.fail_free) {assert(cp_release(&owner)==CP_UNKNOWN && owner);unsigned attempts=f.free_attempts;assert(cp_release(&owner)==CP_UNKNOWN && f.free_attempts==attempts);}
            else assert(cp_release(&owner)==CP_OK && !owner && !f.live);
        }
    }
    assert(!f.closes && !f.opens);
    if(callback_mode==1)assert(!f.calls && !f.starts);
    if(callback_mode==2 || callback_mode==3)assert(!f.starts);
    if(callback_mode>=3)assert(f.releases==1);
    if(f.scenario==RESET_GET)assert(!f.calls && !f.starts);
    if(!strcmp(name,"repeat"))assert(f.starts==2 && f.releases==2 && !f.live);
    printf("%s existing-port capture passed; synthetic API only\n",name);return 0;
}
