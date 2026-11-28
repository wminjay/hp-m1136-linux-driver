/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "test_status_gui_fakes.h"
static struct nsg_gui gui;
static struct nsc_state controller;
static struct nsc_win32 platform;
static int show(void *p,const struct nsc_dialog *d,const uint16_t *n,const uint16_t *m) {return nsg_show(p,d,n,m);}
static int hide(void *p,const struct nsc_dialog *d) {return nsg_hide(p,d);}
static struct nsm_message status(void) {struct nsm_message m={0};m.header=(struct nsm_header){0x534d4c5a,2,3,123,0};m.fields=NSM_STATUS;m.status=41000;return m;}
int main(int argc,char **argv) {
  assert(argc==2);const char *which=argv[1];gui_reset();
  assert(nsc_win32_initialize(&platform,&gui,show,hide)&&nsc_initialize(&controller,123,&platform.services));
  if(!strcmp(which,"register-fail"))ngt.register_fail=1;
  int initialized=nsg_initialize(&gui,&controller,(void *)(uintptr_t)9);
  if(ngt.register_fail) {assert(!initialized&&!gui.magic&&!gui.registered&&!ngt.registered);goto done;}
  assert(initialized&&gui.registered);
  if(!strcmp(which,"invalid")) {assert(!nsg_initialize(&gui,&controller,(void *)(uintptr_t)9)&&!nsg_show(&gui,NULL,u"",u""));goto cleanup;}
  if(!strcmp(which,"create-fail"))ngt.create_fail=1;
  if(!strcmp(which,"child-fail"))ngt.child_fail=3;
  if(!strcmp(which,"userdata-fail"))ngt.set_fail=1;
  struct nsm_message m=status();
  if(!strcmp(which,"media")) {static const unsigned char paper[]="A4";m.fields|=NSM_MEDIA;m.media=(struct nsm_text){paper,2,NSM_ACP};}
  int applied=nsc_message(&controller,&m);
  if(ngt.create_fail||ngt.child_fail||ngt.set_fail) {
    assert(!applied&&controller.blocked&&!gui.views[1].window);ngt.set_fail=0;assert(nsc_finish(&controller));goto cleanup;
  }
  assert(applied&&controller.dialogs[1].active&&gui.views[1].window&&ngt.creates==4);
  if(!strcmp(which,"media")) {assert(gui.views[1].text[0]=='L');assert(gui.views[1].controls[0]);}
  if(!strcmp(which,"destroy-fail")) {
    ngt.destroy_fail=1;assert(!nsc_finish(&controller)&&controller.blocked&&gui.views[1].quarantined);
    unsigned n=ngt.destroys;assert(!nsg_close(&gui)&&ngt.destroys==n&&gui.registered);goto done;
  }
  if(!strcmp(which,"destroy-observed"))ngt.destroy_false_after_notify=1;
  if(!strcmp(which,"settings")||!strcmp(which,"settings-fail")) {
    (void)SendMessageW(gui.views[1].window,0x111,2,0);assert(gui.views[33].window);
    void *settings=gui.views[33].window;
    (void)SendMessageW(settings,0x111,2,0);assert(gui.views[33].window==settings);
    (void)SendMessageW(gui.views[33].controls[1],0xf1,0,0);
    (void)SendMessageW(gui.views[33].controls[3],0xf1,0,0);
    if(!strcmp(which,"settings-fail"))nct.write_error=5;
    (void)SendMessageW(settings,0x111,1005,0);
    if(nct.write_error) {assert(gui.views[33].window&&nct.boxes==1&&nct.mask==7);(void)SendMessageW(settings,0x10,0,0);}
    else assert(!gui.views[33].window&&nct.mask==3&&!nct.enabled);
  }
  if(!strcmp(which,"end-auto")) {m.header.category=0;m.header.subcode=4;assert(nsc_message(&controller,&m)&&controller.done&&!gui.views[1].window);}
  else {(void)SendMessageW(gui.views[1].window,0x10,0,0);assert(!gui.views[1].window&&!controller.dialogs[1].active);}
cleanup:
  assert(nsc_finish(&controller));
  if(!strcmp(which,"unregister-fail")) {ngt.unregister_fail=1;assert(!nsg_close(&gui)&&gui.registered);goto done;}
  assert(nsg_close(&gui)&&!gui.magic&&!ngt.registered&&nsc_win32_close(&platform));
done:printf("%s status native GUI passed; synthetic callbacks only\n",which);return 0;
}
