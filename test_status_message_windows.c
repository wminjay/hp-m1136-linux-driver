/* SPDX-License-Identifier: GPL-2.0-or-later. Isolated Windows pipe self-test.
 * Only creates two uniquely named local pipes in this process's logon context;
 * no spooler, printer, USB, service, original vendor binary or user document.
 */
#include "status_message_win32.h"
LM_IMPORT void *LM_CALL LoadLibraryW(const uint16_t *);
LM_IMPORT int LM_CALL FreeLibrary(void *);
LM_IMPORT uint32_t LM_CALL GetModuleFileNameW(void *,uint16_t *,uint32_t);
LM_IMPORT uint32_t LM_CALL GetCurrentProcessId(void);
LM_IMPORT void LM_CALL ExitProcess(uint32_t);
LM_IMPORT void *LM_CALL GetStdHandle(int32_t);
LM_IMPORT void *LM_CALL CreateNamedPipeW(const uint16_t *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,void *);
typedef int(LM_CALL *open_fn)(struct nsm_client *,const struct nsm_client_config *);
typedef int(LM_CALL *one_fn)(struct nsm_client *);
typedef int(LM_CALL *request_fn)(struct nsm_client *,uint32_t,uint32_t);
typedef int(LM_CALL *settle_fn)(struct nsm_client *,uint32_t,uint32_t);
static open_fn client_open;
static one_fn client_next,client_stop,client_close;
static request_fn client_request;
static settle_fn client_settle;
static struct nsm_client client;
static uint16_t library_path[1024],names[2][80],paths[2][96];
static unsigned char oem[5000];
static _Atomic(uint32_t) failure,callbacks;
static void *drained;
struct server {void *pipe,*thread;uint32_t id;};
static struct server servers[2];
static void put(unsigned char *p,uint32_t n) {for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(n>>(8*i));}
static uint32_t word(const unsigned char *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static int write_bytes(void *pipe,const void *data,uint32_t n) {uint32_t actual=0;return WriteFile(pipe,data,n,&actual,NULL)&&actual==n;}
static int header(void *pipe,uint32_t cat,uint32_t code,uint32_t id,uint32_t n) {
  unsigned char bytes[20];put(bytes,0x534d4c5a);put(bytes+4,cat);put(bytes+8,code);put(bytes+12,id);put(bytes+16,n);return write_bytes(pipe,bytes,20);
}
static int connect(void *pipe) {return ConnectNamedPipe(pipe,NULL)||GetLastError()==535;}
static uint32_t LM_CALL input_server(void *ctx) {
  struct server *s=ctx;uint32_t result=1;
  static const unsigned char job[]={123,0,0,0},doc[]={'D',0,0,0};
  if(connect(s->pipe)&&header(s->pipe,0,4,1,4)&&write_bytes(s->pipe,job,4)&&
     header(s->pipe,0,3,0x89abcdef,8)&&write_bytes(s->pipe,job,4)&&write_bytes(s->pipe,doc,4)&&
     header(s->pipe,1,7,0x89abcdef,5000)&&write_bytes(s->pipe,oem,5000)&&
     header(s->pipe,0,9,0x89abcdef,0)&&!WaitForSingleObject(drained,10000))result=0;
  if(!CloseHandle(s->pipe))result=1;
  if(result)failure=1;return result;
}
static uint32_t LM_CALL output_server(void *ctx) {
  struct server *s=ctx;unsigned char bytes[20];uint32_t actual=0,result=1;
  if(connect(s->pipe)&&ReadFile(s->pipe,bytes,20,&actual,NULL)&&actual==20&&
     word(bytes)==0x534d4c5a&&word(bytes+4)==6&&word(bytes+8)==7&&!word(bytes+12)&&!word(bytes+16))result=0;
  if(!CloseHandle(s->pipe))result=1;
  if(result)failure=1;return result;
}
static int receive(void *ctx,const struct nsm_message *m) {
  (void)ctx;uint32_t n=++callbacks;
  if(n==1) {
    if(m->header.category||m->header.subcode!=3||m->job!=123||m->document.encoding!=NSM_UTF16LE||m->document.bytes!=2||m->document.data[0]!='D'||m->document.data[1])return 0;
  } else if(n==2) {
    if(m->header.category!=1||m->stored!=5000||!(m->fields&NSM_OEM))return 0;
    for(unsigned i=0;i<5000;i++)if(m->raw[i]!=(unsigned char)(i*37))return 0;
  } else if(n==3) {if(m->header.category||m->header.subcode!=9||m->stored)return 0;}
  else return 0;
  return 1;
}
static void name(unsigned which,uint32_t pid) {
  static const char prefix[]="m1136-status-probe-";unsigned at=0;
  for(unsigned i=0;prefix[i];i++)names[which][at++]=(unsigned char)prefix[i];
  uint16_t digits[10];unsigned used=0;do {digits[used++]=(uint16_t)('0'+pid%10);pid/=10;}while(pid);
  while(used)names[which][at++]=digits[--used];
  names[which][at++]='-';names[which][at++]=which?'o':'i';names[which][at]=0;
  static const uint16_t pipe_prefix[]={'\\','\\','.','\\','p','i','p','e','\\'};
  for(unsigned i=0;i<9;i++)paths[which][i]=pipe_prefix[i];
  for(unsigned i=0;i<=at;i++)paths[which][i+9]=names[which][i];
}
static int load(void) {
  uint32_t n=GetModuleFileNameW(NULL,library_path,1024);if(!n||n>=1024)return 0;
  while(n&&library_path[n-1]!='\\'&&library_path[n-1]!='/')n--;
  if(!n)return 0;
  static const char dll[]="m1136_status_message_partial.dll";
  if(n+sizeof(dll)>1024)return 0;
  for(unsigned i=0;i<sizeof(dll);i++)library_path[n+i]=(unsigned char)dll[i];
  return 1;
}
void nsm_probe_main(void) {
  void *module=NULL;uint32_t result=1;
  if(!load())goto end;
  module=LoadLibraryW(library_path);if(!module)goto end;
  client_open=(open_fn)GetProcAddress(module,"NSMClientOpen");
  client_next=(one_fn)GetProcAddress(module,"NSMClientNext");
  client_request=(request_fn)GetProcAddress(module,"NSMClientRequest");
  client_stop=(one_fn)GetProcAddress(module,"NSMClientStop");
  client_settle=(settle_fn)GetProcAddress(module,"NSMClientSettle");
  client_close=(one_fn)GetProcAddress(module,"NSMClientClose");
  if(!client_open||!client_next||!client_request||!client_stop||!client_settle||!client_close)goto end;
  drained=CreateEventW(NULL,1,0,NULL);if(!drained)goto end;
  for(unsigned i=0;i<5000;i++)oem[i]=(unsigned char)(i*37);
  for(unsigned i=0;i<2;i++) {
    name(i,GetCurrentProcessId());
    servers[i].pipe=CreateNamedPipeW(paths[i],(i?1u:2u)|0x80000u,6,1,8192,8192,1000,NULL);
    if(servers[i].pipe==(void *)(intptr_t)-1) {servers[i].pipe=NULL;goto end;}
    servers[i].thread=CreateThread(NULL,0,i?output_server:input_server,&servers[i],0,&servers[i].id);
    if(!servers[i].thread)goto end;
  }
  struct nsm_client_config config={names[0],names[1],0x89abcdef,5000,5000,5000,1000,receive,NULL};
  if(!client_open(&client,&config))goto end;
  if(client_next(&client)!=NSM_FILTERED||client_next(&client)!=NSM_FRAME||
     client_next(&client)!=NSM_FRAME||client_next(&client)!=NSM_FRAME||callbacks!=3)goto end;
  if(!SetEvent(drained)||client_next(&client)!=NSM_EOF||!client_request(&client,6,7))goto end;
  for(unsigned i=0;i<2;i++) {
    uint32_t code=259;
    if(WaitForSingleObject(servers[i].thread,5000)||!GetExitCodeThread(servers[i].thread,&code)||code)goto end;
  }
  if(!client_close(&client)||failure)goto end;
  result=0;
end:
  if(drained)(void)SetEvent(drained);
  /* Failure is confined to this isolated process. Keep the DLL/code/buffers
   * resident if an actor or I/O completion cannot be confirmed. No forced
   * thread termination, uncertain replay, spooler or production handle use. */
  if(result)ExitProcess(1);
  for(unsigned i=0;i<2;i++)if(!CloseHandle(servers[i].thread))ExitProcess(1);
  if(!CloseHandle(drained)||!FreeLibrary(module))ExitProcess(1);
  static const char message[]="status message native Windows pipe probe passed\r\n";
  uint32_t actual=0;
  if(!WriteFile(GetStdHandle(-11),message,sizeof(message)-1,&actual,NULL)||actual!=sizeof(message)-1)ExitProcess(1);
  ExitProcess(0);
}
