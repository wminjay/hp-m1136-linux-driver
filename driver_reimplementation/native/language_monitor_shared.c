/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_shared.h"
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static int error(struct lmh_state *s,uint32_t code,int fatal) {
  if(!code)code=1;
  if(s) {s->last_error=code;if(fatal)s->blocked=1;}
  SetLastError(code);return 0;
}
static int valid(struct lmh_state *s) {return s&&s->magic==LMH_MAGIC?1:error(NULL,87,0);}
static uint32_t word(struct lmh_state *s,size_t offset) {
  return *(volatile uint32_t *)((unsigned char *)s->view+offset);
}
static void put(struct lmh_state *s,size_t offset,uint32_t value) {
  *(volatile uint32_t *)((unsigned char *)s->view+offset)=value;
}
static int same(const char *a,const char *b) {while(*a&&*a==*b) {a++;b++;}return *a==*b;}
static int mapped_text(struct lmh_state *s,size_t offset,char *out,size_t capacity) {
  for(size_t i=0;i<capacity;i++) {
    if(offset>=s->mapped_bytes)return error(s,13,0);
    unsigned char c=*((volatile unsigned char *)s->view+offset++);
    out[i]=(char)c;if(!c)return i?1:error(s,13,0);
  }
  return error(s,111,0);
}
static int document_matches(struct lmh_state *s) {
  size_t at=0x544;
  for(size_t i=0;i<LMH_DOCUMENT_LIMIT;i++) {
    if(at>=s->mapped_bytes)return 0;
    unsigned char c=*((volatile unsigned char *)s->view+at++);
    if(c!=(unsigned char)s->document[i])return 0;
    if(!c)return 1;
  }
  return 0;
}
static int close_handle(struct lmh_state *s,void **handle) {
  if(!*handle)return 1;
  if(!CloseHandle(*handle)) {s->cleanup_failed=1;return error(s,GetLastError(),1);}
  *handle=NULL;return 1;
}
static int release_descriptor(struct lmh_state *s,void **descriptor) {
  if(!*descriptor)return 1;
  if(LocalFree(*descriptor)) {s->cleanup_failed=1;return error(s,GetLastError(),1);}
  *descriptor=NULL;return 1;
}
static int owner(struct lmh_state *s,void *handle,int first) {
  void *sid=NULL;
  uint32_t code=GetSecurityInfo(handle,6,1,&sid,NULL,NULL,NULL,&s->temporary_descriptor);
  if(code||!sid||!s->temporary_descriptor) {
    if(s->temporary_descriptor&&!release_descriptor(s,&s->temporary_descriptor))return 0;
    return error(s,code?code:13,0);
  }
  if(first) {
    s->owner_descriptor=s->temporary_descriptor;s->temporary_descriptor=NULL;
    s->owner_sid=sid;return 1;
  }
  int equal=EqualSid(s->owner_sid,sid);
  if(!release_descriptor(s,&s->temporary_descriptor))return 0;
  return equal?1:error(s,5,0);
}
int LM_CALL lmh_initialize(struct lmh_state *s,const struct lmh_config *c) {
  if(!s||!c||!c->document||!c->document[0]||!c->read||!c->write)return error(NULL,87,0);
  if(s->magic||s->mapping||s->view||s->reader||s->cleanup_failed)return error(s,5023,0);
  zero(s,sizeof(*s));s->magic=LMH_MAGIC;s->config=*c;s->config.document=NULL;
  atomic_init(&s->pump_active,0);atomic_init(&s->stopping,0);atomic_init(&s->blocked,0);
  atomic_init(&s->last_error,0);atomic_init(&s->read_exited,1);
  if(!s->config.join_ms)s->config.join_ms=5000;
  int document_bytes=WideCharToMultiByte(0,0,c->document,-1,s->document,sizeof(s->document),NULL,NULL);
  if(!document_bytes)goto fail;
  s->metadata_end=0x544+(size_t)document_bytes;
  /* READ_CONTROL permits checking that the process, mapping and event handles
   * have the same owner SID. Never change a foreign object's security. */
  s->mapping=OpenFileMappingA(0x20002,0,"zlmsflimflam");
  if(!s->mapping)goto fail;
  if(!owner(s,s->mapping,1))goto fail;
  s->view=MapViewOfFile(s->mapping,2,0,0,0);if(!s->view)goto fail;
  struct lmh_memory region;zero(&region,sizeof(region));
  if(VirtualQuery(s->view,&region,sizeof(region))!=sizeof(region))goto fail;
  if(region.base!=s->view||region.allocation!=s->view||region.state!=0x1000||
     region.protect!=4||region.type!=0x40000||region.bytes<0x545||
     region.bytes>UINTPTR_MAX-(uintptr_t)s->view) {error(s,13,0);goto fail;}
  s->mapped_bytes=region.bytes;
  if(word(s,0)!=0x3a9eef78||!document_matches(s)) {error(s,13,0);goto fail;}
  s->peer_pid=word(s,4);if(!s->peer_pid) {error(s,87,0);goto fail;}
  s->peer=OpenProcess(0x120400,0,s->peer_pid);if(!s->peer)goto fail;
  if(!owner(s,s->peer,0))goto fail;
  uint32_t exit_code=0;
  if(!GetExitCodeProcess(s->peer,&exit_code))goto fail;
  if(exit_code!=259) {error(s,1067,0);goto fail;}
  static const size_t offsets[]={0x1c,0x120,0x238,0x33c,0x440};
  for(unsigned i=0;i<5;i++) {
    if(!mapped_text(s,offsets[i],s->names[i],260))goto fail;
    for(unsigned j=0;j<i;j++)if(same(s->names[i],s->names[j])) {error(s,13,0);goto fail;}
    s->events[i]=OpenEventA(0x120002,0,s->names[i]);if(!s->events[i])goto fail;
    if(!owner(s,s->events[i],0))goto fail;
  }
  if(word(s,0)!=0x3a9eef78||word(s,4)!=s->peer_pid||!document_matches(s)) {error(s,13,0);goto fail;}
  if(!GetExitCodeProcess(s->peer,&exit_code))goto fail;
  if(exit_code!=259) {error(s,1067,0);goto fail;}
  s->stop=CreateEventW(NULL,1,0,NULL);if(!s->stop)goto fail;
  return 1;
fail: {
  uint32_t code=GetLastError();if(!code)code=s->last_error?s->last_error:13;
  (void)lmh_close(s);SetLastError(code);return 0;
}
}
static int signal_stop(struct lmh_state *s) {
  s->stopping=1;
  if(s->stop&&!SetEvent(s->stop))return error(s,GetLastError(),1);
  return 1;
}
static int request(struct lmh_state *s,unsigned direction) {
  size_t block=direction?0x224:8;
  uint32_t n=word(s,block+4),offset=word(s,block),actual=0,code=0;
  int result=0;
  if(word(s,0)!=0x3a9eef78||word(s,4)!=s->peer_pid||!document_matches(s))code=13;
  else if(offset>s->mapped_bytes||n>s->mapped_bytes-offset||(n&&offset<s->metadata_end))code=87;
  else {
    void *data=(unsigned char *)s->view+offset;
    result=direction?s->config.write(s->config.context,data,n,&actual)
                    :s->config.read(s->config.context,data,n,&actual);
    code=GetLastError();s->requests[direction]++;
    if(actual>n) {result=0;actual=0;code=1117;}
    s->transferred[direction]+=actual;
  }
  put(s,block+8,(uint32_t)result);put(s,block+12,code);put(s,block+16,actual);
  atomic_thread_fence(memory_order_release);
  if(!SetEvent(s->events[direction?3:1]))return error(s,GetLastError(),1);
  if(!result) {error(s,code,1);(void)signal_stop(s);return 0;}
  return 1;
}
static int loop(struct lmh_state *s,unsigned direction) {
  /* Stop has priority over a simultaneously posted request. A local event
   * and bounded observation period also let failed peers stop both loops. */
  void *handles[]={s->stop,s->events[4],s->peer,s->events[direction?2:0]};
  for(;;) {
    if(s->stopping||s->blocked)break;
    uint32_t result=WaitForMultipleObjects(4,handles,0,100);
    if(result==258)continue;
    if(result<2)break;
    /* A normal peer stop is distinct from a crashed process. A process exit
     * without its stop handshake cannot authorize marking the job sent. */
    if(result==2) {error(s,1067,1);(void)signal_stop(s);return 0;}
    if(result!=3) {error(s,GetLastError(),1);(void)signal_stop(s);return 0;}
    if(!ResetEvent(handles[3])) {error(s,GetLastError(),1);(void)signal_stop(s);return 0;}
    atomic_thread_fence(memory_order_acquire);
    if(!request(s,direction))return 0;
  }
  if(!SetEvent(s->events[direction?3:1]))return error(s,GetLastError(),1);
  return s->blocked?0:1;
}
static uint32_t LM_CALL reader_main(void *context) {
  struct lmh_state *s=context;int ok=loop(s,0);s->read_exited=1;
  return ok?0:s->last_error;
}
int LM_CALL lmh_stop(struct lmh_state *s) {
  if(!valid(s))return 0;
  int ok=signal_stop(s);
  /* This entry may race the pump's thread publication. Only the serialized
   * pump/join owner borrows or closes reader; stop solely signals its event. */
  return ok;
}
int LM_CALL lmh_join(struct lmh_state *s,uint32_t ms) {
  if(!valid(s)||s->pump_active)return error(s,170,0);
  if(!s->reader)return 1;
  if(s->thread_close_failed)return error(s,5023,1);
  uint32_t result=WaitForSingleObject(s->reader,ms);
  if(result!=0)return error(s,result==258?258:GetLastError(),0);
  uint32_t exit_code=259;
  if(!GetExitCodeThread(s->reader,&exit_code)||exit_code==259)return error(s,GetLastError(),0);
  if(!CloseHandle(s->reader)) {s->thread_close_failed=1;s->cleanup_failed=1;return error(s,GetLastError(),1);}
  s->reader=NULL;return 1;
}
int LM_CALL lmh_pump(struct lmh_state *s) {
  if(!valid(s)||!s->view||!s->stop)return error(s,5023,0);
  if(atomic_exchange(&s->pump_active,1))return error(s,170,0);
  if(s->started) {s->pump_active=0;return (int)s->pump_result;}
  s->started=1;s->read_exited=0;
  s->reader=CreateThread(NULL,0,reader_main,s,0,&s->read_id);
  if(!s->reader) {s->read_exited=1;error(s,GetLastError(),1);s->pump_active=0;return 0;}
  int ok=loop(s,1);
  if(!signal_stop(s))ok=0;
  if(!s->read_exited) {
    void *module=GetModuleHandleA("KERNEL32.dll");
    typedef int(LM_CALL *cancel_fn)(void *);
    cancel_fn cancel=module?(cancel_fn)GetProcAddress(module,"CancelSynchronousIo"):NULL;
    if(cancel&&!cancel(s->reader)&&GetLastError()!=1168)s->last_error=GetLastError();
  }
  s->pump_active=0;
  if(!lmh_join(s,s->config.join_ms))ok=0;
  s->pump_result=ok&&!s->blocked;return (int)s->pump_result;
}
int LM_CALL lmh_close(struct lmh_state *s) {
  if(!valid(s))return 0;
  if(s->pump_active)return error(s,170,0);
  if(s->cleanup_failed)return error(s,5023,1);
  if(!lmh_join(s,s->config.join_ms))return 0;
  for(unsigned i=5;i;i--)if(!close_handle(s,&s->events[i-1]))return 0;
  if(!close_handle(s,&s->stop)||!close_handle(s,&s->peer))return 0;
  if(!release_descriptor(s,&s->temporary_descriptor)||!release_descriptor(s,&s->owner_descriptor))return 0;
  s->owner_sid=NULL;
  if(s->view) {
    if(!UnmapViewOfFile(s->view)) {s->cleanup_failed=1;return error(s,GetLastError(),1);}
    s->view=NULL;
  }
  if(!close_handle(s,&s->mapping))return 0;
  zero(s,sizeof(*s));return 1;
}
