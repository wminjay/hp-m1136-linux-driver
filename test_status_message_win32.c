/* SPDX-License-Identifier: GPL-2.0-or-later. Real pthreads, model pipe APIs. */
#define _POSIX_C_SOURCE 200809L
#include "status_message_win32.h"
#include <assert.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
struct event {unsigned type,signaled,closed;pthread_mutex_t mutex;};
struct pipe {
  unsigned type,direction,closed,complete;
  struct lmi_overlapped *io;void *buffer;uint32_t requested,actual,result;
  pthread_t issuer;
};
static struct {
  struct nsm_client client;
  struct pipe pipes[2];struct event *events[8];unsigned event_n;
  unsigned allocs,frees,waits,opens,modes,closes,cancel_ex;
  _Atomic unsigned reads,writes,calls,thread_ids,cancels,observations;
  unsigned alloc_fail,event_fail,wait_fail,open_fail,mode_fail,close_fail,free_fail;
  unsigned async_read,async_write,write_short,read_over,write_over,read_zero,
      read_error,write_error,wait_multiple_fail,reset_fail,set_fail,
      cancel_missing,callback_fail,callback_request,callback_stop,reentry;
  _Atomic unsigned hang_read,hang_write,cancel_hang,observe_error;
  unsigned char source[NSM_PAYLOAD_LIMIT+256],output[20],captured[NSM_PAYLOAD_LIMIT];
  size_t source_n;
  struct {uint32_t at,n,used;} messages[16];unsigned message_n,message_at;
  struct nsm_message seen;
} f;
static _Thread_local uint32_t last_error,thread_id;
static const uint16_t input_name[]={'i','n','p','u','t',0},output_name[]={'o','u','t','p','u','t',0};
uint32_t GetLastError(void) {return last_error;}
void SetLastError(uint32_t value) {last_error=value;}
uint32_t GetCurrentThreadId(void) {if(!thread_id)thread_id=++f.thread_ids;return thread_id;}
static void pause_ms(unsigned n) {struct timespec t={n/1000,(long)(n%1000)*1000000};nanosleep(&t,NULL);}
static uint64_t tick(void) {struct timespec t;assert(!clock_gettime(CLOCK_MONOTONIC,&t));return (uint64_t)t.tv_sec*1000+(uint32_t)t.tv_nsec/1000000;}
void *LocalAlloc(uint32_t flags,size_t n) {assert(flags==0x40&&n==NSM_PAYLOAD_LIMIT);if(++f.allocs==f.alloc_fail) {last_error=8;return NULL;}return calloc(1,n);}
void *LocalFree(void *p) {assert(p);if(++f.frees==f.free_fail) {last_error=6;return p;}free(p);return NULL;}
void *CreateEventW(void *security,int manual,int initial,const uint16_t *name) {
  assert(!security&&manual&&!initial&&!name);unsigned call=f.event_n+1;
  if(call==f.event_fail) {last_error=8;return NULL;}
  struct event *e=calloc(1,sizeof(*e));assert(e&&f.event_n<8&&!pthread_mutex_init(&e->mutex,NULL));
  e->type=1;f.events[f.event_n++]=e;return e;
}
int SetEvent(void *handle) {struct event *e=handle;assert(e&&e->type==1&&!e->closed);if(f.set_fail) {last_error=6;return 0;}assert(!pthread_mutex_lock(&e->mutex));e->signaled=1;assert(!pthread_mutex_unlock(&e->mutex));return 1;}
int ResetEvent(void *handle) {struct event *e=handle;assert(e&&e->type==1&&!e->closed);if(f.reset_fail) {last_error=6;return 0;}assert(!pthread_mutex_lock(&e->mutex));e->signaled=0;assert(!pthread_mutex_unlock(&e->mutex));return 1;}
uint32_t WaitForSingleObject(void *handle,uint32_t ms) {
  struct event *e=handle;assert(e&&e->type==1&&!e->closed);uint64_t start=tick();
  for(;;) {assert(!pthread_mutex_lock(&e->mutex));unsigned signaled=e->signaled;assert(!pthread_mutex_unlock(&e->mutex));if(signaled)return 0;if(!ms||tick()-start>=ms)return 258;pause_ms(1);}
}
int CloseHandle(void *handle) {
  unsigned *type=handle;assert(type);
  if(++f.closes==f.close_fail) {last_error=6;return 0;}
  if(*type==1) {struct event *e=handle;assert(!e->closed);e->closed=1;}
  else {struct pipe *p=handle;assert(*type==2&&!p->closed&&(!p->io||p->complete));p->closed=1;}
  return 1;
}
static int path_is(const uint16_t *path,const char *text) {while(*text)if(*path++!=(unsigned char)*text++)return 0;return !*path;}
int WaitNamedPipeW(const uint16_t *path,uint32_t ms) {assert(ms==100&&path);if(++f.waits==f.wait_fail) {last_error=231;return 0;}return 1;}
void *CreateFileW(const uint16_t *path,uint32_t access,uint32_t share,void *security,uint32_t disposition,uint32_t flags,void *template) {
  assert(!share&&!security&&disposition==3&&flags==0x40000000u&&!template);
  if(++f.opens==f.open_fail) {last_error=5;return (void *)(intptr_t)-1;}
  unsigned direction=access==0x40000000u;assert(access==(direction?0x40000000u:0x80000100u));
  assert(path_is(path,direction?"\\\\.\\pipe\\output":"\\\\.\\pipe\\input"));
  struct pipe *p=&f.pipes[direction];p->type=2;p->direction=direction;return p;
}
int SetNamedPipeHandleState(void *handle,uint32_t *mode,uint32_t *max,uint32_t *timeout) {
  assert(handle==&f.pipes[0]&&mode&&*mode==2&&!max&&!timeout);f.modes++;
  if(f.mode_fail) {last_error=87;return 0;}return 1;
}
static void add_message(const void *data,uint32_t n) {
  assert(f.message_n<16&&f.source_n+n<=sizeof(f.source));
  unsigned i=f.message_n++;f.messages[i].at=(uint32_t)f.source_n;f.messages[i].n=n;
  if(n)memcpy(f.source+f.source_n,data,n);
  f.source_n+=n;
}
static void add_frame(uint32_t printer,uint32_t cat,uint32_t code,const void *data,uint32_t n) {
  unsigned char header[20];assert(nsm_header(header,cat,code,printer,n));add_message(header,20);if(n)add_message(data,n);
}
static void complete(struct pipe *p) {
  assert(p->io&&!p->complete);
  p->actual=0;p->result=0;
  if(p->direction) {
    if(f.write_error)p->result=f.write_error;
    else {p->actual=f.write_short?19:20;memcpy(f.output,p->buffer,p->actual);if(f.write_over)p->actual=p->requested+1;}
  } else if(f.read_error)p->result=f.read_error;
  else if(f.read_zero)p->actual=0;
  else if(f.message_at==f.message_n)p->result=109;
  else {
    unsigned i=f.message_at;uint32_t left=f.messages[i].n-f.messages[i].used;
    p->actual=p->requested<left?p->requested:left;
    memcpy(p->buffer,f.source+f.messages[i].at+f.messages[i].used,p->actual);
    f.messages[i].used+=p->actual;
    if(p->actual<left)p->result=234;else f.message_at++;
    if(f.read_over)p->actual=p->requested+1;
  }
  p->complete=1;assert(SetEvent(p->io->event));
}
static int begin(struct pipe *p,void *data,uint32_t n,uint32_t *unreliable,void *overlapped) {
  assert(p&&p->type==2&&!p->closed&&n&&n<=4096&&unreliable&&overlapped&&(!p->io||p->complete));
  p->io=overlapped;p->buffer=data;p->requested=n;p->complete=0;p->issuer=pthread_self();*unreliable=0xdeadbeef;
  if(p->direction?f.async_write||f.hang_write:f.async_read||f.hang_read) {last_error=997;return 0;}
  complete(p);if(p->result) {last_error=p->result;return 0;}return 1;
}
int ReadFile(void *handle,void *data,uint32_t n,uint32_t *actual,void *overlapped) {assert(handle==&f.pipes[0]);f.reads++;return begin(handle,data,n,actual,overlapped);}
int WriteFile(void *handle,const void *data,uint32_t n,uint32_t *actual,void *overlapped) {assert(handle==&f.pipes[1]&&n==20);f.writes++;return begin(handle,(void *)data,n,actual,overlapped);}
int GetOverlappedResult(void *handle,struct lmi_overlapped *overlapped,uint32_t *actual,int wait) {
  struct pipe *p=handle;assert(p&&p->io==overlapped&&actual&&!wait);f.observations++;
  if(f.observe_error) {last_error=f.observe_error;return 0;}
  if(!p->complete) {last_error=996;return 0;}
  *actual=p->actual;if(p->result) {last_error=p->result;return 0;}return 1;
}
uint32_t WaitForMultipleObjects(uint32_t n,void *const *handles,int all,uint32_t ms) {
  assert(n==2&&!all&&handles[0]==f.client.stop);uint64_t start=tick();
  if(f.wait_multiple_fail) {last_error=6;return UINT32_MAX;}
  for(;;) {
    for(unsigned i=0;i<2;i++)if(!WaitForSingleObject(handles[i],0))return i;
    struct pipe *p=handles[1]==f.client.read.io.event?&f.pipes[0]:&f.pipes[1];
    if(!p->complete&&!(p->direction?f.hang_write:f.hang_read))complete(p);
    if(ms!=UINT32_MAX&&tick()-start>=ms)return 258;
    pause_ms(1);
  }
}
int CancelIo(void *handle) {
  struct pipe *p=handle;assert(p&&p->io&&pthread_equal(p->issuer,pthread_self()));f.cancels++;
  if(!p->complete&&!f.cancel_hang) {p->result=995;p->actual=0;p->complete=1;assert(SetEvent(p->io->event));}
  return 1;
}
static int cancel_ex(void *handle,struct lmi_overlapped *io) {struct pipe *p=handle;assert(p&&p->io==io);f.cancel_ex++;if(!p->complete&&!f.cancel_hang) {p->complete=1;p->actual=0;p->result=995;assert(SetEvent(io->event));}return 1;}
void *GetModuleHandleA(const char *name) {assert(!strcmp(name,"KERNEL32.dll"));return (void *)(uintptr_t)1;}
void *GetProcAddress(void *module,const char *name) {assert(module==(void *)(uintptr_t)1&&!strcmp(name,"CancelIoEx"));return f.cancel_missing?NULL:(void *)cancel_ex;}
static int receive(void *ctx,const struct nsm_message *m) {
  assert(ctx==&f.client);f.calls++;f.seen=*m;memcpy(f.captured,m->raw,m->stored);
  if(f.reentry)assert(nsm_client_next(&f.client)==NSM_ERROR&&GetLastError()==170);
  if(f.callback_request)assert(nsm_client_request(&f.client,6,9));
  if(f.callback_stop)assert(nsm_client_stop(&f.client));
  return !f.callback_fail;
}
static void *stopper(void *unused) {(void)unused;while(!f.reads)pause_ms(1);assert(nsm_client_stop(&f.client));return NULL;}
static int read_result;
static void *reader(void *unused) {(void)unused;read_result=nsm_client_next(&f.client);return NULL;}
static int write_result;
static void *writer(void *unused) {(void)unused;write_result=nsm_client_request(&f.client,6,7);return NULL;}
static void cleanup(void) {for(unsigned i=0;i<f.event_n;i++) {assert(!pthread_mutex_destroy(&f.events[i]->mutex));free(f.events[i]);}if(f.client.payload)free(f.client.payload);}
int main(int argc,char **argv) {
  assert(argc==2);const char *which=argv[1];
  struct nsm_client_config c={input_name,output_name,0x89abcdef,100,100,100,10,receive,&f.client};
  unsigned char job[]={123,0,0,0,'D',0,0,0};add_frame(c.printer_id,0,3,job,8);
  if(!strcmp(which,"invalid")) {assert(!nsm_client_open(NULL,&c));c.emit=NULL;assert(!nsm_client_open(&f.client,&c));goto done;}
  if(!strcmp(which,"bad-name")) {static const uint16_t bad[]={'x','\\','y',0};c.input_pipe=bad;}
  if(!strcmp(which,"remote-name")) {static const uint16_t bad[]={'\\','\\','x',0};c.input_pipe=bad;}
  if(!strcmp(which,"parent-name")) {static const uint16_t bad[]={'.','.',0};c.input_pipe=bad;}
  if(!strcmp(which,"alloc-fail"))f.alloc_fail=1;
  if(!strncmp(which,"event-fail",10))f.event_fail=(unsigned)(which[10]-'0');
  if(!strncmp(which,"wait-fail",9))f.wait_fail=(unsigned)(which[9]-'0');
  if(!strncmp(which,"open-fail",9))f.open_fail=(unsigned)(which[9]-'0');
  if(!strcmp(which,"mode-fail"))f.mode_fail=1;
  if(!strcmp(which,"receive-only"))c.output_pipe=NULL;
  int opened=nsm_client_open(&f.client,&c);
  int open_fault=!strcmp(which,"bad-name")||!strcmp(which,"remote-name")||!strcmp(which,"parent-name")||!strcmp(which,"alloc-fail")||!strncmp(which,"event-fail",10)||!strncmp(which,"wait-fail",9)||!strncmp(which,"open-fail",9)||!strcmp(which,"mode-fail");
  assert(!!opened==!open_fault);
  if(open_fault) {assert(!f.client.magic&&!f.client.payload);goto done;}
  if(!strcmp(which,"open-close")) {assert(!nsm_client_open(&f.client,&c)&&GetLastError()==5023);assert(nsm_client_close(&f.client));goto done;}
  if(!strcmp(which,"close-fail")) {f.close_fail=f.closes+1;assert(!nsm_client_close(&f.client)&&f.client.cleanup_failed&&f.client.payload);unsigned calls=f.closes;assert(!nsm_client_close(&f.client)&&f.closes==calls);goto done;}
  if(!strcmp(which,"free-fail")) {f.free_fail=1;assert(!nsm_client_close(&f.client)&&f.client.cleanup_failed&&f.client.payload);assert(!nsm_client_close(&f.client)&&f.frees==1);goto done;}
  if(!strcmp(which,"async"))f.async_read=f.async_write=1;
  if(!strcmp(which,"filter")) {f.source_n=f.message_n=f.message_at=0;add_frame(1,0,3,job,8);add_frame(c.printer_id,0,3,job,8);assert(nsm_client_next(&f.client)==NSM_FILTERED&&!f.calls);}
  if(!strcmp(which,"oem-large")||!strcmp(which,"oem-cap")) {
    f.source_n=f.message_n=f.message_at=0;
    uint32_t n=!strcmp(which,"oem-cap")?NSM_PAYLOAD_LIMIT+8:5000;
    unsigned char *data=malloc(n);assert(data);for(uint32_t i=0;i<n;i++)data[i]=(unsigned char)(i*37);
    add_frame(c.printer_id,1,7,data,n);free(data);
  }
  if(!strcmp(which,"callback-fail"))f.callback_fail=1;
  if(!strcmp(which,"callback-request"))f.callback_request=1;
  if(!strcmp(which,"callback-stop"))f.callback_stop=1;
  if(!strcmp(which,"reentry"))f.reentry=1;
  if(!strcmp(which,"read-zero"))f.read_zero=1;
  if(!strcmp(which,"read-error"))f.read_error=1117;
  if(!strcmp(which,"read-over"))f.read_over=1;
  if(!strcmp(which,"reset-fail"))f.reset_fail=1;
  if(!strcmp(which,"wait-error")) {f.async_read=1;f.wait_multiple_fail=1;}
  if(!strcmp(which,"timeout"))f.hang_read=1;
  if(!strncmp(which,"observe-",8))f.observe_error=(unsigned)strtoul(which+8,NULL,10);
  if(!strcmp(which,"truncated"))f.messages[1].n=2;
  if(!strcmp(which,"stop")||!strcmp(which,"stop-unknown")) {
    f.hang_read=1;f.cancel_hang=!strcmp(which,"stop-unknown");
    pthread_t thread;assert(!pthread_create(&thread,NULL,stopper,NULL));int result=nsm_client_next(&f.client);assert(!pthread_join(thread,NULL));
    if(f.cancel_hang) {
      assert(result==NSM_ERROR&&f.client.read.pending&&!nsm_client_close(&f.client));
      f.cancel_hang=0;assert(nsm_client_settle(&f.client,0,20)&&f.cancel_ex==1&&!f.client.read.pending&&!f.calls);
    } else assert(result==NSM_STOPPED&&!f.client.read.pending&&f.cancels==1&&!f.calls);
    assert(nsm_client_close(&f.client));goto done;
  }
  if(!strcmp(which,"concurrent")) {
    f.hang_read=1;pthread_t thread;assert(!pthread_create(&thread,NULL,reader,NULL));while(!f.reads)pause_ms(1);
    assert(!nsm_client_close(&f.client)&&GetLastError()==170);
    assert(nsm_client_request(&f.client,6,11)&&f.writes==1&&f.output[4]==6&&f.output[8]==11);
    assert(nsm_client_stop(&f.client)&&!pthread_join(thread,NULL)&&read_result==NSM_STOPPED&&nsm_client_close(&f.client));goto done;
  }
  if(!strcmp(which,"dual-stop")) {
    f.hang_read=f.hang_write=1;pthread_t rt,wt;
    assert(!pthread_create(&rt,NULL,reader,NULL)&&!pthread_create(&wt,NULL,writer,NULL));
    while(!f.reads||!f.writes)pause_ms(1);
    assert(!nsm_client_request(&f.client,6,7)&&GetLastError()==170&&f.writes==1);
    assert(nsm_client_stop(&f.client)&&!pthread_join(rt,NULL)&&!pthread_join(wt,NULL));
    assert(read_result==NSM_STOPPED&&!write_result&&f.cancels==2&&!f.client.read.pending&&!f.client.write.pending);
    assert(nsm_client_close(&f.client));goto done;
  }
  if(!strcmp(which,"stop-fail")) {
    f.set_fail=1;assert(!nsm_client_stop(&f.client)&&GetLastError()==6&&f.client.stopping);
    assert(nsm_client_next(&f.client)==NSM_STOPPED&&!f.reads);f.set_fail=0;
    assert(nsm_client_close(&f.client));goto done;
  }
  int result=nsm_client_next(&f.client);
  int read_fault=f.callback_fail||f.read_zero||f.read_error||f.read_over||f.reset_fail||f.wait_multiple_fail||f.hang_read||f.observe_error||!strcmp(which,"truncated");
  if(read_fault) {
    assert(result==NSM_ERROR);
    if(f.observe_error) {assert(f.client.read.pending&&!nsm_client_close(&f.client));f.observe_error=0;assert(nsm_client_settle(&f.client,0,20)&&!f.client.read.pending);}
    unsigned reads=f.reads;assert(nsm_client_next(&f.client)==NSM_ERROR&&f.reads==reads);
    f.reset_fail=0;assert(nsm_client_close(&f.client));goto done;
  }
  assert(result==NSM_FRAME&&f.calls==1);
  if(!strncmp(which,"oem-",4)) {
    assert(f.seen.fields==NSM_OEM&&f.seen.stored==(!strcmp(which,"oem-cap")?NSM_PAYLOAD_LIMIT:5000u));
    for(uint32_t i=0;i<f.seen.stored;i++)assert(f.captured[i]==(unsigned char)(37*i));
    assert(f.client.stream.discarded==(!strcmp(which,"oem-cap")?8u:0u));
  } else assert(f.seen.job==123&&f.seen.document.bytes==2&&f.captured[4]=='D');
  if(f.callback_stop)assert(nsm_client_next(&f.client)==NSM_STOPPED);
  else assert(nsm_client_next(&f.client)==NSM_EOF&&f.client.eof);
  if(!strcmp(which,"receive-only"))assert(!nsm_client_request(&f.client,6,7)&&GetLastError()==50&&!f.writes);
  else if(!f.callback_stop) {
    if(!strcmp(which,"write-short"))f.write_short=1;
    if(!strcmp(which,"write-over"))f.write_over=1;
    if(!strcmp(which,"write-error"))f.write_error=1117;
    if(!strcmp(which,"write-timeout"))f.hang_write=1;
    if(!strcmp(which,"write-unknown")) {f.hang_write=1;f.cancel_hang=1;}
    if(!strcmp(which,"write-observe-6"))f.observe_error=6;
    int sent=nsm_client_request(&f.client,6,7);
    if(!strcmp(which,"write-unknown")||!strcmp(which,"write-observe-6")) {
      assert(!sent&&f.client.write.pending&&!nsm_client_close(&f.client));
      if(f.cancel_hang) {assert(nsm_client_stop(&f.client));f.cancel_hang=0;}
      f.observe_error=0;assert(nsm_client_settle(&f.client,1,20)&&!f.client.write.pending&&f.writes==1);
      assert(!nsm_client_request(&f.client,6,7)&&f.writes==1);
    } else if(f.write_short||f.write_over||f.write_error||f.hang_write) {assert(!sent&&f.client.write.blocked);unsigned writes=f.writes;assert(!nsm_client_request(&f.client,6,7)&&f.writes==writes);}
    else {assert(sent&&f.output[4]==6&&f.output[8]==7);for(unsigned i=12;i<20;i++)assert(!f.output[i]);}
  }
  assert(nsm_client_close(&f.client));
done:
  cleanup();printf("%s status pipe client passed; synthetic Win32 and real pthreads only\n",which);return 0;
}
