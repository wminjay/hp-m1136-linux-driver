/* SPDX-License-Identifier: GPL-2.0-or-later
 * Executes the actual transport with deterministic Win32 API replacements.
 * No Windows DLL, device handle, or vendor code is loaded.
 */
#include "scanner_usb_win32.h"
#include "scanner_win32_api.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char path_text[]="\\\\?\\usb#vid_03f0&pid_042a&mi_02#test-instance#{6bdd1fc6-810f-11d0-bec7-08002be2092f}";
static struct {
    uint32_t error,thread,wait,completion_error,completion_count,submit_error;
    int submit_ok,complete_ok,reset_ok,cancel_ok,open_ok,event_ok,alloc_ok,heap_free_ok;
    unsigned reservation_refs,allocated,freed,open_calls,closed,read_calls,write_calls,ioctl_calls,queries,waits,cancels,resets;
    unsigned enum_count,enum_error,detail_error,detail_bad_extent,destroy_ok,destroyed,close_fail_at;
    unsigned char *buffer;
    struct sw_overlapped *operation;
    uint32_t *async_count;
    uint32_t length,kind;
    void *allocation;
    uint32_t timeouts[3];
} f;
static void fresh(void) {
    memset(&f,0,sizeof(f));f.thread=41;f.wait=258;f.reset_ok=f.cancel_ok=f.open_ok=f.event_ok=f.alloc_ok=f.heap_free_ok=1;
    f.destroy_ok=1;f.error=f.submit_error=997;f.completion_error=996;
}
static struct sw_path make_path(void) {
    struct sw_path p={0};for(size_t i=0;i<sizeof(path_text);i++)p.text[i]=(unsigned char)path_text[i];return p;
}
void *GetProcessHeap(void) {return (void *)10;}
void *HeapAlloc(void *heap,uint32_t flags,size_t size) {
    assert(heap==(void *)10 && flags==8);if(!f.alloc_ok)return NULL;
    assert(!f.allocation);f.allocation=calloc(1,size);assert(f.allocation);f.allocated++;return f.allocation;
}
int HeapFree(void *heap,uint32_t flags,void *memory) {
    assert(heap==(void *)10 && flags==0 && memory==f.allocation);
    if(!f.heap_free_ok) {f.error=8;return 0;}
    f.freed++;free(memory);f.allocation=NULL;return 1;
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
uint32_t GetCurrentThreadId(void) {return f.thread;}
void *CreateFileW(const uint16_t *p,uint32_t access,uint32_t share,void *security,uint32_t disposition,uint32_t flags,void *template) {
    struct sw_path expected=make_path();assert(!memcmp(p,expected.text,sizeof(path_text)*2));
    assert(access==0xc0000000 && share==1 && !security && disposition==3 && flags==0x40000000 && !template);
    f.open_calls++;return f.open_ok?(void *)20:(void *)(intptr_t)-1;
}
void *CreateEventW(void *security,int manual,int initial,const uint16_t *name) {
    assert(!security && manual==1 && initial==0 && !name);return f.event_ok?(void *)30:NULL;
}
int ResetEvent(void *event) {assert(event==(void *)30);f.resets++;return f.reset_ok;}
int CloseHandle(void *handle) {
    if(handle==(void *)50) {assert(f.reservation_refs);f.reservation_refs--;return 1;}
    assert(handle==(void *)20 || handle==(void *)30);f.closed++;
    if(f.close_fail_at==f.closed) {f.error=6;return 0;}return 1;
}
static int submit(void *file,void *data,uint32_t size,uint32_t *count,struct sw_overlapped *operation,unsigned kind) {
    assert(file==(void *)20 && data && count && operation && operation->event==(void *)30);
    assert(!operation->internal && !operation->internal_high && !operation->offset && !operation->offset_high);
    f.buffer=data;f.length=size;f.operation=operation;f.async_count=count;f.kind=kind;
    /* Deliberately poison the obsolete immediate count output; only the
     * completion API's count may be published to a caller. */
    *count=0xfefefefe;if(!f.submit_ok)f.error=f.submit_error;return f.submit_ok;
}
int ReadFile(void *h,void *b,uint32_t n,uint32_t *c,struct sw_overlapped *o) {f.read_calls++;return submit(h,b,n,c,o,SW_READ);}
int WriteFile(void *h,const void *b,uint32_t n,uint32_t *c,struct sw_overlapped *o) {f.write_calls++;return submit(h,(void *)b,n,c,o,SW_WRITE);}
int DeviceIoControl(void *h,uint32_t code,void *in,uint32_t in_size,void *out,uint32_t out_size,uint32_t *c,struct sw_overlapped *o) {
    assert(code==0x8000202cu && in_size==12 && !out && out_size==0);memcpy(f.timeouts,in,12);f.ioctl_calls++;
    return submit(h,in,in_size,c,o,SW_TIMEOUTS);
}
uint32_t WaitForSingleObject(void *h,uint32_t ms) {assert(h==(void *)30 && ms<=60000);f.waits++;return f.wait;}
int GetOverlappedResult(void *h,struct sw_overlapped *o,uint32_t *count,int wait) {
    assert(h==(void *)20 && o==f.operation && count && wait==0);f.queries++;
    /* Touch retained OVERLAPPED and count storage after submission returned. */
    assert(o->event==(void *)30);*f.async_count=0xedededed;
    *count=f.completion_count;if(!f.complete_ok)f.error=f.completion_error;return f.complete_ok;
}
int CancelIo(void *h) {assert(h==(void *)20);f.cancels++;return f.cancel_ok;}
void *SetupDiGetClassDevsW(const struct sw_guid *guid,const uint16_t *enumerator,void *window,uint32_t flags) {
    assert(guid->a==0x6bdd1fc6 && guid->b==0x810f && guid->c==0x11d0 && guid->d[0]==0xbe && guid->d[7]==0x2f);
    assert(!enumerator && !window && flags==0x12);return (void *)40;
}
int SetupDiEnumDeviceInterfaces(void *set,void *device,const struct sw_guid *guid,uint32_t index,struct sw_interface *data) {
    assert(set==(void *)40 && !device && guid->a==0x6bdd1fc6 && data->size==sizeof(*data));
    data->reserved=index;
    if(index>=f.enum_count) {f.error=f.enum_error?f.enum_error:259;return 0;}return 1;
}
int SetupDiGetDeviceInterfaceDetailW(void *set,struct sw_interface *item,void *detail,uint32_t capacity,uint32_t *required,void *device) {
    assert(set==(void *)40 && item && required && !device);uint32_t size=4+2*sizeof(path_text);*required=size;
    if(!detail) {assert(capacity==0);if(f.detail_bad_extent==1)*required=5;f.error=122;return 0;}
    assert(capacity==size && *(uint32_t *)detail==(sizeof(void *)==4?6u:8u));
    if(f.detail_error) {f.error=31;return 0;}
    uint16_t *text=(void *)((unsigned char *)detail+4);
    for(size_t i=0;i<sizeof(path_text);i++)text[i]=(unsigned char)path_text[i];
    if(f.detail_bad_extent==2)*required=size-2; /* NUL is outside the reported extent. */
    if(item->reserved==0)text[12]='4'; /* Reject another VID instead of opening it. */
    return 1;
}
int SetupDiDestroyDeviceInfoList(void *set) {assert(set==(void *)40);f.destroyed++;if(!f.destroy_ok)f.error=6;return f.destroy_ok;}
static struct sw_context *opened(void) {
    struct sw_context *s=NULL;struct sw_path p=make_path();struct sw_result r;
    assert(sw_open(&p,&s,&r)==SW_OK && s && f.allocated==1);return s;
}
static void closed(struct sw_context **s) {
    struct sw_result r;assert(sw_close(s,&r)==SW_OK && !*s && f.allocated==f.freed && !f.allocation && !f.reservation_refs);
}
static void success(uint32_t n) {f.wait=0;f.complete_ok=1;f.completion_count=n;}
int main(void) {
    unsigned groups=0;struct sw_context *s;struct sw_result r;struct sw_path p;uint32_t n;unsigned char out[40],source[40];
    fresh();f.enum_count=3;assert(sw_find_path(0,&p,&r)==SW_OK && f.destroyed==1 && !f.open_calls);
    struct sw_path expected=make_path();assert(!memcmp(&p,&expected,sizeof(p)));groups++;
    fresh();f.enum_count=1;memset(&p,0x55,sizeof(p));assert(sw_find_path(0,&p,&r)==SW_NOT_FOUND && p.text[0]==0 && f.destroyed==1);
    fresh();f.enum_count=2;f.detail_error=1;assert(sw_find_path(0,&p,&r)==SW_FAILED && f.destroyed==1 && p.text[0]==0);
    fresh();f.enum_count=2;f.detail_bad_extent=1;assert(sw_find_path(0,&p,&r)==SW_FAILED && p.text[0]==0 && f.freed==1);
    fresh();f.enum_count=2;f.detail_bad_extent=2;assert(sw_find_path(0,&p,&r)==SW_FAILED && p.text[0]==0 && f.freed==1);
    fresh();f.enum_count=2;f.destroy_ok=0;assert(sw_find_path(0,&p,&r)==SW_FAILED && p.text[0]==0);groups++;
    fresh();s=NULL;p=make_path();p.text[0]='X';assert(sw_open(&p,&s,&r)==SW_BADARG && !s && !f.allocated);
    p=make_path();p.text[32]='\\';assert(sw_open(&p,&s,&r)==SW_BADARG && !f.allocated);groups++;
    fresh();f.event_ok=0;s=NULL;p=make_path();assert(sw_open(&p,&s,&r)==SW_FAILED && !s && f.freed==1);
    fresh();f.open_ok=0;assert(sw_open(&p,&s,&r)==SW_FAILED && !s && f.freed==1 && f.closed==1);groups++;
    fresh();f.alloc_ok=0;assert(sw_open(&p,&s,&r)==SW_FAILED && !s && !f.allocated && !f.open_calls);
    fresh();f.open_ok=0;f.close_fail_at=1;assert(sw_open(&p,&s,&r)==SW_FAILED && s && !f.freed);
    assert(sw_close(&s,&r)==SW_TAINTED && f.closed==1);free(f.allocation);f.allocation=NULL;s=NULL;

    fresh();f.reservation_refs=1;
    assert(sw_open(&p,&s,&r)==SW_BUSY && r.error==183 && !s && f.reservation_refs==1);
    assert(!r.submitted && !f.read_calls && !f.write_calls && !f.ioctl_calls);
    fresh();s=opened();closed(&s);
    fresh();s=opened();memset(source,0xa5,sizeof(source));
    assert(sw_start(s,SW_WRITE,source,40,&r)==SW_PENDING && r.pending && !r.actual_known && r.submitted);
    assert(f.buffer!=source && !memcmp(f.buffer,source,40));memset(source,0xcc,40);assert(f.buffer[0]==0xa5);
    assert(sw_poll(s,1,&r)==SW_PENDING && r.wait_result==258 && !r.actual_known);
    assert(sw_close(&s,&r)==SW_BUSY && s && !f.closed && f.reservation_refs==1);
    assert(sw_start(s,SW_WRITE,source,40,&r)==SW_BUSY && f.write_calls==1);
    success(40);assert(sw_poll(s,1,&r)==SW_OK && r.actual_known && r.actual==40 && !r.pending);
    assert(sw_poll(s,1,&r)==SW_OK && f.queries==1);assert(sw_acknowledge(s)==SW_OK);closed(&s);groups++;

    fresh();s=opened();assert(sw_start(s,SW_READ,NULL,40,&r)==SW_PENDING);memset(out,0xa5,40);n=91;
    assert(sw_copy_read(s,out,40,&n)==SW_BUSY && n==91 && out[0]==0xa5);
    assert(sw_poll(s,0,&r)==SW_PENDING);memset(f.buffer,0x37,17);success(17);
    assert(sw_poll(s,0,&r)==SW_OK && r.actual==17);assert(sw_copy_read(s,out,16,&n)==SW_BADARG && n==91);
    assert(sw_copy_read(s,out,40,&n)==SW_OK && n==17 && out[16]==0x37 && out[17]==0xa5);
    closed(&s);groups++;

    fresh();s=opened();f.submit_ok=1;success(0);assert(sw_start(s,SW_READ,NULL,40,&r)==SW_OK && r.actual_known && r.actual==0 && f.waits==0);
    assert(sw_copy_read(s,out,40,&n)==SW_OK && n==0);assert(sw_acknowledge(s)==SW_OK);
    success(40);assert(sw_start(s,SW_WRITE,source,40,&r)==SW_OK && r.actual==40);closed(&s);groups++;

    fresh();s=opened();assert(sw_start(s,SW_WRITE,source,40,&r)==SW_PENDING);success(7);
    assert(sw_poll(s,0,&r)==SW_SHORT && r.actual==7 && r.actual_known);assert(sw_acknowledge(s)==SW_OK);
    assert(sw_start(s,SW_WRITE,source,40,&r)==SW_TAINTED && f.write_calls==1);closed(&s);groups++;

    fresh();s=opened();f.submit_error=31;assert(sw_start(s,SW_WRITE,source,40,&r)==SW_FAILED && !r.actual_known && !r.pending && f.waits==0);
    assert(sw_acknowledge(s)==SW_OK);assert(sw_start(s,SW_READ,NULL,1,&r)==SW_TAINTED);closed(&s);groups++;

    fresh();s=opened();assert(sw_start(s,SW_READ,NULL,40,&r)==SW_PENDING);f.thread=42;
    assert(sw_cancel(s,&r)==SW_WRONG_THREAD && f.cancels==0);f.thread=41;
    assert(sw_cancel(s,&r)==SW_PENDING && r.cancel_requested && f.cancels==1 && r.pending);
    assert(sw_cancel(s,&r)==SW_PENDING && f.cancels==1);f.wait=0;f.completion_error=995;f.completion_count=19;
    assert(sw_poll(s,0,&r)==SW_FAILED && r.error==995 && !r.actual_known && r.actual==0 && !r.pending);
    assert(sw_copy_read(s,out,40,&n)==SW_BUSY);closed(&s);groups++;

    fresh();s=opened();assert(sw_start(s,SW_WRITE,source,40,&r)==SW_PENDING);f.cancel_ok=0;f.error=1168;
    assert(sw_cancel(s,&r)==SW_PENDING && !r.cancel_requested && r.cancel_error==1168);
    assert(sw_cancel(s,&r)==SW_PENDING && f.cancels==1);success(40);
    assert(sw_poll(s,0,&r)==SW_OK && r.actual==40 && r.cancel_error==1168);closed(&s);groups++;
    fresh();s=opened();assert(sw_start(s,SW_WRITE,source,40,&r)==SW_PENDING);
    assert(sw_cancel(s,&r)==SW_PENDING && r.cancel_requested);success(40);
    assert(sw_poll(s,0,&r)==SW_OK && r.actual==40 && r.cancel_requested);closed(&s);

    fresh();s=opened();assert(sw_start(s,SW_READ,NULL,40,&r)==SW_PENDING);f.wait=0xffffffffu;f.error=6;
    assert(sw_poll(s,0,&r)==SW_PENDING && r.wait_error==6 && r.pending && !f.queries);
    f.wait=0;f.completion_error=996;assert(sw_poll(s,0,&r)==SW_PENDING && r.pending);
    f.completion_error=6;assert(sw_poll(s,0,&r)==SW_PENDING && r.error==6);assert(sw_close(&s,&r)==SW_BUSY);
    success(1);assert(sw_poll(s,0,&r)==SW_OK);closed(&s);groups++;

    fresh();s=opened();assert(sw_set_timeouts(s,1,20,214,&r)==SW_PENDING && r.kind==SW_TIMEOUTS);
    assert(f.timeouts[0]==1 && f.timeouts[1]==20 && f.timeouts[2]==214 && f.ioctl_calls==1);
    success(0);assert(sw_poll(s,0,&r)==SW_OK && r.actual_known && r.actual==0);
    assert(sw_acknowledge(s)==SW_OK);assert(sw_set_timeouts(s,215,1,1,&r)==SW_BADARG && f.ioctl_calls==1);closed(&s);groups++;

    fresh();s=opened();f.reset_ok=0;f.error=6;assert(sw_start(s,SW_READ,NULL,40,&r)==SW_FAILED && !r.submitted && r.actual_known && !f.read_calls);
    assert(sw_acknowledge(s)==SW_OK);f.reset_ok=1;assert(sw_start(s,SW_READ,NULL,40,&r)==SW_PENDING);
    success(41);assert(sw_poll(s,0,&r)==SW_FAILED && !r.actual_known && !r.pending);closed(&s);groups++;

    fresh();s=opened();f.close_fail_at=1;assert(sw_close(&s,&r)==SW_FAILED && s && !f.freed);
    assert(sw_close(&s,&r)==SW_TAINTED && f.closed==1 && !f.freed);
    /* The synthetic host knows there is no OS request/handle. Release only its
     * fake heap externally; production has no such recovery shortcut. */
    free(f.allocation);f.allocation=NULL;groups++;

    fresh();s=opened();assert(sw_start(s,SW_READ,NULL,0,&r)==SW_BADARG && !f.read_calls);
    assert(sw_start(s,SW_READ,NULL,SW_MAX_TRANSFER+1u,&r)==SW_BADARG && !f.read_calls);
    assert(sw_start(s,SW_WRITE,NULL,40,&r)==SW_BADARG && !f.write_calls);
    assert(sw_poll(s,0,&r)==SW_BADARG);assert(sw_acknowledge(s)==SW_BUSY);closed(&s);groups++;
    assert(groups==16);printf("%u Win32 scanner groups passed; synthetic API only\n",groups);return 0;
}
