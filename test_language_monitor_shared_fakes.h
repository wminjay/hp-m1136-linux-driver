/* SPDX-License-Identifier: GPL-2.0-or-later. Test-only named mapping model. */
#ifndef LM_SHARED_FAKES_H
#define LM_SHARED_FAKES_H
static struct {
  _Alignas(4096) unsigned char memory[16384];
  struct object *mapping,*peer,*event[5];
  unsigned mapping_opens,views,unmaps,process_opens,event_opens,security_calls;
  unsigned mapping_fail,view_fail,query_fail,region_short,region_readonly,
      region_private,region_base,process_fail,process_dead,process_race,
      event_fail,security_fail,owner_mismatch,header_race,unmap_fail;
  _Atomic unsigned wait_fail,reads,writes,gate,release,read_error,write_error,
      overcount,short_io;
  unsigned char output[16384];
  size_t output_bytes;
} sh;
static const char *const shared_names[]={"m1136-read-request","m1136-read-reply",
    "m1136-write-request","m1136-write-reply","m1136-peer-stop"};
static __attribute__((unused)) void shared_word(size_t at,uint32_t value) {memcpy(sh.memory+at,&value,4);}
static __attribute__((unused)) uint32_t shared_value(size_t at) {uint32_t value;memcpy(&value,sh.memory+at,4);return value;}
static __attribute__((unused)) void shared_prepare(const char *document) {
  memset(&sh,0,sizeof(sh));
  sh.mapping=object(1);sh.peer=object(1);sh.peer->manual=1;
  shared_word(0,0x3a9eef78);shared_word(4,1136);
  const size_t offsets[]={0x1c,0x120,0x238,0x33c,0x440};
  for(unsigned i=0;i<5;i++) {
    sh.event[i]=object(1);sh.event[i]->manual=1;
    strcpy((char *)sh.memory+offsets[i],shared_names[i]);
  }
  assert(strlen(document)<4096);strcpy((char *)sh.memory+0x544,document);
}
void *OpenFileMappingA(uint32_t access,int inherit,const char *name) {
  assert(access==0x20002&&!inherit&&!strcmp(name,"zlmsflimflam"));
  sh.mapping_opens++;
  if(sh.mapping_fail||!sh.mapping) {SetLastError(2);return NULL;}
  return sh.mapping;
}
void *MapViewOfFile(void *mapping,uint32_t access,uint32_t high,uint32_t low,size_t n) {
  assert(mapping==sh.mapping&&access==2&&!high&&!low&&!n);
  if(sh.view_fail) {SetLastError(8);return NULL;}
  sh.views++;return sh.memory;
}
size_t VirtualQuery(const void *view,struct lmh_memory *out,size_t n) {
  assert(view==sh.memory&&out&&n==sizeof(*out));
  if(sh.query_fail) {SetLastError(87);return 0;}
  memset(out,0,sizeof(*out));out->base=sh.region_base?sh.memory+1:sh.memory;
  out->allocation=sh.memory;out->bytes=sh.region_short?0x544:sizeof(sh.memory);
  out->state=0x1000;out->protect=sh.region_readonly?2:4;
  out->type=sh.region_private?0x20000:0x40000;return sizeof(*out);
}
int UnmapViewOfFile(const void *view) {
  assert(view==sh.memory);
  if(sh.unmap_fail) {SetLastError(6);return 0;}
  assert(!pthread_mutex_lock(&h.mutex));
  for(unsigned i=0;i<h.objects_n;i++) {
    struct object *o=h.objects[i];
    if(o->type==2&&*(uint32_t *)o->arg==LMH_MAGIC)assert(o->joined);
  }
  assert(!pthread_mutex_unlock(&h.mutex));
  sh.unmaps++;return 1;
}
void *OpenProcess(uint32_t access,int inherit,uint32_t pid) {
  assert(access==0x120400&&!inherit&&pid==1136);sh.process_opens++;
  if(sh.process_fail) {SetLastError(5);return NULL;}
  return sh.peer;
}
int GetExitCodeProcess(void *process,uint32_t *code) {
  assert(process==sh.peer&&code);
  *code=sh.process_dead||(sh.process_race&&sh.event_opens==5)?0:259;
  return 1;
}
void *OpenEventA(uint32_t access,int inherit,const char *name) {
  assert(access==0x120002&&!inherit&&name);
  unsigned call=++sh.event_opens;
  if(call==sh.event_fail) {SetLastError(5);return NULL;}
  for(unsigned i=0;i<5;i++)if(!strcmp(name,shared_names[i])) {
    if(sh.header_race&&call==5)shared_word(4,1137);
    return sh.event[i];
  }
  assert(0);return NULL;
}
uint32_t GetSecurityInfo(void *handle,uint32_t type,uint32_t information,
                          void **sid,void **group,void **dacl,void **sacl,void **descriptor) {
  assert(handle&&type==6&&information==1&&sid&&!group&&!dacl&&!sacl&&descriptor&&!*descriptor);
  unsigned call=++sh.security_calls;
  if(call==sh.security_fail)return 5;
  *descriptor=LocalAlloc(0x40,8);assert(*descriptor);
  *(uint32_t *)*descriptor=call==sh.owner_mismatch?2:1;*sid=*descriptor;return 0;
}
int EqualSid(const void *a,const void *b) {assert(a&&b);return *(const uint32_t *)a==*(const uint32_t *)b;}
uint32_t WaitForMultipleObjects(uint32_t n,void *const *handles,int all,uint32_t ms) {
  if(n==2)return old_WaitForMultipleObjects(n,handles,all,ms);
  assert(n==4&&!all&&ms==100);
  uint32_t first=GetTickCount();
  for(;;) {
    if(atomic_exchange(&sh.wait_fail,0)) {SetLastError(6);return UINT32_MAX;}
    for(unsigned i=0;i<n;i++)if(!WaitForSingleObject(handles[i],0))return i;
    if(GetTickCount()-first>=ms)return 258;
    Sleep(1);
  }
}
static __attribute__((unused)) void shared_post(unsigned direction,uint32_t offset,uint32_t n) {
  size_t block=direction?0x224:8;
  assert(ResetEvent(sh.event[direction?3:1]));
  shared_word(block,offset);shared_word(block+4,n);
  assert(SetEvent(sh.event[direction?2:0]));
}
static __attribute__((unused)) void shared_ack(unsigned direction) {assert(!WaitForSingleObject(sh.event[direction?3:1],3000));}
static __attribute__((unused)) int shared_fake_read(void *ctx,void *data,uint32_t n,uint32_t *done) {
  (void)ctx;sh.reads++;
  if(sh.gate)while(!sh.release)Sleep(1);
  if(sh.read_error) {*done=0;SetLastError(sh.read_error);return 0;}
  const unsigned char response[]={'R',0,255,'O','K'};
  *done=n<5?n:5;memcpy(data,response,*done);
  if(sh.overcount)*done=n+1;
  SetLastError(0);return 1;
}
static __attribute__((unused)) int shared_fake_write(void *ctx,const void *data,uint32_t n,uint32_t *done) {
  (void)ctx;sh.writes++;
  if(sh.write_error) {*done=0;SetLastError(sh.write_error);return 0;}
  *done=sh.short_io&&n?n-1:n;
  assert(sh.output_bytes+*done<=sizeof(sh.output));
  memcpy(sh.output+sh.output_bytes,data,*done);sh.output_bytes+=*done;
  SetLastError(0);return 1;
}
#endif
