/* SPDX-License-Identifier: GPL-2.0-or-later.
 * Finite in-memory SCAN peer. Implements no OS device/network/SetupAPI calls.
 * Production acquisition and protocol code issue every command and parse
 * generated BRG/Gray frames. Not evidence of a real scanner response.
 */
#include "test_twain_native_pipeline.h"
#include "scanner_usb_win32.h"
#include "scanner_acquire.h"
SW_IMPORT int SW_CALL InitializeCriticalSectionAndSpinCount(void *,uint32_t);
SW_IMPORT void SW_CALL EnterCriticalSection(void *);
SW_IMPORT void SW_CALL LeaveCriticalSection(void *);
SW_IMPORT void SW_CALL DeleteCriticalSection(void *);
SW_IMPORT uint32_t SW_CALL GetTickCount(void);
SW_IMPORT void SW_CALL Sleep(uint32_t);
static uintptr_t guard[6];
static unsigned guard_live;
static struct pipeline_wire_stats stats;
struct sw_context {
    unsigned open,done,pending,kind,requested,size,phase,stream_step,page,row,pages,delay,delayed;
    uint32_t until;
    int reply;
    unsigned char settings[100],data[16384];
};
static struct sw_context wire;
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static void copy(void *d,const void *s,size_t n) {unsigned char *a=d;const unsigned char *b=s;for(size_t i=0;i<n;i++)a[i]=b[i];}
static uint32_t word(const unsigned char *p) {return (uint32_t)p[0]<<24|(uint32_t)p[1]<<16|(uint32_t)p[2]<<8|p[3];}
static void put(unsigned char *p,uint32_t n) {p[0]=(unsigned char)(n>>24);p[1]=(unsigned char)(n>>16);p[2]=(unsigned char)(n>>8);p[3]=(unsigned char)n;}
static void count(uint32_t *n) {EnterCriticalSection(guard);(*n)++;LeaveCriticalSection(guard);}
static int failed(struct sw_result *r) {
    if(guard_live)count(&stats.violations);
    if(r)*r=(struct sw_result){.code=SW_FAILED};return SW_FAILED;
}
static int worker(void) {
    uint32_t id=GetCurrentThreadId();int ok;
    if(!guard_live)return 0;
    EnterCriticalSection(guard);
    if(!stats.worker_thread)stats.worker_thread=id;
    ok=id!=stats.owner_thread && id==stats.worker_thread;
    LeaveCriticalSection(guard);return ok;
}
uint32_t pipeline_wire_prepare(uint32_t pages,uint32_t delay) {
    if(!pages || pages>3 || delay>2000 || wire.open || wire.pending || wire.done)return 1;
    if(!guard_live) {if(!InitializeCriticalSectionAndSpinCount(guard,0))return 2;guard_live=1;}
    zero(&stats,sizeof(stats));zero(&wire,sizeof(wire));
    stats.owner_thread=GetCurrentThreadId();wire.pages=pages;wire.delay=delay;wire.reply=-1;return 0;
}
void pipeline_wire_observe(struct pipeline_wire_stats *out) {
    if(!guard_live) {*out=(struct pipeline_wire_stats){0};return;}
    EnterCriticalSection(guard);*out=stats;LeaveCriticalSection(guard);
}
uint32_t pipeline_wire_retire(void) {
    if(!guard_live || wire.open || wire.pending || wire.done)return 1;
    DeleteCriticalSection(guard);guard_live=0;return 0;
}
int sw_find_path(uint32_t index,struct sw_path *p,struct sw_result *r) {
    if(!worker() || !p || !r || index>1)return failed(r);
    *r=(struct sw_result){.code=index?SW_NOT_FOUND:SW_OK};
    if(!index) {*p=(struct sw_path){0};p->text[0]='!';}return (int)r->code;
}
int sw_open(const struct sw_path *p,struct sw_context **out,struct sw_result *r) {
    if(!worker() || !p || p->text[0]!='!' || !out || *out || wire.open)return failed(r);
    wire.open=1;*out=&wire;count(&stats.opens);
    EnterCriticalSection(guard);stats.live=1;LeaveCriticalSection(guard);
    *r=(struct sw_result){.code=SW_OK};return SW_OK;
}
static unsigned frame(unsigned op,unsigned size) {
    zero(wire.data,32+size);put(wire.data,AC_MAGIC);put(wire.data+4,op);put(wire.data+20,size);
    wire.size=32+size;count(&stats.frames);return op;
}
static int generate(void) {
    if(wire.reply>=0) {
        unsigned op=(unsigned)wire.reply;wire.reply=-1;frame(op,op==6?100:0);
        if(op==6) {put(wire.data+32+12,300);put(wire.data+32+88,1169);put(wire.data+32+92,850);}
        return 1;
    }
    if(wire.phase!=5)return 0;
    switch(wire.stream_step) {
    case 0:frame(9,100);copy(wire.data+32,wire.settings,100);wire.stream_step=1;break;
    case 1:frame(10,0);wire.stream_step=2;break;
    case 2:frame(11,0);wire.row=0;wire.stream_step=3;break;
    case 3: {
        unsigned color=word(wire.settings+60)==10,components=color?3:1;
        unsigned rows=10,stride=304,size=24+rows*stride*components;
        frame(5,size);unsigned char *p=wire.data+32;
        put(p,color?10:6);put(p+12,1);put(p+16,300);put(p+20,stride);
        /* Each scan line contains B, R, G planes, including two padding bytes. */
        for(unsigned y=0;y<rows;y++)for(unsigned plane=0;plane<components;plane++)for(unsigned x=0;x<300;x++)
            p[24+y*stride*components+plane*stride+x]=lab_component(wire.page,x,wire.row+y,color?(plane==0?2:plane-1):0,color);
        wire.row+=rows;if(wire.row==300)wire.stream_step=4;
        if(wire.delay && !wire.delayed) {wire.delayed=1;wire.until=GetTickCount()+wire.delay;}
        break;
    }
    case 4:frame(14,0);wire.page++;count(&stats.pages);wire.stream_step=wire.page<wire.pages?2:5;break;
    case 5:frame(13,0);wire.stream_step=6;break;
    case 6:frame(12,0);wire.stream_step=7;break;
    default:return 0;
    }
    return 1;
}
static int result(struct sw_result *r,int pending) {
    *r=(struct sw_result){.code=pending?SW_PENDING:SW_OK,.kind=wire.kind,.requested=wire.requested,
        .actual=pending?0:wire.kind==SW_READ?wire.size:wire.requested,.actual_known=!pending,
        .submitted=1,.pending=(uint32_t)pending};return (int)r->code;
}
int sw_start(struct sw_context *c,uint32_t kind,const void *bytes,uint32_t length,struct sw_result *r) {
    if(!worker() || c!=&wire || !wire.open || wire.done || wire.pending || !r)return failed(r);
    wire.kind=kind;wire.requested=length;
    if(kind==SW_WRITE) {
        const unsigned char *p=bytes;if(!p)return failed(r);
        count(&stats.writes);
        if(wire.phase==3) {
#ifdef M1136_ONE_PAGE_PROBE_FIXTURE
            const uint32_t fixture_dpi=150;
#else
            const uint32_t fixture_dpi=300;
#endif
            if(length!=100 || word(p+12)!=fixture_dpi || (word(p+60)!=6 && word(p+60)!=10))return failed(r);
            copy(wire.settings,p,100);wire.reply=7;wire.phase=4;
        } else {
            if(length!=32 || word(p)!=AC_MAGIC)return failed(r);
            unsigned op=word(p+4),wanted=wire.phase==0?6:wire.phase==1?0:wire.phase==2?7:wire.phase==4?2:1;
            if(op==3 && wire.phase==5) {count(&stats.cancels);wire.phase=6;wire.reply=3;}
            else {
                if(op!=wanted || (op==1 && wire.phase!=6 && wire.stream_step!=7))return failed(r);
                if(op==7) {if(word(p+20)!=100)return failed(r);wire.phase=3;}
                else {wire.reply=(int)op;wire.phase=op==6?1:op==0?2:op==2?5:7;}
            }
        }
        wire.done=1;return result(r,0);
    }
    if(kind!=SW_READ || bytes || length<sizeof(wire.data) || !generate())return failed(r);
    count(&stats.reads);wire.pending=1;return result(r,1);
}
int sw_poll(struct sw_context *c,uint32_t ms,struct sw_result *r) {
    if(!worker() || c!=&wire || !wire.pending || ms>100 || !r)return failed(r);
    count(&stats.pending_polls);Sleep(ms?1:0);
    if(wire.until && (int32_t)(GetTickCount()-wire.until)<0)return result(r,1);
    wire.until=0;wire.pending=0;wire.done=1;return result(r,0);
}
int sw_copy_read(struct sw_context *c,void *out,uint32_t capacity,uint32_t *size) {
    if(!worker() || c!=&wire || !wire.done || wire.kind!=SW_READ || !out || !size || capacity<wire.size)return failed(NULL);
    copy(out,wire.data,wire.size);*size=wire.size;return SW_OK;
}
int sw_acknowledge(struct sw_context *c) {
    if(!worker() || c!=&wire || !wire.done || wire.pending)return failed(NULL);
    wire.done=0;return SW_OK;
}
int sw_close(struct sw_context **c,struct sw_result *r) {
    if(!worker() || !c || *c!=&wire || !wire.open || wire.pending || wire.done)return failed(r);
    wire.open=0;*c=NULL;count(&stats.closes);
    EnterCriticalSection(guard);stats.live=0;LeaveCriticalSection(guard);
    *r=(struct sw_result){.code=SW_OK};return SW_OK;
}
int sw_borrow(void *a,void *b,struct sw_context **c,struct sw_result *r) {(void)a;(void)b;(void)c;return failed(r);}
int sw_set_timeouts(struct sw_context *c,uint32_t a,uint32_t b,uint32_t d,struct sw_result *r) {(void)c;(void)a;(void)b;(void)d;return failed(r);}
int sw_cancel(struct sw_context *c,struct sw_result *r) {(void)c;return failed(r);}
