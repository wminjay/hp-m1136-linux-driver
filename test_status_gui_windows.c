/* SPDX-License-Identifier: GPL-2.0-or-later. Isolated Windows pipe self-test.
 * Only creates two uniquely named local pipes in this process's logon context;
 * no spooler, printer, USB, service, original vendor binary or user document.
 */
#include "status_runtime_win32.h"
#include "status_gui_win32.h"
LM_IMPORT void *LM_CALL LoadLibraryW(const uint16_t *);
LM_IMPORT int LM_CALL FreeLibrary(void *);
LM_IMPORT uint32_t LM_CALL GetModuleFileNameW(void *,uint16_t *,uint32_t);
LM_IMPORT uint32_t LM_CALL GetCurrentProcessId(void);
LM_IMPORT void LM_CALL ExitProcess(uint32_t);
LM_IMPORT void *LM_CALL GetStdHandle(int32_t);
LM_IMPORT void *LM_CALL CreateNamedPipeW(const uint16_t *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,void *);
typedef int(LM_CALL *open_fn)(struct nsa_runtime *,const struct nsa_options *,const struct nsa_runtime_config *);
typedef int(LM_CALL *one_fn)(struct nsa_runtime *);
typedef int(LM_CALL *request_fn)(struct nsa_runtime *,uint32_t,uint32_t);
typedef int(LM_CALL *take_fn)(struct nsa_runtime *,const struct nsm_message **);
typedef int(LM_CALL *release_fn)(struct nsa_runtime *,const struct nsm_message *);
typedef int(LM_CALL *join_fn)(struct nsa_runtime *,uint32_t);
typedef int(LM_CALL *parse_fn)(struct nsa_options *,const uint16_t *,uint32_t);
static open_fn runtime_open;
static one_fn runtime_stop,runtime_close;
static request_fn runtime_request;
static take_fn runtime_take;
static release_fn runtime_release;
static join_fn runtime_join;
static parse_fn parse_line;
static struct nsa_runtime runtime;
static struct nsa_options options;
static uint16_t command_line[640];
static const struct nsm_message *messages[3];
typedef int(LM_CALL *controller_init_fn)(struct nsc_state *,uint32_t,const struct nsc_services *);
typedef int(LM_CALL *controller_message_fn)(struct nsc_state *,const struct nsm_message *);
typedef int(LM_CALL *controller_finish_fn)(struct nsc_state *);
typedef int(LM_CALL *gui_init_fn)(struct nsg_gui *,struct nsc_state *,void *);
typedef int(LM_CALL *gui_show_fn)(struct nsg_gui *,const struct nsc_dialog *,const uint16_t *,const uint16_t *);
typedef int(LM_CALL *gui_hide_fn)(struct nsg_gui *,const struct nsc_dialog *);
typedef int(LM_CALL *gui_close_fn)(struct nsg_gui *);
static struct nsc_state controller;
static struct nsg_gui gui;
static gui_show_fn gui_show;
static gui_hide_fn gui_hide;
static unsigned setting_writes;
static int gui_text(void *p,struct nsm_text t,uint16_t *out,uint32_t capacity) {
  (void)p;uint32_t step=t.encoding==NSM_UTF16LE?2:1;if(t.bytes/step>=capacity)return 0;
  for(uint32_t i=0;i<t.bytes/step;i++)out[i]=t.data[i*step];
  out[t.bytes/step]=0;return 1;
}
static int gui_read(void *p,const uint16_t *name,uint32_t key,uint32_t *out) {(void)p;(void)name;*out=key?1:7;return 1;}
static int gui_write(void *p,const uint16_t *name,uint32_t key,uint32_t value) {(void)p;(void)name;(void)key;(void)value;setting_writes++;return 1;}
static int gui_load(void *p,uint32_t *id,struct nsc_cart *c) {(void)p;*id=UINT32_MAX;unsigned char *b=(void *)c;for(unsigned i=0;i<sizeof(*c)*5;i++)b[i]=0;return 1;}
static int gui_save(void *p,uint32_t id,const struct nsc_cart *c,uint32_t flags) {(void)p;(void)id;(void)c;(void)flags;return 1;}
static int64_t gui_now(void *p) {(void)p;return 10000000;}
static int gui_display(void *p,const struct nsc_dialog *d,const uint16_t *name,const uint16_t *media) {return gui_show(p,d,name,media);}
static int gui_dismiss(void *p,const struct nsc_dialog *d) {return gui_hide(p,d);}
static int probe_gui(void *module) {
  controller_init_fn initialize=(controller_init_fn)GetProcAddress(module,"NSCInitialize");
  controller_message_fn dispatch=(controller_message_fn)GetProcAddress(module,"NSCMessage");
  controller_finish_fn finish=(controller_finish_fn)GetProcAddress(module,"NSCFinish");
  gui_init_fn initialize_gui=(gui_init_fn)GetProcAddress(module,"NSGInitialize");
  gui_close_fn close_gui=(gui_close_fn)GetProcAddress(module,"NSGClose");
  gui_show=(gui_show_fn)GetProcAddress(module,"NSGShow");gui_hide=(gui_hide_fn)GetProcAddress(module,"NSGHide");
  if(!initialize||!dispatch||!finish||!initialize_gui||!close_gui||!gui_show||!gui_hide)return 0;
  struct nsc_services services={&gui,gui_text,gui_read,gui_write,gui_load,gui_save,gui_now,gui_display,gui_dismiss,NULL,NULL};
  if(!initialize(&controller,123,&services)||!initialize_gui(&gui,&controller,GetModuleHandleW(NULL)))return 0;
  static struct nsm_message m;
  m.header.magic=0x534d4c5a;m.header.category=2;m.header.subcode=3;m.header.printer_id=123;m.fields=NSM_STATUS;m.status=41000;
  if(!dispatch(&controller,&m)||!gui.views[1].window)return 0;
  (void)SendMessageW(gui.views[1].window,0x111,2,0);
  if(!gui.views[33].window)return 0;
  (void)SendMessageW(gui.views[33].window,0x111,1005,0);
  if(gui.views[33].window||setting_writes!=2)return 0;
  (void)SendMessageW(gui.views[1].window,0x10,0,0);
  return !gui.views[1].window&&!controller.dialogs[1].active&&finish(&controller)&&close_gui(&gui);
}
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
  static const char dll[]="m1136_status_gui_partial.dll";
  if(n+sizeof(dll)>1024)return 0;
  for(unsigned i=0;i<sizeof(dll);i++)library_path[n+i]=(unsigned char)dll[i];
  return 1;
}
void nsg_probe_main(void) {
  void *module=NULL;uint32_t result=1;
  if(!load())goto end;
  module=LoadLibraryW(library_path);if(!module)goto end;
  runtime_open=(open_fn)GetProcAddress(module,"NSARuntimeOpen");
  runtime_take=(take_fn)GetProcAddress(module,"NSARuntimeTake");
  runtime_release=(release_fn)GetProcAddress(module,"NSARuntimeRelease");
  runtime_request=(request_fn)GetProcAddress(module,"NSARuntimeRequest");
  runtime_stop=(one_fn)GetProcAddress(module,"NSARuntimeStop");
  runtime_join=(join_fn)GetProcAddress(module,"NSARuntimeJoin");
  runtime_close=(one_fn)GetProcAddress(module,"NSARuntimeClose");
  parse_line=(parse_fn)GetProcAddress(module,"NSAParseLine");
  if(!runtime_open||!runtime_take||!runtime_release||!runtime_request||!runtime_stop||!runtime_join||!runtime_close||!parse_line)goto end;
  drained=CreateEventW(NULL,1,0,NULL);if(!drained)goto end;
  for(unsigned i=0;i<5000;i++)oem[i]=(unsigned char)(i*37);
  for(unsigned i=0;i<2;i++) {
    name(i,GetCurrentProcessId());
    servers[i].pipe=CreateNamedPipeW(paths[i],(i?1u:2u)|0x80000u,6,1,8192,8192,1000,NULL);
    if(servers[i].pipe==(void *)(intptr_t)-1) {servers[i].pipe=NULL;goto end;}
    servers[i].thread=CreateThread(NULL,0,i?output_server:input_server,&servers[i],0,&servers[i].id);
    if(!servers[i].thread)goto end;
  }
  uint32_t at=0;
  static const char input[]="inputPipe=",output[]=" outputPipe=",printer[]=" printerid=2309737967";
  for(unsigned i=0;input[i];i++)command_line[at++]=(unsigned char)input[i];
  for(unsigned i=0;names[0][i];i++)command_line[at++]=names[0][i];
  for(unsigned i=0;output[i];i++)command_line[at++]=(unsigned char)output[i];
  for(unsigned i=0;names[1][i];i++)command_line[at++]=names[1][i];
  for(unsigned i=0;printer[i];i++)command_line[at++]=(unsigned char)printer[i];
  command_line[at]=0;
  struct nsa_runtime_config config={0,5000,5000,5000,1000,5000};
  if(!parse_line(&options,command_line,NSA_CORRECTED_SPLIT)||!runtime_open(&runtime,&options,&config))goto end;
  for(unsigned i=0;i<3;i++) {
    if(WaitForSingleObject(runtime.ready,5000)||runtime_take(&runtime,&messages[i])!=NSA_LEASE)goto end;
  }
  if(!SetEvent(drained)||!runtime_join(&runtime,5000))goto end;
  /* Keep all leases across receiver termination: this checks copies survive
   * later frames, including document text and raw OEM data. */
  for(unsigned i=0;i<3;i++)if(!receive(NULL,messages[i]))goto end;
  if(callbacks!=3)goto end;
  const struct nsm_message *extra=NULL;
  if(runtime_take(&runtime,&extra)!=NSA_DONE||extra||!runtime_request(&runtime,6,7))goto end;
  for(unsigned i=0;i<3;i++)if(!runtime_release(&runtime,messages[i]))goto end;
  for(unsigned i=0;i<2;i++) {
    uint32_t code=259;
    if(WaitForSingleObject(servers[i].thread,5000)||!GetExitCodeThread(servers[i].thread,&code)||code)goto end;
  }
  if(!runtime_close(&runtime)||failure)goto end;
  if(!probe_gui(module))goto end;
  result=0;
end:
  if(drained)(void)SetEvent(drained);
  /* Failure is confined to this isolated process. Keep the DLL/code/buffers
   * resident if an actor or I/O completion cannot be confirmed. No forced
   * thread termination, uncertain replay, spooler or production handle use. */
  if(result)ExitProcess(1);
  for(unsigned i=0;i<2;i++)if(!CloseHandle(servers[i].thread))ExitProcess(1);
  if(!CloseHandle(drained)||!FreeLibrary(module))ExitProcess(1);
  static const char message[]="status GUI and pipe Windows probe passed\r\n";
  uint32_t actual=0;
  if(!WriteFile(GetStdHandle(-11),message,sizeof(message)-1,&actual,NULL)||actual!=sizeof(message)-1)ExitProcess(1);
  ExitProcess(0);
}
