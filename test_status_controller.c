/* SPDX-License-Identifier: GPL-2.0-or-later. Controller effects model. */
#include "status_controller.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct nsc_state state;
static struct {unsigned shows,hides,saves,mask_read,status_read,read_result,save_fail,show_fail,hide_fail,text_fail,write_fail,writes,reentry,query,cancel;
  uint32_t id,mask,enabled;int64_t now;struct nsc_cart carts[5];struct nsc_dialog shown;} f;
static int text(void *p,struct nsm_text t,uint16_t *out,uint32_t n) {
  (void)p;if(f.text_fail)return 0;uint32_t step=t.encoding==NSM_UTF16LE?2:1;if(t.bytes/step>=n)return 0;
  for(uint32_t i=0;i<t.bytes/step;i++)out[i]=t.data[step*i];
  out[t.bytes/step]=0;return 1;
}
static int read_setting(void *p,const uint16_t *name,uint32_t key,uint32_t *out) {(void)p;(void)name;if(key==0) {f.mask_read++;*out=f.mask;}else {f.status_read++;*out=f.enabled;}return (int)f.read_result;}
static int write_setting(void *p,const uint16_t *name,uint32_t key,uint32_t value) {(void)p;(void)name;if(++f.writes==f.write_fail)return 0;if(key==0)f.mask=value;else f.enabled=value;return 1;}
static int load(void *p,uint32_t *id,struct nsc_cart *carts) {(void)p;*id=f.id;memcpy(carts,f.carts,sizeof(f.carts));return 1;}
static int save(void *p,uint32_t id,const struct nsc_cart *carts,uint32_t flags) {(void)p;f.saves++;if(f.save_fail)return 0;if(flags&NSC_CURRENT)f.id=id;if(flags&NSC_HISTORY)memcpy(f.carts,carts,sizeof(f.carts));return 1;}
static int64_t now(void *p) {(void)p;return f.now;}
static int show(void *p,const struct nsc_dialog *d,const uint16_t *name,const uint16_t *media) {(void)p;(void)name;(void)media;f.shows++;f.shown=*d;if(f.reentry)assert(!nsc_message(&state,NULL));return !f.show_fail;}
static int hide(void *p,const struct nsc_dialog *d) {(void)p;assert(d->active);f.hides++;return !f.hide_fail;}
static int query(void *p,const uint16_t *name,uint32_t *id) {(void)p;(void)name;f.query++;*id=0;return 1;}
static int cancel(void *p,const uint16_t *name) {(void)p;(void)name;f.cancel++;return 1;}
static struct nsm_message event(uint32_t cat,uint32_t code,uint32_t status) {
  struct nsm_message m={0};m.header=(struct nsm_header){0x534d4c5a,cat,code,123,0};m.fields=NSM_STATUS;m.status=status;return m;
}
static void status(uint32_t code) {struct nsm_message m=event(2,3,code);assert(nsc_message(&state,&m));}
int main(int argc,char **argv) {
  assert(argc==2);const char *which=argv[1];f.id=456;f.now=10000000;f.mask=7;f.enabled=1;f.read_result=1;
  f.carts[0].id=f.id;f.carts[0].first=1;
  struct nsc_services services={NULL,text,read_setting,write_setting,load,save,now,show,hide,query,cancel};
  assert(nsc_initialize(&state,123,&services));
  if(!strncmp(which,"route-",6)) {
    unsigned code=0,type=0,automatic=0;assert(sscanf(which+6,"%u-%u-%u",&code,&type,&automatic)==3);
    status(code);assert(f.shows==1&&f.shown.type==type&&f.shown.autoclose==automatic);goto done;
  }
  if(!strcmp(which,"invalid")) {assert(!nsc_initialize(NULL,1,&services)&&!nsc_initialize(&state,1,&services)&&!nsc_message(&state,NULL));goto done;}
  if(!strcmp(which,"codec")) {
    unsigned char bytes[280],again[280];for(unsigned i=0;i<280;i++)bytes[i]=(unsigned char)(i*37);
    struct nsc_cart carts[5];assert(nsc_cart_decode(carts,bytes,280,4)&&nsc_cart_encode(again,280,carts)&&!memcmp(bytes,again,280));
    assert(!nsc_cart_decode(carts,bytes,279,4)&&!nsc_cart_decode(carts,bytes,280,3)&&!nsc_cart_encode(again,279,carts));goto done;
  }
  if(!strcmp(which,"init-names")||!strcmp(which,"mask-missing")||!strcmp(which,"mask-open-fail")||!strcmp(which,"mask-query-fail")||!strcmp(which,"text-fail")) {
    struct nsm_message m=event(0,0,0);static const unsigned char p[]="Printer",port[]="USB001";
    m.fields=NSM_PRINTER|NSM_PORT;m.printer=(struct nsm_text){p,7,NSM_ACP};m.port=(struct nsm_text){port,6,NSM_ACP};
    if(!strcmp(which,"mask-missing"))f.read_result=2;
    if(!strcmp(which,"mask-open-fail"))f.read_result=0;
    if(!strcmp(which,"mask-query-fail"))f.read_result=(unsigned)-1;
    if(!strcmp(which,"text-fail")) {f.text_fail=1;assert(!nsc_message(&state,&m)&&state.blocked&&!f.query);goto done;}
    f.mask=3;assert(nsc_message(&state,&m)&&state.printer[0]=='P'&&state.port[0]=='U'&&f.query==1);
    assert(state.mask==(!strcmp(which,"mask-query-fail")?0u:!strcmp(which,"init-names")?3u:7u));goto done;
  }
  if(!strcmp(which,"disabled")) {f.enabled=0;status(41000);assert(!f.shows&&state.suppressed==1);goto done;}
  if(!strcmp(which,"mask-all-off"))state.mask=0;
  if(!strcmp(which,"mask-info-off"))state.mask=1;
  if(!strcmp(which,"mask-errors-off"))state.mask=6;
  if(!strncmp(which,"mask-",5)) {status(!strcmp(which,"mask-info-off")?0x283c:41000);assert(!f.shows);goto done;}
  if(!strcmp(which,"wrong-printer")) {struct nsm_message m=event(2,3,41000);m.header.printer_id=124;assert(nsc_message(&state,&m)&&!f.status_read&&!f.shows);goto done;}
  if(!strcmp(which,"serial")||!strcmp(which,"serial-evict")) {
    if(!strcmp(which,"serial-evict"))for(unsigned i=0;i<5;i++) {f.carts[i].id=100+i;f.carts[i].first=1000-(int)i*100;}
    struct nsm_message m=event(2,11,0);m.fields=NSM_BLACK_SN;m.black_sn=789;assert(nsc_message(&state,&m)&&f.id==789&&!f.shows);
    unsigned at=!strcmp(which,"serial-evict")?4:1;assert(f.carts[at].id==789&&f.carts[at].first==f.now);goto done;
  }
  if(!strcmp(which,"serial-save-fail")) {f.save_fail=1;struct nsm_message m=event(2,11,0);m.fields=NSM_BLACK_SN;m.black_sn=789;assert(!nsc_message(&state,&m)&&state.blocked&&!f.shows);goto done;}
  if(!strcmp(which,"cooldown")||!strcmp(which,"cooldown-boundary")) {
    f.carts[0].due0=f.now+(!strcmp(which,"cooldown")?1:0);status(0x27e1);assert(!f.shows);f.now+=2;status(0x27e1);
    assert(f.shows==1&&f.carts[0].due0==f.now+1209600);goto done;
  }
  if(!strcmp(which,"flag-suppress")) {f.carts[0].flags[0]=1;status(0x2910);assert(!f.shows);goto done;}
  if(!strcmp(which,"genuine-suppress")) {f.carts[0].flags[2]=1;status(1);assert(!f.shows);goto done;}
  if(!strcmp(which,"missing-cart")) {f.id=UINT32_MAX;status(0x27e1);assert(!f.shows);goto done;}
  if(!strcmp(which,"device-cancel")) {struct nsm_message m=event(2,19,0);assert(nsc_message(&state,&m)&&f.cancel==1);goto done;}
  if(!strcmp(which,"unknown")) {status(0xffffffff);assert(!f.shows);goto done;}
  if(!strcmp(which,"settings")||!strcmp(which,"settings-partial")) {
    if(!strcmp(which,"settings-partial"))f.write_fail=2;
    int r=nsc_settings(&state,5,0);assert(!!r==!f.write_fail&&state.mask==5&&f.mask==5&&f.enabled==(f.write_fail?1u:0u)&&!state.blocked);goto done;
  }
  if(!strcmp(which,"show-fail")) {f.show_fail=1;struct nsm_message m=event(2,3,41000);assert(!nsc_message(&state,&m)&&state.blocked&&state.dialogs[1].active);assert(nsc_finish(&state));goto done;}
  if(!strcmp(which,"hide-fail")) {status(41000);f.hide_fail=1;assert(!nsc_finish(&state)&&state.blocked&&state.dialogs[1].active);goto done;}
  status(41000);
  if(!strcmp(which,"dedupe")) {status(41001);assert(f.shows==1&&state.suppressed==1);}
  else if(!strcmp(which,"end-auto")) {struct nsm_message m=event(0,4,0);assert(nsc_message(&state,&m)&&state.done&&f.hides==1);}
  else if(!strcmp(which,"end-persistent")) {
    status(0x9e98);struct nsm_message m=event(0,4,0);assert(nsc_message(&state,&m)&&!state.done&&f.hides==1);
    assert(nsc_dismiss(&state,5,state.dialogs[5].generation)&&state.done);
  } else if(!strcmp(which,"stale-dismiss")) {assert(!nsc_dismiss(&state,1,0)&&state.dialogs[1].active&&!state.blocked);}
  else if(!strcmp(which,"dismiss"))assert(nsc_dismiss(&state,1,state.dialogs[1].generation)&&!state.dialogs[1].active&&!state.done);
  else assert(0);
done:printf("%s status controller passed\n",which);return 0;
}
