/* SPDX-License-Identifier: GPL-2.0-or-later. Real host/controller/UI code,
 * synthetic runtime and operating-system boundary; no actual Windows UI. */
#include "status_runtime_win32.h"
#include "test_status_gui_fakes.h"
#include <setjmp.h>
void nsc_application_main(void);
static jmp_buf exited;
static uint32_t exit_code;
static struct {unsigned opens,stops,joins,closes,takes,releases,at,total,held,open_fail,join_fail,release_fail;struct nsa_runtime *owner;
  struct nsm_message messages[64];const struct nsm_message *leased;} art;
static uint16_t command[700];
const uint16_t *GetCommandLineW(void) {return command;}
void ExitProcess(uint32_t code) {exit_code=code;longjmp(exited,1);}
int nsa_runtime_open(struct nsa_runtime *r,const struct nsa_options *o,const struct nsa_runtime_config *c) {
  assert(r&&o&&c&&o->magic==NSA_OPTIONS_MAGIC&&o->has_input&&same(o->input_pipe,u"input")&&o->printer_id==123);
  assert(c->read_ms==UINT32_MAX&&c->join_ms==5000);art.opens++;art.owner=r;if(art.open_fail) {nct.last_error=5;return 0;}
  r->magic=NSA_RUNTIME_MAGIC;r->thread=(void *)(uintptr_t)55;r->ready=(void *)(uintptr_t)56;return 1;
}
int nsa_runtime_take(struct nsa_runtime *r,const struct nsm_message **m) {
  assert(r==art.owner&&r->magic==NSA_RUNTIME_MAGIC&&m);*m=NULL;art.takes++;
  if(art.held)return NSA_ERROR;
  if(art.at==art.total)return NSA_DONE;
  *m=&art.messages[art.at++];art.leased=*m;art.held=1;return NSA_LEASE;
}
int nsa_runtime_release(struct nsa_runtime *r,const struct nsm_message *m) {
  assert(r==art.owner&&art.held&&m==art.leased);art.releases++;if(art.release_fail)return 0;art.held=0;art.leased=NULL;return 1;
}
int nsa_runtime_stop(struct nsa_runtime *r) {assert(r==art.owner);art.stops++;r->stopping=1;return 1;}
int nsa_runtime_join(struct nsa_runtime *r,uint32_t ms) {assert(r==art.owner&&ms==5000);art.joins++;if(art.join_fail)return 0;r->thread=NULL;return 1;}
int nsa_runtime_close(struct nsa_runtime *r) {assert(r==art.owner&&!r->thread);art.closes++;if(art.held)return 0;r->magic=0;r->ready=NULL;return 1;}
static void frame(uint32_t category,uint32_t subcode,uint32_t status) {
  assert(art.total<64);struct nsm_message *m=&art.messages[art.total++];m->header=(struct nsm_header){0x534d4c5a,category,subcode,123,0};m->fields=NSM_STATUS;m->status=status;
}
int main(int argc,char **argv) {
  assert(argc==2);const char *which=argv[1];gui_reset();
  const uint16_t *line=u"\"C:\\A Folder\\m1136-status.exe\" inputPipe=input outputPipe=output printerid=123";
  for(unsigned i=0;line[i];i++)command[i]=line[i];
  if(!strcmp(which,"parse-fail")) {
    const uint16_t *prefix=u"app.exe inputPipe=";unsigned at=0;
    while(prefix[at]) {command[at]=prefix[at];at++;}
    for(unsigned i=0;i<256;i++)command[at++]='x';
    command[at]=0;
  }
  frame(0,0,0);static const unsigned char printer[]="Printer",port[]="USB001";
  art.messages[0].fields=NSM_PRINTER|NSM_PORT;art.messages[0].printer=(struct nsm_text){printer,7,NSM_ACP};art.messages[0].port=(struct nsm_text){port,6,NSM_ACP};
  frame(2,3,!strcmp(which,"persistent")?0x9e98:41000);
  if(!strcmp(which,"fairness")||!strcmp(which,"quit")||!strcmp(which,"wait-fail"))for(unsigned i=0;i<38;i++)frame(2,3,999999);
  if(strcmp(which,"eof"))frame(0,4,0);
  if(!strcmp(which,"open-fail"))art.open_fail=1;
  if(!strcmp(which,"join-fail"))art.join_fail=1;
  if(!strcmp(which,"release-fail"))art.release_fail=1;
  if(!strcmp(which,"wait-fail"))ngt.wait_fail=1;
  if(!strcmp(which,"quit"))ngt.quit_after_pumps=2;
  if(!setjmp(exited)) {nsc_application_main();assert(0);}
  unsigned failure=!strcmp(which,"parse-fail")||art.open_fail||art.join_fail||art.release_fail||ngt.wait_fail;
  assert(exit_code==failure&&!ngt.registered);
  if(!strcmp(which,"parse-fail"))assert(!art.opens&&!ngt.registrations);
  else if(art.open_fail)assert(art.opens==1&&!art.stops&&!art.closes);
  else if(art.join_fail)assert(art.stops==1&&art.joins==1&&!art.closes&&art.owner->thread);
  else if(art.release_fail)assert(art.releases==1&&art.held&&art.closes==1&&art.owner->magic);
  else assert(art.at==art.total&&art.releases==art.total&&art.closes==1&&!art.owner->magic);
  if(!strcmp(which,"fairness"))assert(ngt.waits>=2&&ngt.peeks>=3);
  if(!strcmp(which,"persistent")||!strcmp(which,"eof"))assert(ngt.waits>=1);
  printf("%s status application passed; synthetic runtime and GUI boundary only\n",which);return 0;
}
