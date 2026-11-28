/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "status_runtime_win32.h"
struct nsa_node {struct nsa_node *next;uint32_t bytes;struct nsm_message message;};
static void zero(void *p,size_t n) {unsigned char *d=p;for(size_t i=0;i<n;i++)d[i]=0;}
static int error(struct nsa_runtime *s,uint32_t code) {if(!code)code=1;if(s)s->last_error=code;SetLastError(code);return 0;}
static int fatal(struct nsa_runtime *s,uint32_t code) {s->failed=1;return error(s,code);}
static int valid(struct nsa_runtime *s) {return s&&s->magic==NSA_RUNTIME_MAGIC?1:error(NULL,87);}
static int wake(struct nsa_runtime *s) {return SetEvent(s->ready)?1:fatal(s,GetLastError());}
static int quiet(struct nsa_runtime *s) {
  if(!s->head&&!s->exited&&!s->stopping&&!s->failed&&!ResetEvent(s->ready))return fatal(s,GetLastError());
  return 1;
}
static int receive(void *ctx,const struct nsm_message *m) {
  struct nsa_runtime *s=ctx;uint32_t bytes;
  if(!nsa_message_size(m,&bytes))return fatal(s,13);
  uint32_t total=(uint32_t)offsetof(struct nsa_node,message)+bytes;
  EnterCriticalSection(&s->cs);
  if(s->stopping) {LeaveCriticalSection(&s->cs);return error(s,995);}
  if(total>s->config.queue_bytes-s->owned_bytes) {LeaveCriticalSection(&s->cs);return fatal(s,8);}
  struct nsa_node *node=LocalAlloc(0x40,total);
  if(!node) {LeaveCriticalSection(&s->cs);return fatal(s,8);}
  /* The allocation begins with link/size, then one contiguous message+prefix. */
  struct nsm_message *copy=NULL;
  if(!nsa_message_clone(&node->message,bytes,m,&copy)) {
    if(LocalFree(node)) {s->cleanup_failed=1;s->orphan=node;}
    LeaveCriticalSection(&s->cs);return fatal(s,13);
  }
  node->bytes=total;node->next=NULL;
  if(s->tail)s->tail->next=node;else s->head=node;
  s->tail=node;s->queued++;s->owned_bytes+=total;s->received++;
  int result=wake(s);LeaveCriticalSection(&s->cs);return result;
}
static uint32_t LM_CALL receiver(void *ctx) {
  struct nsa_runtime *s=ctx;int result;
  do {result=nsm_client_next(&s->client);}while(result==NSM_FRAME||result==NSM_FILTERED);
  EnterCriticalSection(&s->cs);
  if(result==NSM_ERROR&&s->stopping&&!s->failed&&!s->client.read.pending&&s->client.last_error==5023)result=NSM_STOPPED;
  if(result==NSM_ERROR&&!s->failed)fatal(s,s->client.last_error);
  s->terminal=result;s->exited=1;(void)wake(s);
  LeaveCriticalSection(&s->cs);return result==NSM_ERROR?1u:0u;
}
int LM_CALL nsa_runtime_open(struct nsa_runtime *s,const struct nsa_options *o,const struct nsa_runtime_config *c) {
  if(!s||!o||o->magic!=NSA_OPTIONS_MAGIC||o->error||!o->has_input||!c||c->queue_bytes>64u*1024u*1024u)return error(NULL,87);
  if(s->magic||s->cs_owned||s->ready||s->thread||s->client.magic||s->head||s->leases||s->orphan)return error(s,5023);
  zero(s,sizeof(*s));s->magic=NSA_RUNTIME_MAGIC;s->config=*c;
  atomic_init(&s->stopping,0);atomic_init(&s->exited,0);atomic_init(&s->last_error,0);
  atomic_init(&s->failed,0);atomic_init(&s->cleanup_failed,0);
  if(!s->config.queue_bytes)s->config.queue_bytes=16u*1024u*1024u;
  if(!s->config.join_ms)s->config.join_ms=1000;
  if(!s->config.cancel_ms)s->config.cancel_ms=1000;
  if(!InitializeCriticalSectionAndSpinCount(&s->cs,0x400))goto fail;
  s->cs_owned=1;s->ready=CreateEventW(NULL,1,0,NULL);if(!s->ready)goto fail;
  static const uint16_t output_key[]={'o','u','t','p','u','t','P','i','p','e',0};struct nsa_span out;
  int writing=nsa_option(o,output_key,&out);
  if(writing) {
    if(out.units>=256) {error(s,206);goto fail;}
    for(uint32_t i=0;i<out.units;i++)s->output_pipe[i]=out.data[i];
    s->output_pipe[out.units]=0;
  }
  struct nsm_client_config client={o->input_pipe,writing?s->output_pipe:NULL,o->printer_id,
      c->connect_ms,c->read_ms,c->write_ms,c->cancel_ms,receive,s};
  if(!nsm_client_open(&s->client,&client))goto fail;
  s->thread=CreateThread(NULL,0,receiver,s,0,&s->thread_id);if(!s->thread)goto fail;
  return 1;
fail: {
  uint32_t code=GetLastError();(void)nsa_runtime_close(s);return error(s,code?code:8);
}
}
int LM_CALL nsa_runtime_take(struct nsa_runtime *s,const struct nsm_message **out) {
  if(out)*out=NULL;
  if(!valid(s)||!out||!s->cs_owned)return NSA_ERROR;
  EnterCriticalSection(&s->cs);int result;
  if(s->head) {
    struct nsa_node *node=s->head;s->head=node->next;if(!s->head)s->tail=NULL;
    s->queued--;s->leased++;s->taken++;node->next=s->leases;s->leases=node;
    *out=&node->message;(void)quiet(s);result=NSA_LEASE;
  } else if(s->failed)result=NSA_ERROR;
  else if(s->exited)result=s->terminal==NSM_EOF?NSA_DONE:s->terminal==NSM_STOPPED||s->stopping?NSA_STOPPED:NSA_ERROR;
  else if(s->stopping)result=NSA_STOPPED;
  else {result=quiet(s)?NSA_EMPTY:NSA_ERROR;}
  LeaveCriticalSection(&s->cs);return result;
}
int LM_CALL nsa_runtime_release(struct nsa_runtime *s,const struct nsm_message *m) {
  if(!valid(s)||!m||!s->cs_owned)return error(s,87);
  EnterCriticalSection(&s->cs);int result=0;
  struct nsa_node **link=&s->leases;
  while(*link&& &(*link)->message!=m)link=&(*link)->next;
  if(!*link)error(s,6);
  else if(s->cleanup_failed)error(s,5023);
  else {
    struct nsa_node *node=*link,*next=node->next;uint32_t bytes=node->bytes;
    if(LocalFree(node)) {s->cleanup_failed=1;error(s,GetLastError());}
    else {*link=next;s->leased--;s->owned_bytes-=bytes;s->released++;result=1;}
  }
  LeaveCriticalSection(&s->cs);return result;
}
int LM_CALL nsa_runtime_request(struct nsa_runtime *s,uint32_t category,uint32_t subcode) {
  if(!valid(s))return 0;
  if(nsm_client_request(&s->client,category,subcode))return 1;
  uint32_t code=GetLastError();
  (void)nsa_runtime_stop(s);return fatal(s,code);
}
int LM_CALL nsa_runtime_stop(struct nsa_runtime *s) {
  if(!valid(s))return 0;
  s->stopping=1;int result=1;
  if(s->client.magic&&!nsm_client_stop(&s->client))result=fatal(s,GetLastError());
  if(s->ready) {
    if(s->cs_owned)EnterCriticalSection(&s->cs);
    if(!wake(s))result=0;
    if(s->cs_owned)LeaveCriticalSection(&s->cs);
  }
  return result;
}
int LM_CALL nsa_runtime_join(struct nsa_runtime *s,uint32_t ms) {
  if(!valid(s))return 0;
  if(s->cleanup_failed)return error(s,5023);
  if(!s->thread)return 1;
  if(GetCurrentThreadId()==s->thread_id)return error(s,170);
  uint32_t waited=WaitForSingleObject(s->thread,ms),code=259;
  if(waited)return error(s,waited==258?1460:GetLastError());
  if(!GetExitCodeThread(s->thread,&code))return error(s,GetLastError());
  if(code==259||!s->exited)return error(s,996);
  if(!CloseHandle(s->thread)) {s->cleanup_failed=1;return error(s,GetLastError());}
  s->thread=NULL;return 1;
}
int LM_CALL nsa_runtime_close(struct nsa_runtime *s) {
  if(!valid(s))return 0;
  if(s->cleanup_failed)return error(s,5023);
  if(s->thread) {(void)nsa_runtime_stop(s);if(!nsa_runtime_join(s,s->config.join_ms))return 0;}
  if(s->head||s->leases)return error(s,170);
  if(s->client.magic) {
    (void)nsm_client_stop(&s->client);
    if(!nsm_client_settle(&s->client,0,s->config.cancel_ms)||!nsm_client_settle(&s->client,1,s->config.cancel_ms))return error(s,s->client.last_error);
    if(!nsm_client_close(&s->client))return error(s,s->client.last_error);
  }
  if(s->ready) {
    if(!CloseHandle(s->ready)) {s->cleanup_failed=1;return error(s,GetLastError());}
    s->ready=NULL;
  }
  if(s->cs_owned) {DeleteCriticalSection(&s->cs);s->cs_owned=0;}
  s->magic=0;return 1;
}
