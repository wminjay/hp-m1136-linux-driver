/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "status_message_win32.h"
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static int error(struct nsm_client *s,uint32_t code) {if(!code)code=1;if(s)s->last_error=code;SetLastError(code);return 0;}
static int valid(struct nsm_client *s) {return s&&s->magic==NSM_CLIENT_MAGIC?1:error(NULL,87);}
static int path(struct nsm_client *s,unsigned which,const uint16_t *name) {
  static const uint16_t prefix[]={'\\','\\','.','\\','p','i','p','e','\\'};
  if(!name||!name[0])return error(s,87);
  unsigned n=0;
  while(n<256&&name[n]) {
    if(name[n]<32||name[n]=='\\'||name[n]=='/'||name[n]==':')return error(s,123);
    n++;
  }
  if(!n||n==256||(name[0]=='.'&&(!name[1]||(name[1]=='.'&&!name[2]))))return error(s,123);
  for(unsigned i=0;i<9;i++)s->paths[which][i]=prefix[i];
  for(unsigned i=0;i<=n;i++)s->paths[which][9+i]=name[i];
  return 1;
}
static int close_handle(struct nsm_client *s,void **handle) {
  if(!*handle)return 1;
  if(!CloseHandle(*handle)) {s->cleanup_failed=1;return error(s,GetLastError());}
  *handle=NULL;return 1;
}
static int open_channel(struct nsm_client *s,struct nsm_io *op,unsigned which) {
  op->io.event=CreateEventW(NULL,1,0,NULL);if(!op->io.event)return error(s,GetLastError());
  if(!WaitNamedPipeW(s->paths[which],s->config.connect_ms))return error(s,GetLastError());
  op->handle=CreateFileW(s->paths[which],which?0x40000000u:0x80000100u,0,NULL,3,0x40000000u,NULL);
  if(op->handle==(void *)(intptr_t)-1) {op->handle=NULL;return error(s,GetLastError());}
  if(!op->handle)return error(s,6);
  if(!which) {uint32_t mode=2;if(!SetNamedPipeHandleState(op->handle,&mode,NULL,NULL))return error(s,GetLastError());}
  return 1;
}
int LM_CALL nsm_client_open(struct nsm_client *s,const struct nsm_client_config *c) {
  if(!s||!c||!c->input_pipe||!c->emit)return error(NULL,87);
  if(s->magic||s->payload||s->read.handle||s->write.handle||s->cleanup_failed)return error(s,5023);
  zero(s,sizeof(*s));s->magic=NSM_CLIENT_MAGIC;s->config=*c;
  s->config.input_pipe=NULL;s->config.output_pipe=NULL;
  atomic_init(&s->stopping,0);atomic_init(&s->last_error,0);
  atomic_init(&s->read.busy,0);atomic_init(&s->write.busy,0);
  if(!s->config.connect_ms)s->config.connect_ms=1000;
  if(!s->config.read_ms)s->config.read_ms=UINT32_MAX;
  if(!s->config.write_ms)s->config.write_ms=1000;
  if(!s->config.cancel_ms)s->config.cancel_ms=1000;
  if(!path(s,0,c->input_pipe)||(c->output_pipe&&!path(s,1,c->output_pipe)))goto fail;
  s->payload=LocalAlloc(0x40,NSM_PAYLOAD_LIMIT);if(!s->payload)goto fail;
  if(!nsm_initialize(&s->stream,c->printer_id,s->payload,NSM_PAYLOAD_LIMIT,c->emit,c->context)) {error(s,s->stream.error);goto fail;}
  s->stop=CreateEventW(NULL,1,0,NULL);if(!s->stop)goto fail;
  if(!open_channel(s,&s->read,0)||(c->output_pipe&&!open_channel(s,&s->write,1)))goto fail;
  return 1;
fail: {
  uint32_t code=GetLastError();(void)nsm_client_close(s);SetLastError(code?code:8);return 0;
}
}
/* Completion status only. Immediate ReadFile counts are deliberately ignored;
 * the owned output slot exists for the Windows 7 API contract. MORE_DATA is a
 * completed partial message, not an unknown or newly issued operation. */
static int observe(struct nsm_client *s,struct nsm_io *op,int writing) {
  uint32_t n=0;int ok=GetOverlappedResult(op->handle,&op->io,&n,0);
  uint32_t code=ok?0:GetLastError();
  if(!ok&&(code==996||code==997||code==6||code==87)) {op->blocked=1;error(s,code);return -1;}
  op->pending=0;op->actual=n;op->error=code;
  if(n>op->requested) {op->blocked=1;op->error=13;error(s,13);return 0;}
  if(ok||(!writing&&code==234))return 1;
  error(s,code);return 0;
}
static int cancel(struct nsm_client *s,struct nsm_io *op,int writing) {
  (void)CancelIo(op->handle);
  (void)WaitForSingleObject(op->io.event,s->config.cancel_ms);
  return observe(s,op,writing);
}
static int transfer(struct nsm_client *s,struct nsm_io *op,uint32_t n,int writing) {
  if(op->pending||op->blocked) {error(s,5023);return -1;}
  void *event=op->io.event;zero(&op->io,sizeof(op->io));op->io.event=event;
  op->requested=n;op->actual=op->error=op->api_count=0;op->issuer=GetCurrentThreadId();
  if(!ResetEvent(event)) {op->blocked=1;error(s,GetLastError());return -1;}
  op->pending=1;
  int ok=writing?WriteFile(op->handle,op->bytes,n,&op->api_count,&op->io)
                :ReadFile(op->handle,op->bytes,n,&op->api_count,&op->io);
  uint32_t code=ok?0:GetLastError();
  if(!ok&&code!=997&&!(code==234&&!writing)) {
    op->pending=0;op->error=code;error(s,code);return 0;
  }
  if(!ok&&code==997) {
    void *handles[]={s->stop,event};
    uint32_t wait=WaitForMultipleObjects(2,handles,0,writing?s->config.write_ms:s->config.read_ms);
    if(wait!=1) {
      uint32_t reason=wait==0?995:wait==258?1460:GetLastError();
      int completed=cancel(s,op,writing);
      if(completed<0)return -1;
      if(writing&&completed>0&&op->actual==n)return 1;
      if(wait==0) {error(s,995);return NSM_STOPPED;}
      op->blocked=1;error(s,reason);return -1;
    }
  }
  return observe(s,op,writing);
}
int LM_CALL nsm_client_next(struct nsm_client *s) {
  if(!valid(s))return NSM_ERROR;
  struct nsm_io *op=&s->read;
  if(atomic_exchange(&op->busy,1)) {error(s,170);return NSM_ERROR;}
  int result=NSM_ERROR;
  if(s->stopping) {result=NSM_STOPPED;goto out;}
  if(op->blocked||s->stream.blocked||op->pending) {error(s,5023);goto out;}
  if(s->eof) {result=NSM_EOF;goto out;}
  uint64_t before=s->stream.frames,delivered=s->stream.delivered;
  while(s->stream.frames==before) {
    if(s->stopping) {result=NSM_STOPPED;goto out;}
    uint32_t n=s->stream.frame_active?s->stream.remaining:20-s->stream.header_used;
    if(n>4096)n=4096;
    int done=transfer(s,op,n,0);
    if(done==NSM_STOPPED) {result=NSM_STOPPED;goto out;}
    if(done<=0) {
      if(!op->pending&&(op->error==109||op->error==232||op->error==233)) {
        if(nsm_finish(&s->stream)) {s->eof=1;result=NSM_EOF;goto out;}
        error(s,s->stream.error);
      }
      op->blocked=1;goto out;
    }
    if(s->stopping) {result=NSM_STOPPED;goto out;}
    if(!op->actual) {op->blocked=1;error(s,13);goto out;}
    uint32_t used=0;
    if(!nsm_feed(&s->stream,op->bytes,op->actual,&used)||used!=op->actual) {op->blocked=1;error(s,s->stream.error);goto out;}
  }
  result=s->stream.delivered!=delivered?NSM_FRAME:NSM_FILTERED;
out:op->busy=0;return result;
}
int LM_CALL nsm_client_request(struct nsm_client *s,uint32_t category,uint32_t subcode) {
  if(!valid(s))return 0;
  struct nsm_io *op=&s->write;
  if(atomic_exchange(&op->busy,1))return error(s,170);
  int result=0;
  if(s->stopping) {error(s,995);goto out;}
  if(!op->handle) {error(s,50);goto out;}
  if(op->blocked||op->pending) {error(s,5023);goto out;}
  (void)nsm_request_header(op->bytes,category,subcode);
  int done=transfer(s,op,20,1);
  if(done>0&&op->actual==20)result=1;
  else {op->blocked=1;if(done>0)error(s,29);}
out:op->busy=0;return result;
}
int LM_CALL nsm_client_stop(struct nsm_client *s) {
  if(!valid(s))return 0;
  s->stopping=1;
  return s->stop&&SetEvent(s->stop)?1:error(s,GetLastError());
}
int LM_CALL nsm_client_settle(struct nsm_client *s,uint32_t writing,uint32_t ms) {
  if(!valid(s)||writing>1)return error(s,87);
  struct nsm_io *op=writing?&s->write:&s->read;
  if(atomic_exchange(&op->busy,1))return error(s,170);
  int result=1;
  if(op->pending) {
    if(s->stopping) {
      typedef int(LM_CALL *fn)(void *,struct lmi_overlapped *);
      void *module=GetModuleHandleA("KERNEL32.dll");fn f=module?(fn)GetProcAddress(module,"CancelIoEx"):NULL;
      if(f)(void)f(op->handle,&op->io);
      else if(op->issuer==GetCurrentThreadId())(void)CancelIo(op->handle);
    }
    (void)WaitForSingleObject(op->io.event,ms);
    result=observe(s,op,writing)>=0;
  }
  op->busy=0;return result;
}
int LM_CALL nsm_client_close(struct nsm_client *s) {
  if(!valid(s))return 0;
  if(s->read.busy||s->write.busy)return error(s,170);
  if(s->read.pending||s->write.pending)return error(s,996);
  if(s->cleanup_failed)return error(s,5023);
  if(!close_handle(s,&s->write.handle)||!close_handle(s,&s->read.handle)||
     !close_handle(s,&s->write.io.event)||!close_handle(s,&s->read.io.event)||!close_handle(s,&s->stop))return 0;
  if(s->payload) {
    if(LocalFree(s->payload)) {s->cleanup_failed=1;return error(s,GetLastError());}
    s->payload=NULL;
  }
  zero(s,sizeof(*s));return 1;
}
