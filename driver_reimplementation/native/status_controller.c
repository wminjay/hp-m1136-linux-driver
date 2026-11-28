/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "status_controller.h"
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static void copy(void *p,const void *q,size_t n) {unsigned char *d=p;const unsigned char *s=q;for(size_t i=0;i<n;i++)d[i]=s[i];}
static uint32_t word(const unsigned char *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static int64_t time_value(const unsigned char *p) {uint64_t n=word(p)|(uint64_t)word(p+4)<<32;return n>INT64_MAX?-(int64_t)(UINT64_MAX-n)-1:(int64_t)n;}
static void put(unsigned char *p,uint32_t n) {for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(n>>(8*i));}
static void put_time(unsigned char *p,int64_t n) {uint64_t v=(uint64_t)n;put(p,(uint32_t)v);put(p+4,(uint32_t)(v>>32));}
static int fail(struct nsc_state *s,uint32_t code,int fatal) {if(s) {s->error=code;if(fatal)s->blocked=1;}return 0;}
static int enter(struct nsc_state *s,int cleanup) {
  if(!s||s->magic!=NSC_MAGIC)return fail(s,87,0);
  if(s->busy||(!cleanup&&(s->blocked||s->done)))return fail(s,5023,0);
  s->busy=1;return 1;
}
static void completed(struct nsc_state *s) {
  if(!s->ending)return;
  for(unsigned i=0;i<NSC_DIALOGS;i++)if(s->dialogs[i].active)return;
  s->done=1;
}
int LM_CALL nsc_cart_decode(struct nsc_cart *out,const void *buffer,uint32_t bytes,uint32_t version) {
  if(!out||!buffer||bytes!=NSC_HISTORY_BYTES||version!=4)return 0;
  const unsigned char *p=buffer;
  for(unsigned i=0;i<5;i++,p+=56) {
    out[i].id=word(p);out[i].reserved=word(p+4);out[i].first=time_value(p+8);out[i].due0=time_value(p+16);
    for(unsigned j=0;j<4;j++)out[i].flags[j]=word(p+24+4*j);
    out[i].due1=time_value(p+40);out[i].due2=time_value(p+48);
  }
  return 1;
}
int LM_CALL nsc_cart_encode(void *buffer,uint32_t bytes,const struct nsc_cart *in) {
  if(!buffer||!in||bytes<NSC_HISTORY_BYTES)return 0;
  unsigned char *p=buffer;
  for(unsigned i=0;i<5;i++,p+=56) {
    put(p,in[i].id);put(p+4,in[i].reserved);put_time(p+8,in[i].first);put_time(p+16,in[i].due0);
    for(unsigned j=0;j<4;j++)put(p+24+4*j,in[i].flags[j]);
    put_time(p+40,in[i].due1);put_time(p+48,in[i].due2);
  }
  return 1;
}
int LM_CALL nsc_route(uint32_t status,uint32_t subcode,struct nsc_dialog *d) {
  if(!d)return 0;
  zero(d,sizeof(*d));d->status=status;d->subcode=subcode;d->autoclose=1;uint32_t t=UINT32_MAX;
  if(status>=0xa08c&&status<=0xa0ef)t=0;
  else if((status>=41000&&status<=0xa08b)||(status>=0xa0f1&&status<=0xa153)||(status>=0xa155&&status<=0xa1b7)) {t=1;d->media_code=status%100;}
  else switch(status) {
  case 0xa3ac:case 0x75a7:t=2;break;
  case 0x9cb8:case 0x9cb9:t=3;break;
  case 0x27e1:t=4;break;case 0x27eb:t=30;break;case 0x283c:t=31;break;
  case 0x9e98:t=5;break;case 0x2910:t=6;break;case 0x9eb1:t=32;break;
  case 0x28a3:case 0x28a7:t=7;break;case 0x9c51:t=8;break;case 0x9c4a:case 0x7541:t=29;break;
  case 0xc365:case 0xc367:case 0xc368:t=9;break;case 0xc35c:t=10;break;case 0x75f9:t=11;break;
  case 0xc353:t=14;break;case 0xc357:t=15;break;case 0xc358:t=16;break;case 0xc369:t=17;break;
  case 0xc355:t=18;break;case 0xc364:t=12;break;case 0x9c54:t=19;break;case 0x9c55:t=20;break;
  case 0xa412:t=21;break;case 0xa411:t=23;break;case 42000:t=22;break;
  case 0x9ea0:case 0x9ea2:case 0x9ea4:case 0x9ea6:t=24;break;
  default:break;
  }
  if(t==UINT32_MAX) {
    if(status==1||subcode==1)t=25;
    else if(status==100000)t=26;
    else if(status==100001)t=27;
    else {
      static const uint32_t generic[]={0x2904,0x290f,0xa474,0xa53c,0xa413,0xa414,0xc356};
      for(unsigned i=0;i<sizeof(generic)/sizeof(*generic);i++)if(status==generic[i])t=28;
    }
  }
  if(t==UINT32_MAX)return 0;
  if(t==4||t==30||t==31||t==5||t==6||t==7||t==8||t==29||t==25||t==32)d->autoclose=0;
  d->type=t;return 1;
}
static int load(struct nsc_state *s) {
  int r=s->services.load(s->services.context,&s->current_cart,s->carts);
  if(r<0)return fail(s,13,1);
  if(!r) {
    zero(s->carts,sizeof(s->carts));
    if(!s->services.save(s->services.context,s->current_cart,s->carts,NSC_HISTORY))return fail(s,29,1);
  }
  return 1;
}
static int save(struct nsc_state *s,uint32_t flags) {return s->services.save(s->services.context,s->current_cart,s->carts,flags)>0?1:fail(s,29,1);}
static unsigned cart(struct nsc_state *s,uint32_t id,int *created) {
  for(unsigned i=0;i<5;i++)if(s->carts[i].id==id) {*created=0;return i;}
  unsigned at=0;
  for(unsigned i=0;i<5;i++) {
    if(!s->carts[i].id) {at=i;break;}
    if(s->carts[i].first<s->carts[at].first)at=i;
  }
  zero(&s->carts[at],sizeof(s->carts[at]));s->carts[at].id=id;s->carts[at].first=s->services.now(s->services.context);*created=1;return at;
}
static int serial(struct nsc_state *s,uint32_t id) {
  if(!load(s))return 0;
  s->current_cart=id;int created=0;(void)cart(s,id,&created);
  return save(s,NSC_CURRENT|(created?NSC_HISTORY:0));
}
static int history_allows(struct nsc_state *s,uint32_t type) {
  if(type!=4&&type!=30&&type!=31&&type!=6&&type!=7&&type!=8&&type!=29&&type!=25)return 1;
  if(!load(s))return -1;
  if(s->current_cart==UINT32_MAX)return 0;
  int created=0;unsigned at=cart(s,s->current_cart,&created);struct nsc_cart *c=&s->carts[at];
  if(created&&!save(s,NSC_CURRENT|NSC_HISTORY))return -1;
  if(type==4||type==30||type==31) {
    int64_t now=s->services.now(s->services.context),*due=type==4?&c->due0:type==30?&c->due1:&c->due2;
    if(*due>=now)return 0;
    int64_t seconds=type==31?630720000:1209600;
    if(now>INT64_MAX-seconds)return fail(s,534,1),-1;
    *due=now+seconds;
  } else {
    unsigned flag=type==6?0:type==7?1:(type==8||type==29)?2:3;
    if(type==25) {if(c->flags[0]||c->flags[1]||c->flags[2]||c->flags[3])return 0;}
    else if(c->flags[flag])return 0;
    c->flags[flag]=1;
  }
  return save(s,NSC_HISTORY)?1:-1;
}
static int remove_dialog(struct nsc_state *s,unsigned i) {
  struct nsc_dialog *d=&s->dialogs[i];
  if(!d->active)return 1;
  if(s->services.hide(s->services.context,d)<=0)return fail(s,6,1);
  d->active=0;return 1;
}
int LM_CALL nsc_initialize(struct nsc_state *s,uint32_t printer,const struct nsc_services *v) {
  if(!s||!v||!v->text||!v->read||!v->write||!v->load||!v->save||!v->now||!v->show||!v->hide)return fail(s,87,0);
  if(s->magic)return fail(s,5023,0);
  zero(s,sizeof(*s));s->magic=NSC_MAGIC;s->printer_id=printer;s->mask=7;s->current_cart=UINT32_MAX;copy(&s->services,v,sizeof(*v));return 1;
}
int LM_CALL nsc_message(struct nsc_state *s,const struct nsm_message *m) {
  if(!m||m->header.magic!=0x534d4c5a)return fail(s,87,0);
  if(!enter(s,0))return 0;
  int result=1;void *ctx=s->services.context;
  if(m->header.printer_id!=s->printer_id) {s->suppressed++;goto out;}
  s->messages++;s->status=m->fields&NSM_STATUS?m->status:0;s->subcode=m->header.subcode;
  if(m->header.category==0) {
    if(m->header.subcode==0||m->header.subcode==1) {
      if((m->fields&NSM_PRINTER)&&!s->services.text(ctx,m->printer,s->printer,260)) {result=fail(s,13,1);goto out;}
      if((m->fields&NSM_PORT)&&!s->services.text(ctx,m->port,s->port,260)) {result=fail(s,13,1);goto out;}
      uint32_t value=0;int r=s->services.read(ctx,s->printer,NSC_ALERT_MASK,&value);
      if(r)s->mask=r==2?7:r==1?value:0;
      uint32_t id=0;
      if(!s->services.serial_query||s->services.serial_query(ctx,s->printer,&id)<=0)s->missing_effects|=1;
      else if(id&&!serial(s,id)) {result=0;goto out;}
    } else if(m->header.subcode==4) {
      s->ending=1;
      for(unsigned i=0;i<NSC_DIALOGS;i++)if(s->dialogs[i].active&&s->dialogs[i].autoclose&&!remove_dialog(s,i)) {result=0;goto out;}
      completed(s);
    }
    goto out;
  }
  if(m->header.category!=2)goto out;
  uint32_t enabled=1;int setting=s->services.read(ctx,s->printer,NSC_STATUS_ENABLED,&enabled);
  if(setting==1&&!enabled) {s->suppressed++;goto out;}
  if(m->header.subcode==11&&(m->fields&NSM_BLACK_SN)) {
    result=serial(s,m->black_sn);goto out;
  }
  if(m->header.subcode==19&&(!s->services.device_cancel||s->services.device_cancel(ctx,s->printer)<=0))s->missing_effects|=2;
  int32_t status=s->status<=INT32_MAX?(int32_t)s->status:-(int32_t)(UINT32_MAX-s->status)-1;
  if(!(s->mask&7)||(!(s->mask&2)&&s->status==0x283c)||(!(s->mask&1)&&status>0x28a2)) {s->suppressed++;goto out;}
  struct nsc_dialog d;
  if(!nsc_route(s->status,m->header.subcode,&d))goto out;
  int allowed=history_allows(s,d.type);
  if(allowed<=0) {if(!allowed)s->suppressed++;else result=0;goto out;}
  if(s->dialogs[d.type].active) {s->suppressed++;goto out;}
  if(m->fields&NSM_MEDIA) {if(!s->services.text(ctx,m->media,s->media,81)) {result=fail(s,13,1);goto out;}}
  else s->media[0]=0;
  if(s->generation==UINT64_MAX) {result=fail(s,534,1);goto out;}
  d.active=1;d.generation=++s->generation;s->dialogs[d.type]=d;
  if(s->services.show(ctx,&s->dialogs[d.type],s->printer,s->media)<=0)result=fail(s,8,1);
out:s->busy=0;return result;
}
int LM_CALL nsc_dismiss(struct nsc_state *s,uint32_t type,uint64_t generation) {
  if(type>=NSC_DIALOGS||!enter(s,1))return fail(s,87,0);
  int result=0;
  if(!s->dialogs[type].active||s->dialogs[type].generation!=generation)fail(s,6,0);
  else {result=remove_dialog(s,type);if(result)completed(s);}
  s->busy=0;return result;
}
int LM_CALL nsc_settings(struct nsc_state *s,uint32_t mask,uint32_t enabled) {
  if(enabled>1||mask>7||!enter(s,0))return fail(s,87,0);
  int result=0;void *ctx=s->services.context;
  if(s->services.write(ctx,s->printer,NSC_ALERT_MASK,mask)>0) {
    s->mask=mask;
    if(s->services.write(ctx,s->printer,NSC_STATUS_ENABLED,enabled)>0)result=1;
  }
  if(!result)fail(s,29,0);
  s->busy=0;return result;
}
int LM_CALL nsc_finish(struct nsc_state *s) {
  if(!enter(s,1))return 0;
  s->ending=1;int result=1;
  for(unsigned i=0;i<NSC_DIALOGS;i++)if(!remove_dialog(s,i)) {result=0;break;}
  if(result)completed(s);
  s->busy=0;return result;
}
