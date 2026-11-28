/* SPDX-License-Identifier: GPL-2.0-or-later. Force stop/reset interleaving. */
#define _POSIX_C_SOURCE 200809L
#include "language_monitor_workers.h"
#define main old_workers_main
#define LM_WORKERS_FIXTURE_LINKAGE static __attribute__((unused))
#define EnterCriticalSection old_EnterCriticalSection
#define LeaveCriticalSection old_LeaveCriticalSection
#define ResetEvent old_ResetEvent
#define WaitForSingleObject old_WaitForSingleObject
#include "test_language_monitor_workers.c"
#undef EnterCriticalSection
#undef LeaveCriticalSection
#undef ResetEvent
#undef WaitForSingleObject
#undef main
#undef LM_WORKERS_FIXTURE_LINKAGE
static _Atomic unsigned enabled,closer_left,closer_release,reset_entered,
    reset_release,close_attempt;
static _Thread_local unsigned is_closer,closer_entries;
static int close_result;
static void until(_Atomic unsigned *value) {
  uint32_t start=GetTickCount();while(!*value) {assert(GetTickCount()-start<3000);Sleep(1);}
}
void EnterCriticalSection(struct lmn_cs *cs) {
  if(enabled&&is_closer&&cs==&h.worker.cs&&++closer_entries==2)close_attempt=1;
  old_EnterCriticalSection(cs);
}
void LeaveCriticalSection(struct lmn_cs *cs) {
  old_LeaveCriticalSection(cs);
  if(enabled&&is_closer&&cs==&h.worker.cs&&!atomic_exchange(&closer_left,1))until(&closer_release);
}
int ResetEvent(void *event) {
  if(enabled&&closer_left&&current_thread&&current_thread->arg==&h.worker&&event==h.worker.wake&&!reset_entered) {
    reset_entered=1;until(&reset_release);
  }
  return old_ResetEvent(event);
}
uint32_t WaitForSingleObject(void *handle,uint32_t ms) {
  /* The old implementation reaches its join without taking the second cs.
   * Both variants signal this gate immediately before they block. */
  if(enabled&&is_closer&&handle==h.worker.queue_thread)close_attempt=1;
  return old_WaitForSingleObject(handle,ms);
}
static void *closer(void *unused) {(void)unused;is_closer=1;close_result=lmw_close(&h.worker);return NULL;}
int main(int argc,char **argv) {
  assert(argc==2&&!strcmp(argv[1],"race"));
  assert(!pthread_mutex_init(&h.mutex,NULL)&&!pthread_cond_init(&h.cv,NULL));
  h.base.magic=LM_MAGIC;h.base.port_owned=1;h.base.port=&h.lower_marker;h.base.lower.read=lower_read;
  h.all_done=CreateEventW(NULL,1,0,NULL);
  struct lmn_config pc={0};pc.all_done=h.all_done;
  assert(lmn_port_initialize(&h.port,"Printer",&pc));
  struct lmw_config wc=config();wc.join_ms=50;
  assert(lmw_initialize(&h.worker,&h.base,&h.port,&wc));
  enabled=1;pthread_t thread;assert(!pthread_create(&thread,NULL,closer,NULL));
  until(&closer_left);assert(SetEvent(h.worker.wake));until(&reset_entered);
  closer_release=1;until(&close_attempt);reset_release=1;
  assert(!pthread_join(thread,NULL));enabled=0;
  assert(close_result&&!h.worker.magic&&!h.worker.queue_thread&&!h.worker.port_ref);
  assert(lmn_port_close(&h.port)&&CloseHandle(h.all_done));teardown();
  puts("race language monitor queue stop passed; controlled pthread interleaving only");return 0;
}
