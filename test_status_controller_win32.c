/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "test_status_controller_fakes.h"
static struct nsc_win32 platform;
static int show(void *ctx,const struct nsc_dialog *d,const uint16_t *p,const uint16_t *m) {(void)ctx;(void)d;(void)p;(void)m;return 1;}
static int hide(void *ctx,const struct nsc_dialog *d) {(void)ctx;(void)d;return 1;}
static struct {unsigned writes,reads,write_fail,read_fail;uint32_t bytes,at;char reply[2048];} e;
static int ewrite(void *ctx,const void *p,uint32_t n,uint32_t *actual) {
  assert(ctx==&e&&p&&n);e.writes++;e.at=0;*actual=n;return !e.write_fail;
}
static int eread(void *ctx,void *p,uint32_t n,uint32_t *actual) {
  assert(ctx==&e&&p&&n==4096);e.reads++;
  if(e.read_fail)return 0;
  uint32_t k=e.bytes-e.at;if(k>17)k=17;memcpy(p,e.reply+e.at,k);e.at+=k;*actual=k;return 1;
}
static void eresponse(unsigned status,const char *body) {
  int n=snprintf(e.reply,sizeof(e.reply),"HTTP/1.1 %u Test\r\nContent-Type: application/xml\r\nContent-Length: %zu\r\n\r\n%s",status,strlen(body),body);
  assert(n>0&&(size_t)n<sizeof(e.reply));e.bytes=(uint32_t)n;
}
int main(int argc,char **argv) {
  assert(argc==2);const char *which=argv[1];nct_reset();assert(nsc_win32_initialize(&platform,NULL,show,hide));
  const struct nsc_services *v=&platform.services;uint32_t value=999;
  if(!strncmp(which,"ews-",4)) {
    struct nse_transport transport={&e,ewrite,eread};
    assert(!nsc_win32_ews(NULL,&transport)&&!nsc_win32_ews(&platform,NULL));
    assert(nsc_win32_ews(&platform,&transport)&&!nsc_win32_ews(&platform,&transport));
    static const char prefix[]="<c:ConsumableInfo xmlns:c='http://www.hp.com/schemas/imaging/con/ledm/consumableconfigdyn/2007/11/19' xmlns:d='http://www.hp.com/schemas/imaging/con/dictionaries/1.0/'><d:SerialNumber>";
    char xml[1024];const char *id=!strcmp(which,"ews-query-existing")?"456":!strcmp(which,"ews-zero")?"0":"789";
    int n=snprintf(xml,sizeof(xml),"%s%s</d:SerialNumber></c:ConsumableInfo>",prefix,id);assert(n>0&&(size_t)n<sizeof(xml));
    eresponse(200,xml);
    struct nsc_state controller={0};assert(nsc_initialize(&controller,123,v));
    struct nsm_message message={0};message.header=(struct nsm_header){0x534d4c5a,0,1,123,0};
    if(!strcmp(which,"ews-missing"))eresponse(200,"<r/>");
    if(!strcmp(which,"ews-query-fail"))eresponse(200,"<bad>");
    if(!strcmp(which,"ews-write-fail"))e.write_fail=1;
    if(!strcmp(which,"ews-read-fail"))e.read_fail=1;
    if(!strcmp(which,"ews-history-fail"))nct.reg_write_fail=1;
    if(!strcmp(which,"ews-query-existing")) {
      struct nsc_cart records[5]={0};records[0].id=456;records[0].flags[1]=1;records[0].due0=99;
      assert(nsc_cart_encode(nct.data,280,records));
    }
    if(!strcmp(which,"ews-cancel")||!strcmp(which,"ews-cancel-fail")) {
      eresponse(!strcmp(which,"ews-cancel")?202:403,"");message.header.category=2;message.header.subcode=19;
    }
    int r=nsc_message(&controller,&message);
    if(!strcmp(which,"ews-history-fail"))assert(!r&&controller.blocked&&nct.current==456);
    else assert(r);
    assert(e.writes==1);
    if(!strcmp(which,"ews-query-fail")||!strcmp(which,"ews-write-fail")||!strcmp(which,"ews-read-fail")||!strcmp(which,"ews-cancel-fail")) {
      assert(platform.ews_failed&&controller.missing_effects&& !controller.blocked);
      unsigned before=e.reads;assert(nsc_message(&controller,&message)&&e.writes==1&&e.reads==before);
      if(e.write_fail)assert(!e.reads);
    } else if(!strcmp(which,"ews-query")||!strcmp(which,"ews-repeat-success")||!strcmp(which,"ews-query-existing")) {
      assert(!controller.missing_effects&&controller.current_cart==(uint32_t)strtoul(id,NULL,10)&&nct.current==controller.current_cart);
      struct nsc_cart records[5];assert(nsc_cart_decode(records,nct.data,280,4));assert(records[0].id==nct.current);
      if(!strcmp(which,"ews-query-existing"))assert(records[0].flags[1]==1&&records[0].due0==99&&nct.reg_sets==1);
      if(!strcmp(which,"ews-repeat-success"))assert(nsc_message(&controller,&message)&&e.writes==2);
    } else if(!strcmp(which,"ews-zero")||!strcmp(which,"ews-missing"))assert(!controller.missing_effects&&nct.current==456&&!nct.reg_sets);
    else if(!strcmp(which,"ews-cancel"))assert(!controller.missing_effects&&!platform.ews_failed);
    else if(strcmp(which,"ews-history-fail"))assert(0);
  } else if(!strncmp(which,"read",4)) {
    if(!strcmp(which,"read-missing"))nct.query_error=2;
    if(!strcmp(which,"read-open-fail"))nct.open_fail=1;
    if(!strcmp(which,"read-query-fail"))nct.query_error=5;
    if(!strcmp(which,"read-type"))nct.type=1;
    if(!strcmp(which,"read-size"))nct.needed=8;
    if(!strcmp(which,"read-close-fail"))nct.printer_close_fail=1;
    int r=v->read(v->context,u"Printer",0,&value);
    if(nct.printer_close_fail) {assert(r==-1&&platform.blocked&&platform.printer&&!nsc_win32_close(&platform));unsigned n=nct.opens;assert(v->read(v->context,u"Printer",0,&value)==-1&&nct.opens==n);goto done;}
    if(nct.open_fail)assert(r==0&&nct.closes==0);
    else {assert(nct.closes==1&&!platform.printer);if(!strcmp(which,"read"))assert(r==1&&value==7);else assert(r==(nct.query_error==2?2:-1)&&value==999);}
  } else if(!strncmp(which,"write",5)) {
    if(!strcmp(which,"write-fail"))nct.write_error=5;
    if(!strcmp(which,"write-close-fail"))nct.printer_close_fail=1;
    int r=v->write(v->context,u"Printer",0,3);
    assert(!!r==!(nct.write_error||nct.printer_close_fail));
    if(nct.printer_close_fail) {assert(platform.blocked&&platform.printer&&!nsc_win32_close(&platform));goto done;}
    assert(nct.closes==1&&nct.mask==(nct.write_error?7u:3u));
  } else if(!strncmp(which,"cart",4)) {
    struct nsc_cart carts[5]={0};uint32_t id=0;
    if(!strcmp(which,"cart-version"))nct.version=3;
    if(!strcmp(which,"cart-size"))nct.data_bytes=281;
    if(!strcmp(which,"cart-missing"))nct.reg_exists=0;
    if(!strcmp(which,"cart-close-fail"))nct.reg_close_fail=1;
    int r=v->load(v->context,&id,carts);
    if(nct.reg_close_fail) {assert(r==-1&&platform.blocked&&platform.key&&!nsc_win32_close(&platform));goto done;}
    assert(r==(!strcmp(which,"cart-version")||!strcmp(which,"cart-size")||!strcmp(which,"cart-missing")?0:1));
    assert(id==(!nct.reg_exists?UINT32_MAX:456u));
    if(!strcmp(which,"cart-save")||!strcmp(which,"cart-save-fail")) {
      carts[0].id=123;carts[0].due2=123456789;
      if(!strcmp(which,"cart-save-fail"))nct.reg_write_fail=2;
      r=v->save(v->context,123,carts,3);assert(!!r==!nct.reg_write_fail&&nct.current==123);
      if(r) {assert(nct.reg_sets==3);struct nsc_cart decoded[5];assert(nsc_cart_decode(decoded,nct.data,280,4)&&decoded[0].due2==123456789);}
      else assert(nct.reg_sets==2&&!platform.key&&!platform.blocked);
    }
  } else if(!strcmp(which,"acp")||!strcmp(which,"utf16")||!strcmp(which,"text-limit")) {
    static const unsigned char raw[]={0x2d,0x4e,0x87,0x65};uint16_t out[16];
    struct nsm_text t={!strcmp(which,"acp")?(const unsigned char *)"Printer":raw,!strcmp(which,"acp")?7u:4u,!strcmp(which,"acp")?NSM_ACP:NSM_UTF16LE};
    int r=v->text(v->context,t,out,!strcmp(which,"text-limit")?2:16);
    if(!strcmp(which,"text-limit"))assert(!r);else if(t.encoding==NSM_ACP)assert(r&&same(out,u"Printer"));else assert(r&&out[0]==0x4e2d&&out[1]==0x6587&&!out[2]);
  } else if(!strcmp(which,"time")) {assert(v->now(v->context)==10000000);nct.ticks=UINT64_C(116444736000000000)-10000000;assert(v->now(v->context)==-1);}
  else if(!strcmp(which,"invalid"))assert(!nsc_win32_initialize(NULL,NULL,show,hide)&&!nsc_win32_initialize(&platform,NULL,show,hide));
  else assert(0);
  assert(nsc_win32_close(&platform)&&!platform.magic);
done:printf("%s status Windows services passed; synthetic APIs only\n",which);return 0;
}
