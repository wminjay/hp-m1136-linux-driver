/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic mapping, real pthreads. */
#define _POSIX_C_SOURCE 200809L
#include "language_monitor_shared.h"
#define LM_IPC_FIXTURE_MAIN old_ipc_main
#define LM_IPC_FIXTURE_LINKAGE static __attribute__((unused))
#define WaitForMultipleObjects old_WaitForMultipleObjects
#define WideCharToMultiByte old_WideCharToMultiByte
#include "test_language_monitor_ipc.c"
#undef WaitForMultipleObjects
#undef WideCharToMultiByte
#undef LM_IPC_FIXTURE_MAIN
#undef LM_IPC_FIXTURE_LINKAGE
#include "test_language_monitor_shared_fakes.h"
int WideCharToMultiByte(uint32_t page,uint32_t flags,const uint16_t *in,int n,
                         char *out,int cap,const char *fallback,int *used) {
  assert(!page&&!flags&&in&&n==-1&&out&&cap>0&&!fallback&&!used);
  int i=0;while(in[i]) {if(i+1>=cap) {SetLastError(122);return 0;}assert(in[i]<128);out[i]=(char)in[i];i++;}
  out[i]=0;return i+1;
}
static struct lmh_state state;
static int pump_result;
static void *pump_thread(void *unused) {(void)unused;pump_result=lmh_pump(&state);return NULL;}
static void wait_reads(void) {
  uint32_t at=GetTickCount();while(!sh.reads) {assert(GetTickCount()-at<3000);Sleep(1);}
}
int main(int argc,char **argv) {
  assert(argc==2);const char *which=argv[1];
  assert(!pthread_mutex_init(&h.mutex,NULL)&&!pthread_cond_init(&h.cv,NULL));
  shared_prepare("ZlmsHttpServer session=1136");
  static const uint16_t name[]={'Z','l','m','s','H','t','t','p','S','e','r','v','e','r',' ','s','e','s','s','i','o','n','=','1','1','3','6',0};
  struct lmh_config c={name,NULL,shared_fake_read,shared_fake_write,30};
  if(!strcmp(which,"invalid")) {
    assert(!lmh_initialize(NULL,&c)&&!lmh_initialize(&state,NULL));
    c.read=NULL;assert(!lmh_initialize(&state,&c)&&!sh.mapping_opens);goto done;
  }
  if(!strcmp(which,"mapping-fail"))sh.mapping_fail=1;
  if(!strcmp(which,"view-fail"))sh.view_fail=1;
  if(!strcmp(which,"query-fail"))sh.query_fail=1;
  if(!strcmp(which,"region-short"))sh.region_short=1;
  if(!strcmp(which,"region-readonly"))sh.region_readonly=1;
  if(!strcmp(which,"region-private"))sh.region_private=1;
  if(!strcmp(which,"region-base"))sh.region_base=1;
  if(!strcmp(which,"magic"))shared_word(0,0);
  if(!strcmp(which,"document"))sh.memory[0x544]='x';
  if(!strcmp(which,"pid-zero"))shared_word(4,0);
  if(!strcmp(which,"peer-fail"))sh.process_fail=1;
  if(!strcmp(which,"peer-dead"))sh.process_dead=1;
  if(!strcmp(which,"peer-race"))sh.process_race=1;
  if(!strcmp(which,"header-race"))sh.header_race=1;
  if(!strcmp(which,"security-fail"))sh.security_fail=1;
  if(!strcmp(which,"security-peer-fail"))sh.security_fail=2;
  if(!strcmp(which,"owner-map"))sh.owner_mismatch=1;
  if(!strcmp(which,"owner-peer"))sh.owner_mismatch=2;
  if(!strcmp(which,"owner-event"))sh.owner_mismatch=7;
  if(!strncmp(which,"event-fail",10))sh.event_fail=(unsigned)(which[10]-'0');
  if(!strcmp(which,"event-empty"))sh.memory[0x1c]=0;
  if(!strcmp(which,"event-long"))memset(sh.memory+0x1c,'a',260);
  if(!strcmp(which,"event-alias"))strcpy((char *)sh.memory+0x120,shared_names[0]);
  int initialized=lmh_initialize(&state,&c);
  static const char *const rejected[]={"mapping-fail","view-fail","query-fail","region-short","region-readonly","region-private","region-base",
    "magic","document","pid-zero","peer-fail","peer-dead","peer-race","header-race","security-fail","security-peer-fail","owner-map","owner-peer","owner-event",
    "event-fail1","event-fail2","event-fail3","event-fail4","event-fail5","event-empty","event-long","event-alias"};
  unsigned should_reject=0;
  for(unsigned i=0;i<sizeof(rejected)/sizeof(rejected[0]);i++)if(!strcmp(which,rejected[i]))should_reject=1;
  assert(!!initialized==!should_reject);
  if(should_reject) {
    assert(!state.magic&&!state.mapping&&!state.view);
    assert(sh.unmaps==sh.views&&!sh.reads&&!sh.writes);goto done;
  }
  if(!strcmp(which,"init-close")) {
    assert(!lmh_initialize(&state,&c)&&GetLastError()==5023);
    assert(lmh_close(&state)&&sh.unmaps==1);goto done;
  }
  if(!strcmp(which,"close-fail")) {
    h.close_fail=h.closes+1;assert(!lmh_close(&state)&&state.cleanup_failed&&state.view);
    unsigned closes=h.closes;assert(!lmh_close(&state)&&h.closes==closes);goto done;
  }
  if(!strcmp(which,"unmap-fail")) {
    sh.unmap_fail=1;assert(!lmh_close(&state)&&state.cleanup_failed&&state.view);
    assert(!lmh_close(&state)&&!sh.unmaps);goto done;
  }
  if(!strcmp(which,"descriptor-close-fail")) {
    h.free_fail=h.frees+1;
    assert(!lmh_close(&state)&&state.cleanup_failed&&state.owner_descriptor&&state.view&&!sh.unmaps);
    unsigned frees=h.frees;assert(!lmh_close(&state)&&h.frees==frees);goto done;
  }
  if(!strcmp(which,"thread-fail")) {
    h.thread_fail=h.threads+1;assert(!lmh_pump(&state)&&state.started&&!state.reader);
    unsigned n=h.threads;assert(!lmh_pump(&state)&&h.threads==n);
    assert(lmh_close(&state));goto done;
  }
  if(!strcmp(which,"stop-priority")) {
    shared_post(1,0x2000,5);assert(SetEvent(sh.event[4]));
    assert(lmh_pump(&state)&&!sh.writes&&!sh.reads&&lmh_close(&state));goto done;
  }
  pthread_t pump;assert(!pthread_create(&pump,NULL,pump_thread,NULL));
  uint32_t at=GetTickCount();while(!state.pump_active) {assert(GetTickCount()-at<3000);Sleep(1);}
  assert(!lmh_close(&state)&&GetLastError()==170);
  if(!strcmp(which,"pump-stop"))assert(lmh_stop(&state));
  else if(!strcmp(which,"process-exit"))assert(SetEvent(sh.peer));
  else if(!strcmp(which,"join-observation-fail")) {h.exit_fail=1;assert(SetEvent(sh.event[4]));}
  else if(!strcmp(which,"thread-close-fail")) {g.thread_close_fail=1;assert(SetEvent(sh.event[4]));}
  else if(!strcmp(which,"wait-fail"))sh.wait_fail=1;
  else {
    unsigned direction=!strcmp(which,"pump-read")||!strcmp(which,"read-error")||!strcmp(which,"overcount")||!strcmp(which,"join-timeout")?0:1;
    uint32_t offset=direction?0x2000:0x1000,n=5;
    memcpy(sh.memory+0x2000,"hello",5);
    if(!strcmp(which,"range-offset"))offset=sizeof(sh.memory)+1;
    if(!strcmp(which,"range-length"))n=sizeof(sh.memory);
    if(!strcmp(which,"range-wrap")) {offset=UINT32_MAX-1;n=9;}
    if(!strcmp(which,"range-metadata"))offset=8;
    if(!strcmp(which,"header-changed"))shared_word(4,0);
    if(!strcmp(which,"read-error"))sh.read_error=1117;
    if(!strcmp(which,"write-error"))sh.write_error=1117;
    if(!strcmp(which,"overcount"))sh.overcount=1;
    if(!strcmp(which,"pump-short"))sh.short_io=1;
    if(!strcmp(which,"pump-zero")) {offset=0;n=0;}
    if(!strcmp(which,"join-timeout"))sh.gate=1;
    if(!strcmp(which,"reset-fail"))h.reset_fail=sh.event[2];
    if(!strcmp(which,"reply-fail"))h.set_fail=sh.event[3];
    shared_post(direction,offset,n);
    if(!strcmp(which,"join-timeout")) {
      wait_reads();assert(SetEvent(sh.event[4]));
      assert(!pthread_join(pump,NULL)&&!pump_result&&state.reader&&!state.read_exited);
      assert(!lmh_close(&state)&&state.view&&!sh.unmaps);
      sh.release=1;assert(lmh_join(&state,3000)&&!state.reader&&lmh_close(&state));goto done;
    }
    int fault=!strncmp(which,"range-",6)||!strcmp(which,"header-changed")||!strcmp(which,"read-error")||!strcmp(which,"write-error")||!strcmp(which,"overcount")||!strcmp(which,"reset-fail")||!strcmp(which,"reply-fail");
    if(!strcmp(which,"reset-fail")||!strcmp(which,"reply-fail")) {
      /* The failed event cannot acknowledge; the local stop still joins both loops. */
    } else {
      shared_ack(direction);
      size_t block=direction?0x224:8;
      assert(!!shared_value(block+8)==!fault);
      if(!fault)assert(shared_value(block+16)==(sh.short_io&&n?n-1:n));
      if(!fault&&!direction)assert(sh.memory[0x1000]=='R'&&sh.memory[0x1001]==0&&sh.memory[0x1002]==255);
      if(!fault&&direction)assert(sh.output_bytes==(sh.short_io&&n?n-1:n)&&!memcmp(sh.output,"hello",sh.output_bytes));
    }
    if(!fault) {
      if(!strcmp(which,"pump-both")||!strcmp(which,"stress")) {
        unsigned repeats=!strcmp(which,"stress")?20:1;
        for(unsigned i=0;i<repeats;i++) {
          shared_post(0,0x1000,5);shared_ack(0);
          assert(shared_value(16)==1&&shared_value(24)==5&&sh.memory[0x1000]=='R'&&sh.memory[0x1001]==0&&sh.memory[0x1002]==255);
          shared_post(1,0x2000,5);shared_ack(1);
          assert(shared_value(0x22c)==1&&shared_value(0x234)==5);
        }
      }
      assert(SetEvent(sh.event[4]));
    }
  }
  assert(!pthread_join(pump,NULL));
  if(!strcmp(which,"process-exit"))assert(!pump_result&&state.blocked&&state.last_error==1067&&!sh.reads&&!sh.writes);
  if(!strcmp(which,"join-observation-fail")) {
    assert(!pump_result&&state.reader&&state.view&&!sh.unmaps);h.exit_fail=0;
    assert(lmh_join(&state,3000)&&lmh_close(&state));goto done;
  }
  if(!strcmp(which,"thread-close-fail")) {
    assert(!pump_result&&state.reader&&state.cleanup_failed&&state.thread_close_failed);
    unsigned closes=h.closes;assert(!lmh_close(&state)&&h.closes==closes&&!sh.unmaps);
    g.thread_close_fail=0;goto done;
  }
  if(state.blocked)assert(!pump_result);else assert(pump_result);
  unsigned threads=h.threads,requests=state.requests[0]+state.requests[1];
  assert(lmh_pump(&state)==pump_result&&h.threads==threads&&state.requests[0]+state.requests[1]==requests);
  h.set_fail=NULL;h.reset_fail=NULL;
  assert(lmh_close(&state)&&sh.unmaps==1);
done:
  cleanup();printf("%s language monitor shared passed; pthread mapping model only\n",which);return 0;
}
