/* SPDX-License-Identifier: GPL-2.0-or-later. Reuses unchanged pipe model. */
#define _POSIX_C_SOURCE 200809L
#include "status_runtime_win32.h"
#define main status_pipe_fixture_main
#define LocalAlloc pipe_fixture_alloc
#define LocalFree pipe_fixture_free
#define CloseHandle pipe_fixture_close
#define WaitForSingleObject pipe_fixture_wait
#define WaitForMultipleObjects pipe_fixture_wait_multiple
#define SetEvent pipe_fixture_set
#define ResetEvent pipe_fixture_reset
#include "test_status_message_win32.c"
#undef main
#undef LocalAlloc
#undef LocalFree
#undef CloseHandle
#undef WaitForSingleObject
#undef WaitForMultipleObjects
#undef SetEvent
#undef ResetEvent
static struct nsa_runtime runtime;
static struct nsa_options options;
static uint16_t option_text[3][300];
static const uint16_t *option_args[3];
static unsigned cs_fail,thread_fail,thread_close_fail,join_observe,ready_wake_fail,ready_reset_fail;
static _Atomic unsigned allocs,frees,alloc_fail,free_fail,consumer_count;
static _Atomic unsigned reset_pause,reset_enter,reset_allow,producer_attempt,stop_attempt,stop_done,hold_after_first;
static pthread_mutex_t memory_lock=PTHREAD_MUTEX_INITIALIZER;
static void *memory[64];
struct thread {unsigned type,closed,joined;pthread_t thread;lmw_thread_proc fn;void *ctx;_Atomic unsigned exited;uint32_t code,id;};
static struct thread *threads[8];static unsigned thread_n;
void *LocalAlloc(uint32_t flags,size_t n) {
  assert(flags==0x40&&n&&n<=NSM_PAYLOAD_LIMIT+1024);
  if(++allocs==alloc_fail) {last_error=8;return NULL;}
  void *p=calloc(1,n);assert(p&&!pthread_mutex_lock(&memory_lock));unsigned at=0;
  while(at<64&&memory[at])at++;
  assert(at<64);memory[at]=p;assert(!pthread_mutex_unlock(&memory_lock));return p;
}
void *LocalFree(void *p) {
  assert(p);if(++frees==free_fail) {last_error=6;return p;}
  assert(!pthread_mutex_lock(&memory_lock));unsigned at=0;
  while(at<64&&memory[at]!=p)at++;
  assert(at<64);memory[at]=NULL;free(p);assert(!pthread_mutex_unlock(&memory_lock));return NULL;
}
int InitializeCriticalSectionAndSpinCount(struct lmn_cs *cs,uint32_t spin) {
  assert(spin==0x400&&!cs->debug);if(cs_fail) {last_error=8;return 0;}
  pthread_mutex_t *m=calloc(1,sizeof(*m));assert(m&&!pthread_mutex_init(m,NULL));cs->debug=m;return 1;
}
void EnterCriticalSection(struct lmn_cs *cs) {
  if(cs==&runtime.cs&&reset_enter&&!reset_allow) {
    if(GetCurrentThreadId()==runtime.thread_id)producer_attempt=1;else stop_attempt=1;
  }
  assert(cs->debug&&!pthread_mutex_lock(cs->debug));
}
void LeaveCriticalSection(struct lmn_cs *cs) {assert(cs->debug&&!pthread_mutex_unlock(cs->debug));}
void DeleteCriticalSection(struct lmn_cs *cs) {assert(cs->debug&&!pthread_mutex_destroy(cs->debug));free(cs->debug);cs->debug=NULL;}
int SetEvent(void *handle) {
  if(handle==runtime.ready&&ready_wake_fail) {last_error=6;return 0;}
  if(handle==runtime.ready&&atomic_exchange(&hold_after_first,0))f.hang_read=1;
  return pipe_fixture_set(handle);
}
int ResetEvent(void *handle) {
  if(handle==runtime.ready&&ready_reset_fail) {last_error=6;return 0;}
  if(handle==runtime.ready&&reset_pause) {reset_enter=1;while(!reset_allow)pause_ms(1);}
  return pipe_fixture_reset(handle);
}
static void *trampoline(void *p) {
  struct thread *t=p;thread_id=t->id;t->code=t->fn(t->ctx);t->exited=1;return NULL;
}
void *CreateThread(void *security,size_t stack,lmw_thread_proc fn,void *ctx,uint32_t flags,uint32_t *id) {
  assert(!security&&!stack&&fn&&ctx&&!flags&&id);if(thread_fail) {last_error=8;return NULL;}
  struct thread *t=calloc(1,sizeof(*t));assert(t&&thread_n<8);t->type=3;t->fn=fn;t->ctx=ctx;t->id=++f.thread_ids;*id=t->id;
  threads[thread_n++]=t;assert(!pthread_create(&t->thread,NULL,trampoline,t));return t;
}
uint32_t WaitForSingleObject(void *handle,uint32_t ms) {
  if(*(unsigned *)handle!=3)return pipe_fixture_wait(handle,ms);
  struct thread *t=handle;assert(!t->closed);uint64_t start=tick();
  while(!t->exited) {if(tick()-start>=ms)return 258;pause_ms(1);}return 0;
}
int GetExitCodeThread(void *handle,uint32_t *code) {
  struct thread *t=handle;assert(t&&t->type==3&&!t->closed&&code);
  if(join_observe) {last_error=6;return 0;}*code=t->exited?t->code:259;return 1;
}
int CloseHandle(void *handle) {
  if(*(unsigned *)handle!=3)return pipe_fixture_close(handle);
  struct thread *t=handle;assert(!t->closed&&t->exited);
  if(thread_close_fail) {last_error=6;return 0;}
  assert(!pthread_join(t->thread,NULL));t->joined=t->closed=1;return 1;
}
uint32_t WaitForMultipleObjects(uint32_t n,void *const *handles,int all,uint32_t ms) {
  assert(n==2&&!all&&handles[0]==runtime.client.stop);uint64_t start=tick();
  for(;;) {
    for(unsigned i=0;i<2;i++)if(!WaitForSingleObject(handles[i],0))return i;
    struct pipe *p=handles[1]==runtime.client.read.io.event?&f.pipes[0]:&f.pipes[1];
    if(!p->complete&&!(p->direction?f.hang_write:f.hang_read))complete(p);
    if(ms!=UINT32_MAX&&tick()-start>=ms)return 258;
    pause_ms(1);
  }
}
static void parse(const char *a,const char *b,const char *c) {
  const char *args[]={a,b,c};
  for(unsigned i=0;i<3;i++) {size_t n=strlen(args[i]);assert(n<300);for(size_t j=0;j<=n;j++)option_text[i][j]=(unsigned char)args[i][j];option_args[i]=option_text[i];}
  assert(nsa_parse_tokens(&options,3,option_args));
}
static void *consumer(void *unused) {
  (void)unused;
  for(;;) {
    const struct nsm_message *m=NULL;int result=nsa_runtime_take(&runtime,&m);
    if(result==NSA_LEASE) {assert(m&&m->job>=123&&m->job<131&&m->document.data[0]=='D');assert(nsa_runtime_release(&runtime,m));consumer_count++;}
    else if(result==NSA_DONE)break;
    else {assert(result==NSA_EMPTY);pause_ms(1);}
  }
  return NULL;
}
static void *empty_consumer(void *unused) {
  (void)unused;const struct nsm_message *m=NULL;assert(nsa_runtime_take(&runtime,&m)==NSA_EMPTY&&!m);return NULL;
}
static void *runtime_stopper(void *unused) {(void)unused;assert(nsa_runtime_stop(&runtime));stop_done=1;return NULL;}
static void fixture_cleanup(void) {
  /* Fixture-only process teardown, after all actors are confirmed returned.
   * Production never force-frees quarantined resources this way. */
  for(unsigned i=0;i<thread_n;i++) {struct thread *t=threads[i];assert(t->exited);if(!t->joined)assert(!pthread_join(t->thread,NULL));free(t);}
  if(runtime.cs.debug)DeleteCriticalSection(&runtime.cs);
  cleanup();for(unsigned i=0;i<64;i++)free(memory[i]);
}
int main(int argc,char **argv) {
  assert(argc==2);const char *which=argv[1];
  parse("inputPipe=input",!strcmp(which,"receive-only")?"flag":"outputPipe=output","printerid=2309737967");
  struct nsa_runtime_config config={0,100,UINT32_MAX,100,10,100};
  unsigned char job[]={123,0,0,0,'D',0,0,0};add_frame(options.printer_id,0,3,job,8);
  if(!strcmp(which,"invalid")) {assert(!nsa_runtime_open(NULL,&options,&config));config.queue_bytes=UINT32_MAX;assert(!nsa_runtime_open(&runtime,&options,&config)&&!runtime.magic);goto done;}
  if(!strcmp(which,"cs-fail"))cs_fail=1;
  if(!strcmp(which,"event-fail"))f.event_fail=1;
  if(!strcmp(which,"alloc-fail"))alloc_fail=1;
  if(!strcmp(which,"open-fail"))f.open_fail=1;
  if(!strcmp(which,"mode-fail"))f.mode_fail=1;
  if(!strcmp(which,"thread-fail"))thread_fail=1;
  if(!strcmp(which,"queue-budget"))config.queue_bytes=1;
  if(!strcmp(which,"node-alloc-fail"))alloc_fail=2;
  if(!strcmp(which,"wake-fail"))ready_wake_fail=1;
  if(!strcmp(which,"read-error"))f.read_error=1117;
  if(!strcmp(which,"partial-eof"))f.messages[1].n=2;
  if(!strcmp(which,"unknown-read"))f.observe_error=6;
  if(!strcmp(which,"async"))f.async_read=f.async_write=1;
  if(!strcmp(which,"pending-stop")||!strcmp(which,"join-timeout")||!strcmp(which,"request")||!strcmp(which,"ready-reset")||!strcmp(which,"wake-race")||!strcmp(which,"stop-wake-race"))f.hang_read=1;
  if(!strcmp(which,"lease-budget")) {config.queue_bytes=(uint32_t)sizeof(struct nsm_message)+40;job[0]=124;add_frame(options.printer_id,0,3,job,8);hold_after_first=1;}
  if(!strcmp(which,"fifo")||!strcmp(which,"two-consumers")) {
    for(unsigned i=1;i<8;i++) {job[0]=(unsigned char)(123+i);add_frame(options.printer_id,0,3,job,8);}
  }
  if(!strcmp(which,"filtered")) {f.source_n=f.message_n=f.message_at=0;add_frame(1,0,3,job,8);add_frame(options.printer_id,0,3,job,8);}
  if(!strcmp(which,"copy-media")) {f.source_n=f.message_n=f.message_at=0;const char text[]="DISPLAY=\"Paper Jam\"";add_frame(options.printer_id,2,18,text,sizeof(text));}
  int opened=nsa_runtime_open(&runtime,&options,&config);
  if(cs_fail||f.event_fail||alloc_fail==1||f.open_fail||f.mode_fail||thread_fail) {assert(!opened&&!runtime.magic&&!runtime.cs_owned&&!runtime.ready&&!runtime.client.magic);goto done;}
  assert(opened);
  if(!strcmp(which,"wake-race")||!strcmp(which,"stop-wake-race")) {
    while(!f.reads)pause_ms(1);
    reset_pause=1;pthread_t ui;assert(!pthread_create(&ui,NULL,empty_consumer,NULL));
    while(!reset_enter)pause_ms(1);
    if(!strcmp(which,"stop-wake-race")) {
      pthread_t stop;assert(!pthread_create(&stop,NULL,runtime_stopper,NULL));
      while(!stop_attempt) {assert(!stop_done);pause_ms(1);}
      assert(!stop_done);reset_allow=1;
      assert(!pthread_join(ui,NULL)&&!pthread_join(stop,NULL)&&nsa_runtime_join(&runtime,1000));
      const struct nsm_message *m=NULL;
      assert(!WaitForSingleObject(runtime.ready,0)&&nsa_runtime_take(&runtime,&m)==NSA_STOPPED&&nsa_runtime_close(&runtime));goto done;
    }
    f.hang_read=0;while(!producer_attempt)pause_ms(1);
    assert(!runtime.queued);reset_allow=1;assert(!pthread_join(ui,NULL));
    assert(!WaitForSingleObject(runtime.ready,1000)&&nsa_runtime_join(&runtime,1000));
    const struct nsm_message *m=NULL;assert(nsa_runtime_take(&runtime,&m)==NSA_LEASE&&m->job==123&&nsa_runtime_release(&runtime,m));
    assert(nsa_runtime_take(&runtime,&m)==NSA_DONE&&nsa_runtime_close(&runtime));goto done;
  }
  if(!strcmp(which,"lease-budget")) {
    assert(!WaitForSingleObject(runtime.ready,1000));const struct nsm_message *m=NULL;
    assert(nsa_runtime_take(&runtime,&m)==NSA_LEASE&&m->job==123&&runtime.owned_bytes);
    while(f.reads<3)pause_ms(1);
    f.hang_read=0;assert(nsa_runtime_join(&runtime,1000)&&runtime.failed&&!runtime.queued&&runtime.leased==1);
    assert(!nsa_runtime_close(&runtime)&&GetLastError()==170&&nsa_runtime_release(&runtime,m)&&nsa_runtime_close(&runtime));goto done;
  }
  if(!strcmp(which,"two-consumers")) {
    pthread_t a,b;assert(!pthread_create(&a,NULL,consumer,NULL)&&!pthread_create(&b,NULL,consumer,NULL));
    assert(!pthread_join(a,NULL)&&!pthread_join(b,NULL)&&consumer_count==8);
    assert(nsa_runtime_join(&runtime,1000)&&nsa_runtime_close(&runtime));goto done;
  }
  if(f.hang_read) {
    while(!f.reads)pause_ms(1);
    const struct nsm_message *m=NULL;
    if(!strcmp(which,"ready-reset")) {ready_reset_fail=1;assert(nsa_runtime_take(&runtime,&m)==NSA_ERROR&&runtime.failed);ready_reset_fail=0;}
    else assert(nsa_runtime_take(&runtime,&m)==NSA_EMPTY&&!m);
    if(!strcmp(which,"join-timeout")) {void *t=runtime.thread;assert(!nsa_runtime_join(&runtime,0)&&runtime.thread==t&&!runtime.failed);}
    if(!strcmp(which,"request"))assert(nsa_runtime_request(&runtime,6,7)&&f.writes==1&&f.output[4]==6&&f.output[8]==7);
    assert(nsa_runtime_stop(&runtime)&&nsa_runtime_join(&runtime,1000));
    if(!strcmp(which,"ready-reset"))assert(nsa_runtime_take(&runtime,&m)==NSA_ERROR);
    else assert(nsa_runtime_take(&runtime,&m)==NSA_STOPPED&&!runtime.failed);
    assert(nsa_runtime_close(&runtime));goto done;
  }
  while(!runtime.exited)pause_ms(1);
  if(!strcmp(which,"join-observe")) {join_observe=1;void *t=runtime.thread;assert(!nsa_runtime_join(&runtime,1000)&&runtime.thread==t&&!runtime.failed);join_observe=0;}
  if(!strcmp(which,"thread-close-fail")) {thread_close_fail=1;assert(!nsa_runtime_join(&runtime,1000)&&runtime.cleanup_failed&&!nsa_runtime_close(&runtime));goto done;}
  assert(nsa_runtime_join(&runtime,1000));
  if(!strcmp(which,"unknown-read")) {
    assert(runtime.failed&&runtime.client.read.pending&&!nsa_runtime_close(&runtime));
    unsigned reads=f.reads;f.observe_error=0;assert(nsa_runtime_close(&runtime)&&f.reads==reads);goto done;
  }
  const struct nsm_message *m=NULL;int next=nsa_runtime_take(&runtime,&m);
  if(!strcmp(which,"queue-budget")||!strcmp(which,"node-alloc-fail")||!strcmp(which,"read-error")||!strcmp(which,"partial-eof")) {
    assert(next==NSA_ERROR&&!m&&runtime.failed&&nsa_runtime_close(&runtime));goto done;
  }
  assert(next==NSA_LEASE&&m&&runtime.queued==(!strcmp(which,"fifo")?7u:0u));
  if(!strcmp(which,"lease-blocks-close"))assert(!nsa_runtime_close(&runtime)&&GetLastError()==170&&runtime.leased==1&&m->job==123);
  if(!strcmp(which,"foreign-release"))assert(!nsa_runtime_release(&runtime,(void *)(uintptr_t)1)&&GetLastError()==6&&runtime.leased==1&&!runtime.failed);
  if(!strcmp(which,"release-fail")) {free_fail=frees+1;assert(!nsa_runtime_release(&runtime,m)&&runtime.cleanup_failed&&runtime.leased==1);unsigned n=frees;assert(!nsa_runtime_release(&runtime,m)&&frees==n&&!nsa_runtime_close(&runtime));goto done;}
  if(!strcmp(which,"copy-media"))assert(m->media.bytes==9&&!memcmp(m->media.data,"Paper Jam",9));
  else assert(m->job==123&&m->document.bytes==2&&m->document.data[0]=='D');
  assert(nsa_runtime_release(&runtime,m)&&!runtime.leased);
  if(!strcmp(which,"fifo"))for(unsigned i=1;i<8;i++) {assert(nsa_runtime_take(&runtime,&m)==NSA_LEASE&&m->job==123+i&&nsa_runtime_release(&runtime,m));}
  assert(!runtime.owned_bytes);
  if(!strcmp(which,"wake-fail"))assert(nsa_runtime_take(&runtime,&m)==NSA_ERROR&&runtime.failed);
  else assert(nsa_runtime_take(&runtime,&m)==NSA_DONE);
  if(!strcmp(which,"close-event-fail")) {f.close_fail=f.closes+6;assert(!nsa_runtime_close(&runtime)&&runtime.cleanup_failed&&runtime.ready);unsigned n=f.closes;assert(!nsa_runtime_close(&runtime)&&f.closes==n);goto done;}
  assert(nsa_runtime_close(&runtime)&&!runtime.magic&&!runtime.ready&&!runtime.client.magic);
done:fixture_cleanup();printf("%s status runtime owner passed; pthread WinAPI model only\n",which);return 0;
}
