/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scanner_usb_win32.h"
#include "scanner_win32_api.h"

enum { IDLE=0, ACTIVE=1, COMPLETE=2, ERROR_PENDING=997, ERROR_INCOMPLETE=996,
    ERROR_INSUFFICIENT_BUFFER=122, ERROR_ALREADY_EXISTS=183, ERROR_NO_MORE_ITEMS=259, WAIT_TIMEOUT_VALUE=258 };
static const struct sw_guid scanner_guid={0x6bdd1fc6,0x810f,0x11d0,{0xbe,0xc7,0x08,0,0x2b,0xe2,0x09,0x2f}};
struct sw_context {
    void *heap,*file,*event,*reservation;
    struct sw_overlapped operation;
    struct sw_result result;
    uint32_t state,tainted,closing,thread,scratch_count,cancel_called,borrowed;
    unsigned char buffer[SW_MAX_TRANSFER];
};
static void zero(void *p,size_t n) { unsigned char *b=p; for(size_t i=0;i<n;i++)b[i]=0; }
static void copy(void *d,const void *s,size_t n) { unsigned char *a=d;const unsigned char *b=s;for(size_t i=0;i<n;i++)a[i]=b[i]; }
static int output(struct sw_result *r,const struct sw_result *s) { if(r)*r=*s;return (int)s->code; }
static int simple(struct sw_result *r,uint32_t code,uint32_t error) {
    struct sw_result value={0};value.code=code;value.error=error;return output(r,&value);
}
static unsigned lower(unsigned c) {return c>='A' && c<='Z'?c+('a'-'A'):c;}
static int prefix(const uint16_t *p,const char *s) {for(;*s;s++,p++)if(lower(*p)!=(unsigned char)*s)return 0;return 1;}
static int path_valid(const struct sw_path *p) {
    static const char begin[]="\\\\?\\usb#vid_03f0&pid_042a&mi_02#";
    static const char end[]="#{6bdd1fc6-810f-11d0-bec7-08002be2092f}";
    if(!p || !prefix(p->text,begin))return 0;
    uint32_t i=(uint32_t)sizeof(begin)-1,first=i;
    for(;i<SW_PATH_UNITS-sizeof(end);i++) {
        unsigned c=p->text[i];
        if(c=='#')break;
        if(c<33 || c>126 || c=='\\' || c=='/')return 0;
    }
    return i>first && i<SW_PATH_UNITS-sizeof(end) && prefix(p->text+i,end) && p->text[i+sizeof(end)-1]==0;
}
int sw_find_path(uint32_t wanted,struct sw_path *out,struct sw_result *r) {
    if(!out || wanted>=256)return simple(r,SW_BADARG,0);
    zero(out,sizeof(*out));
    void *set=SetupDiGetClassDevsW(&scanner_guid,NULL,NULL,0x12);
    if(!set || set==(void *)(intptr_t)-1)return simple(r,SW_FAILED,GetLastError());
    struct detail_buffer {uint32_t size;uint16_t text[SW_PATH_UNITS];};
    void *heap=GetProcessHeap();
    struct detail_buffer *detail=heap?HeapAlloc(heap,8,sizeof(*detail)):NULL;
    if(!detail) { (void)SetupDiDestroyDeviceInfoList(set);return simple(r,SW_FAILED,8); }
    uint32_t matches=0,error=0,code=SW_LIMIT;
    for(uint32_t i=0;i<256;i++) {
        struct sw_interface item;zero(&item,sizeof(item));item.size=sizeof(item);
        if(!SetupDiEnumDeviceInterfaces(set,NULL,&scanner_guid,i,&item)) {
            error=GetLastError();code=error==ERROR_NO_MORE_ITEMS?SW_NOT_FOUND:SW_FAILED;break;
        }
        uint32_t needed=0;
        int queried=SetupDiGetDeviceInterfaceDetailW(set,&item,NULL,0,&needed,NULL);
        uint32_t query_error=GetLastError();
        if(queried || query_error!=ERROR_INSUFFICIENT_BUFFER || needed<6 || needed>4+2*SW_PATH_UNITS || (needed&1)) {
            code=SW_FAILED;error=query_error;break;
        }
        zero(detail,sizeof(*detail));detail->size=sizeof(void *)==4?6:8;
        if(!SetupDiGetDeviceInterfaceDetailW(set,&item,detail,needed,&needed,NULL)) {
            code=SW_FAILED;error=GetLastError();break;
        }
        if(needed<6 || needed>sizeof(*detail) || (needed&1)) {code=SW_FAILED;error=0;break;}
        /* A terminator must occur inside the returned extent, not just in the
         * zero-initialized remainder of our local buffer. */
        uint32_t n=0,units=(needed-4)/2;
        while(n<units && detail->text[n])n++;
        if(n==units) {code=SW_FAILED;error=0;break;}
        copy(out->text,detail->text,sizeof(*out));
        if(path_valid(out) && matches++==wanted) {code=SW_OK;break;}
    }
    if(!HeapFree(heap,0,detail)) {code=SW_FAILED;error=GetLastError();}
    if(!SetupDiDestroyDeviceInfoList(set)) {code=SW_FAILED;error=GetLastError();}
    if(code!=SW_OK)zero(out,sizeof(*out));
    return simple(r,code,error);
}
/* The STI port may be an alias while TWAIN opens a SetupAPI interface path.
 * Use object creation as a model-wide reservation across sessions and threads.
 * The object exists while the owning context has its handle, even if another
 * thread in the same process attempts a scan. No mutex wait or recursion. */
static int reserve(struct sw_context **owner,struct sw_result *r) {
    static const uint16_t name[]=u"Global\\M1136-Independent-USBSCAN-Reservation-v1";
    static const uint16_t acl[]=u"D:P(A;;GA;;;SY)(A;;GA;;;BA)(A;;0x00100000;;;LS)(A;;0x00100000;;;AU)";
    struct sw_context *s=*owner;
    struct sw_security_attributes attributes={sizeof(attributes),NULL,0};
    uint32_t code=SW_FAILED,error;
    if(!ConvertStringSecurityDescriptorToSecurityDescriptorW(acl,1,&attributes.descriptor,NULL))
        error=GetLastError();
    else {
        SetLastError(0);
        s->reservation=CreateMutexExW(&attributes,name,0,0x00100000);
        error=GetLastError();
        if(s->reservation)code=error==ERROR_ALREADY_EXISTS?SW_BUSY:SW_OK;
        if(LocalFree(attributes.descriptor)) {code=SW_FAILED;error=GetLastError();}
    }
    if(code!=SW_OK) {
        int cleanup=sw_close(owner,r);
        if(cleanup!=SW_OK)return cleanup;
    }
    return simple(r,code,code==SW_OK?0:error);
}
int sw_open(const struct sw_path *path,struct sw_context **out,struct sw_result *r) {
    if(!out || *out || !path_valid(path))return simple(r,SW_BADARG,0);
    void *heap=GetProcessHeap();
    if(!heap)return simple(r,SW_FAILED,GetLastError());
    struct sw_context *s=HeapAlloc(heap,8,sizeof(*s));
    if(!s)return simple(r,SW_FAILED,8);
    s->heap=heap;
    s->event=CreateEventW(NULL,1,0,NULL);
    if(!s->event) {
        uint32_t error=GetLastError();
        if(!HeapFree(heap,0,s)) {s->closing=1;*out=s;}
        return simple(r,SW_FAILED,error);
    }
    s->file=CreateFileW(path->text,0xc0000000,1,NULL,3,0x40000000,NULL);
    if(!s->file || s->file==(void *)(intptr_t)-1) {
        uint32_t error=GetLastError();s->file=NULL;
        if(!CloseHandle(s->event)) {s->closing=1;*out=s;return simple(r,SW_FAILED,error);}
        s->event=NULL;
        if(!HeapFree(heap,0,s)) {s->closing=1;*out=s;}
        return simple(r,SW_FAILED,error);
    }
    *out=s;return reserve(out,r);
}
int sw_borrow(void *file,void *event,struct sw_context **out,struct sw_result *r) {
    if(!file || file==(void *)(intptr_t)-1 || !event || event==(void *)(intptr_t)-1 || file==event || !out || *out)return simple(r,SW_BADARG,0);
    void *heap=GetProcessHeap();if(!heap)return simple(r,SW_FAILED,GetLastError());
    struct sw_context *s=HeapAlloc(heap,8,sizeof(*s));if(!s)return simple(r,SW_FAILED,8);
    s->heap=heap;s->file=file;s->event=event;s->borrowed=1;*out=s;return reserve(out,r);
}
static int complete(struct sw_context *s,int success,uint32_t error,uint32_t count) {
    s->result.pending=0;s->state=COMPLETE;s->result.error=error;
    s->result.actual_known=success!=0;s->result.actual=success?count:0;
    uint32_t limit=s->result.kind==SW_TIMEOUTS?0:s->result.requested;
    if(success && count>limit) {s->result.actual_known=0;s->result.actual=0;success=0;}
    s->result.code=success?SW_OK:SW_FAILED;
    if(success && s->result.kind==SW_WRITE && count!=s->result.requested)s->result.code=SW_SHORT;
    if(s->result.code!=SW_OK)s->tainted=1;
    return (int)s->result.code;
}
static void query_completion(struct sw_context *s) {
    uint32_t count=0;
    int ok=GetOverlappedResult(s->file,&s->operation,&count,0);
    uint32_t error=ok?0:GetLastError();
    if(!ok && (error==ERROR_INCOMPLETE || error==ERROR_PENDING || error==6 || error==87)) {
        /* Invalid handle/parameter cannot establish completion. Keep the owned
         * request alive; the caller may observe again, never resubmit it. */
        s->result.code=SW_PENDING;s->result.error=error;return;
    }
    complete(s,ok,error,count);
}
static int prepare(struct sw_context *s,uint32_t kind,uint32_t size,struct sw_result *r) {
    if(!s || s->closing)return simple(r,SW_BADARG,0);
    if(s->state!=IDLE)return simple(r,SW_BUSY,0);
    if(s->tainted)return simple(r,SW_TAINTED,0);
    zero(&s->result,sizeof(s->result));s->result.kind=kind;s->result.requested=size;
    zero(&s->operation,sizeof(s->operation));s->operation.event=s->event;s->scratch_count=0;s->cancel_called=0;
    if(!ResetEvent(s->event)) {
        s->state=COMPLETE;s->result.code=SW_FAILED;s->result.error=GetLastError();s->result.actual_known=1;
        return output(r,&s->result);
    }
    s->thread=GetCurrentThreadId();s->state=ACTIVE;s->result.pending=1;s->result.code=SW_PENDING;return SW_OK;
}
static int submitted(struct sw_context *s,int ok,struct sw_result *r) {
    uint32_t error=ok?0:GetLastError();s->result.submitted=1;
    if(ok)query_completion(s);
    else if(error!=ERROR_PENDING)complete(s,0,error,0);
    return output(r,&s->result);
}
int sw_start(struct sw_context *s,uint32_t kind,const void *data,uint32_t size,struct sw_result *r) {
    if((kind!=SW_READ && kind!=SW_WRITE) || !size || size>SW_MAX_TRANSFER ||
       (kind==SW_READ?data!=NULL:data==NULL))return simple(r,SW_BADARG,0);
    int code=prepare(s,kind,size,r);if(code!=SW_OK)return code;
    if(kind==SW_WRITE)copy(s->buffer,data,size);
    int ok=kind==SW_READ?ReadFile(s->file,s->buffer,size,&s->scratch_count,&s->operation):
        WriteFile(s->file,s->buffer,size,&s->scratch_count,&s->operation);
    return submitted(s,ok,r);
}
int sw_set_timeouts(struct sw_context *s,uint32_t rd,uint32_t wr,uint32_t ev,struct sw_result *r) {
    if(rd>214 || wr>214 || ev>214)return simple(r,SW_BADARG,0);
    int code=prepare(s,SW_TIMEOUTS,12,r);if(code!=SW_OK)return code;
    uint32_t values[3]={rd,wr,ev};copy(s->buffer,values,12);
    return submitted(s,DeviceIoControl(s->file,0x8000202cu,s->buffer,12,NULL,0,&s->scratch_count,&s->operation),r);
}
int sw_poll(struct sw_context *s,uint32_t ms,struct sw_result *r) {
    if(!s || s->closing || ms>SW_MAX_WAIT_MS)return simple(r,SW_BADARG,0);
    if(s->state==COMPLETE)return output(r,&s->result);
    if(s->state!=ACTIVE)return simple(r,SW_BADARG,0);
    uint32_t wait=WaitForSingleObject(s->event,ms);
    s->result.wait_result=wait;s->result.wait_error=wait==0xffffffffu?GetLastError():0;
    if(wait==0)query_completion(s);
    /* Timeout/failed wait is an observation result, never request completion. */
    return output(r,&s->result);
}
int sw_cancel(struct sw_context *s,struct sw_result *r) {
    if(!s || s->closing || s->state!=ACTIVE)return simple(r,SW_BADARG,0);
    if(GetCurrentThreadId()!=s->thread)return simple(r,SW_WRONG_THREAD,0);
    if(!s->cancel_called) {
        s->cancel_called=1;
        int ok=CancelIo(s->file);s->result.cancel_requested=ok!=0;s->result.cancel_error=ok?0:GetLastError();
    }
    return output(r,&s->result);
}
int sw_copy_read(struct sw_context *s,void *out,uint32_t cap,uint32_t *copied) {
    if(!s || s->closing || !out || !copied)return SW_BADARG;
    if(s->state!=COMPLETE || s->result.kind!=SW_READ || s->result.code!=SW_OK || !s->result.actual_known)return SW_BUSY;
    if(cap<s->result.actual)return SW_BADARG;
    copy(out,s->buffer,s->result.actual);*copied=s->result.actual;return SW_OK;
}
int sw_acknowledge(struct sw_context *s) {
    if(!s || s->closing)return SW_BADARG;
    if(s->state!=COMPLETE)return SW_BUSY;
    s->state=IDLE;return SW_OK;
}
int sw_close(struct sw_context **owner,struct sw_result *r) {
    if(!owner || !*owner)return simple(r,SW_BADARG,0);
    struct sw_context *s=*owner;
    if(s->closing)return simple(r,SW_TAINTED,0);
    if(s->state==ACTIVE)return simple(r,SW_BUSY,0);
    s->closing=1;
    if(!s->borrowed && s->file && !CloseHandle(s->file))return simple(r,SW_FAILED,GetLastError());
    s->file=NULL;
    if(!s->borrowed && s->event && !CloseHandle(s->event))return simple(r,SW_FAILED,GetLastError());
    s->event=NULL;
    if(s->reservation && !CloseHandle(s->reservation))return simple(r,SW_FAILED,GetLastError());
    s->reservation=NULL;
    void *heap=s->heap;
    if(!HeapFree(heap,0,s))return simple(r,SW_FAILED,GetLastError());
    *owner=NULL;return simple(r,SW_OK,0);
}
