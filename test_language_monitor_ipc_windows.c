/* SPDX-License-Identifier: GPL-2.0-or-later. Local IPC smoke probe; no printer.
 */
#include "language_monitor_ipc.h"
LM_IMPORT void *LM_CALL LoadLibraryW(const uint16_t *);
LM_IMPORT int LM_CALL FreeLibrary(void *);
LM_IMPORT void LM_CALL ExitProcess(uint32_t);
LM_IMPORT void *LM_CALL GetStdHandle(uint32_t);
LM_IMPORT uint32_t LM_CALL GetCurrentProcessId(void);
LM_IMPORT void *LM_CALL CreateFileA(const char *,uint32_t,uint32_t,void *,uint32_t,uint32_t,void *);
LM_IMPORT int LM_CALL SetNamedPipeHandleState(void *,const uint32_t *,uint32_t *,uint32_t *);
LM_IMPORT int LM_CALL WaitNamedPipeA(const char *,uint32_t);
LM_IMPORT int LM_CALL ReadFile(void *,void *,uint32_t,uint32_t *,void *);
typedef int(LM_CALL *header_fn)(void *, uint32_t, uint32_t, uint32_t, uint32_t);
typedef int(LM_CALL *init_fn)(struct lmi_state *, const char *,
                              const struct lmi_config *);
typedef int(LM_CALL *stop_fn)(struct lmi_state *, uint32_t);
typedef int(LM_CALL *close_fn)(struct lmi_state *);
static struct lmi_state state;
static struct lmn_port port;
static struct lmi_binding binding;
static struct lmi_overlapped read_io;
static unsigned char read_bytes[1044];
static uint32_t read_count, read_pending;
static void *client, *read_event, *all_done;
/* Freestanding aggregate copies must not add a CRT DLL dependency. */
void *memcpy(void *output,const void *input,size_t bytes) {
  volatile unsigned char *d=output;const volatile unsigned char *s=input;
  for(size_t i=0;i<bytes;i++)d[i]=s[i];return output;
}
typedef int(LM_CALL *port_init_fn)(struct lmn_port *,const char *,const struct lmn_config *);
typedef int(LM_CALL *port_close_fn)(struct lmn_port *);
typedef int(LM_CALL *attach_fn)(struct lmi_binding *,struct lmi_state *,struct lmn_port *,const struct lmp_effects *,struct lmp_effects *);
typedef int(LM_CALL *release_fn)(struct lmi_binding *);
typedef int(LM_CALL *context_fn)(struct lmi_binding *,const uint16_t *,const uint16_t *,uint32_t);
static int read_exact(uint32_t bytes) {
  if(read_pending||bytes>sizeof(read_bytes)||!ResetEvent(read_event))return 0;
  read_io=(struct lmi_overlapped){0};read_io.event=read_event;read_pending=1;
  int result=ReadFile(client,read_bytes,bytes,&read_count,&read_io);
  if(!result&&GetLastError()!=997) {read_pending=0;return 0;}
  if(!result&&WaitForSingleObject(read_event,5000)!=0) {
    (void)CancelIo(client);(void)WaitForSingleObject(read_event,5000);
  }
  uint32_t done=0;
  if(!GetOverlappedResult(client,&read_io,&done,0)) {
    uint32_t error=GetLastError();
    if(error!=996&&error!=6&&error!=87)read_pending=0;
    return 0;
  }
  read_pending=0;return done==bytes;
}
static int context_probe(void *module,const char *name,header_fn header) {
  port_init_fn init=(port_init_fn)GetProcAddress(module,"M1136LMSystemPortInit");
  port_close_fn close=(port_close_fn)GetProcAddress(module,"M1136LMSystemPortClose");
  attach_fn attach=(attach_fn)GetProcAddress(module,"M1136LMIpcAttach");
  release_fn release=(release_fn)GetProcAddress(module,"M1136LMIpcRelease");
  context_fn context=(context_fn)GetProcAddress(module,"M1136LMIpcContext");
  int pass=0;
  if(!init||!close||!attach||!release||!context)return 0;
  all_done=CreateEventW(NULL,1,0,NULL);read_event=CreateEventW(NULL,1,0,NULL);
  if(!all_done||!read_event)goto done;
  struct lmn_config config={0};config.os_major=6;config.port_id=0x98765432;config.all_done=all_done;
  if(!init(&port,"Printer fixture",&config))goto done;
  struct lmp_effects delegate={0},effects;
  if(!attach(&binding,&state,&port,&delegate,&effects))goto done;
  port.notifications=1;
  if(context(&binding,u"USB001",u"Printer",7)<=0)goto done;
  char pipe[256]="\\\\.\\pipe\\";uint32_t at=9;
  for(uint32_t i=0;name[i];i++)pipe[at++]=name[i];pipe[at]=0;
  if(!WaitNamedPipeA(pipe,5000))goto done;
  client=CreateFileA(pipe,0x80000100u,0,NULL,3,0x40000000u,NULL);
  if(client==(void *)(intptr_t)-1) {client=NULL;goto done;}
  uint32_t mode=2;
  if(!SetNamedPipeHandleState(client,&mode,NULL,NULL)||!read_exact(20))goto done;
  unsigned char expected_header[20];
  if(!header(expected_header,0,1,0x98765432,34))goto done;
  for(uint32_t i=0;i<20;i++)if(read_bytes[i]!=expected_header[i])goto done;
  if(!read_exact(34))goto done;
  const uint16_t *names[2]={u"USB001",u"Printer"};at=0;
  for(unsigned i=0;i<2;i++) {
    uint32_t j=0;do {
      uint16_t ch=names[i][j++];
      if(read_bytes[at++]!=(unsigned char)ch||read_bytes[at++]!=(unsigned char)(ch>>8))goto done;
    }while(names[i][j-1]);
  }
  for(unsigned i=0;i<4;i++)if(read_bytes[at++])goto done;
  pass=at==34;
done:
  if(client&&!read_pending) {if(!CloseHandle(client))pass=0;else client=NULL;}
  if(read_event&&!read_pending) {if(!CloseHandle(read_event))pass=0;else read_event=NULL;}
  if(port.magic) {if(!close(&port))pass=0;}
  if(binding.magic) {if(!release(&binding))pass=0;}
  if(all_done&&!port.magic) {if(!CloseHandle(all_done))pass=0;else all_done=NULL;}
  return pass;
}
void lm_probe_main(void) {
  void *module = LoadLibraryW(L"m1136_language_monitor_ipc_v2_partial.dll");
  if (!module) {
    ExitProcess(2);
    return;
  }
  header_fn header = (header_fn)GetProcAddress(module, "M1136LMIpcHeader");
  init_fn init = (init_fn)GetProcAddress(module, "M1136LMIpcInit");
  stop_fn stop = (stop_fn)GetProcAddress(module, "M1136LMIpcStop");
  close_fn close = (close_fn)GetProcAddress(module, "M1136LMIpcClose");
  int pass = header && init && stop && close;
  if (pass) {
    unsigned char bytes[20];
    const unsigned char expected[20] = {0x5a, 0x4c, 0x4d, 0x53, 2, 0,    0,
                                        0,    18,   0,    0,    0, 0x32, 0x54,
                                        0x76, 0x98, 4,    0,    0, 0};
    pass = header(bytes, 2, 18, 0x98765432, 4);
    for (uint32_t i = 0; i < 20; i++)
      if (bytes[i] != expected[i])
        pass = 0;
    pass = pass && !init(NULL, NULL, NULL) && GetLastError() == 87;
    char name[] = "m1136-local-probe-00000000";
    uint32_t pid = GetCurrentProcessId();
    for (uint32_t i = 0; i < 8; i++)
      name[18 + i] = "0123456789abcdef"[(pid >> (28 - 4 * i)) & 15];
    struct lmi_config config = {100, 100, 5000};
    pass = pass && init(&state, name, &config);
    if (state.magic == LMI_MAGIC) {
      pass = context_probe(module,name,header) && pass;
      pass = stop(&state, 5000) && pass;
      pass = close(&state) && pass;
    }
  }
  if (state.magic)
    pass =
        0; /* Retain resident code if the owner could not confirm shutdown. */
  else if (!FreeLibrary(module))
    pass = 0;
  const char *message = pass ? "local IPC probe passed; no printer used\n"
                             : "local IPC probe failed\n";
  uint32_t n = 0, written = 0;
  while (message[n])
    n++;
  (void)WriteFile(GetStdHandle((uint32_t)-11), message, n, &written, NULL);
  ExitProcess(pass ? 0 : 1);
}
