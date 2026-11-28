/* SPDX-License-Identifier: GPL-2.0-or-later. Standalone partial status host. */
#include "status_runtime_win32.h"
#include "status_controller_win32.h"
#include "status_gui_win32.h"
static struct {struct nsa_options options;struct nsa_runtime receiver;struct nsc_state controller;struct nsc_win32 platform;struct nsg_gui gui;} app;
static int show(void *ctx,const struct nsc_dialog *d,const uint16_t *printer,const uint16_t *media) {return nsg_show(ctx,d,printer,media);}
static int hide(void *ctx,const struct nsc_dialog *d) {return nsg_hide(ctx,d);}
static const uint16_t *tail(const uint16_t *line) {
  if(!line)return NULL;
  if(*line=='"') {line++;while(*line&&*line!='"')line++;if(*line)line++;}
  else while(*line&&*line!=' '&&*line!='\t')line++;
  while(*line==' '||*line=='\t')line++;
  return line;
}
void nsc_application_main(void) {
  uint32_t result=1;int runtime_open=0,controller_open=0,gui_open=0,platform_open=0,ended=0;
  const uint16_t *arguments=tail(GetCommandLineW());
  if(!arguments||!nsa_parse_line(&app.options,arguments,NSA_CORRECTED_SPLIT))goto done;
  if(!nsc_win32_initialize(&app.platform,&app.gui,show,hide))goto done;
  platform_open=1;
  if(!nsc_initialize(&app.controller,app.options.printer_id,&app.platform.services))goto done;
  controller_open=1;
  if(!nsg_initialize(&app.gui,&app.controller,GetModuleHandleW(NULL)))goto done;
  gui_open=1;
  struct nsa_runtime_config config={0,5000,UINT32_MAX,1000,1000,5000};
  if(!nsa_runtime_open(&app.receiver,&app.options,&config))goto done;
  runtime_open=1;
  for(;;) {
    struct nsg_msg message;
    while(PeekMessageW(&message,NULL,0,0,1)) {
      if(message.message==0x12)goto orderly;
      int handled=0;
      for(unsigned i=0;i<34&&!handled;i++)if(app.gui.views[i].window)handled=IsDialogMessageW(app.gui.views[i].window,&message);
      if(!handled) {(void)TranslateMessage(&message);(void)DispatchMessageW(&message);}
    }
    if(app.controller.done)goto orderly;
    if(!ended)for(unsigned i=0;i<16;i++) {
      const struct nsm_message *m=NULL;int r=nsa_runtime_take(&app.receiver,&m);
      if(r==NSA_LEASE) {
        int applied=nsc_message(&app.controller,m);
        if(!nsa_runtime_release(&app.receiver,m)||!applied)goto done;
        if(app.controller.done)goto orderly;
      } else if(r==NSA_EMPTY)break;
      else if(r==NSA_DONE||r==NSA_STOPPED) {
        /* EOF is not fabricated into an EndDoc. Keep all visible alerts until
         * the user dismisses them; the host exits if none remain. */
        app.controller.ending=1;int visible=0;
        for(unsigned j=0;j<NSC_DIALOGS;j++)visible|=app.controller.dialogs[j].active!=0;
        if(!visible)goto orderly;
        ended=1;break;
      } else goto done;
    }
    void *event=app.receiver.ready;
    uint32_t waited=MsgWaitForMultipleObjectsEx(ended?0:1,ended?NULL:&event,UINT32_MAX,0x4ff,4);
    if(waited==UINT32_MAX)goto done;
  }
orderly:result=0;
done:
  if(runtime_open) {
    if(!nsa_runtime_stop(&app.receiver)||!nsa_runtime_join(&app.receiver,5000))result=1;
    if(!app.receiver.thread) {
      const struct nsm_message *m=NULL;
      while(nsa_runtime_take(&app.receiver,&m)==NSA_LEASE)if(!nsa_runtime_release(&app.receiver,m)) {result=1;break;}
      if(!nsa_runtime_close(&app.receiver))result=1;
    }
  }
  if(controller_open&&!nsc_finish(&app.controller))result=1;
  if(gui_open&&!nsg_close(&app.gui))result=1;
  if(platform_open&&!nsc_win32_close(&app.platform))result=1;
  if(result)(void)MessageBoxW(NULL,u"The printer status application could not complete its session.",u"Printer status",0x10);
  /* Every object/code reference remains resident through this process boundary
   * if any native I/O, window or cleanup result is unknown. */
  ExitProcess(result);
}
