/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "status_controller_win32.h"
enum { NSC_WIN_MAGIC=0x4e535731 };
static const uint16_t path[]=u"Software\\Hewlett-Packard\\HPLJ1210 SM";
static const uint16_t current[]=u"CurrCart",version_name[]=u"CartDataVer",data_name[]=u"CartData";
static void zero(void *p,size_t n) {unsigned char *d=p;for(size_t i=0;i<n;i++)d[i]=0;}
static int error(struct nsc_win32 *s,uint32_t code,int fatal) {s->error=code?code:1;if(fatal)s->blocked=1;SetLastError(s->error);return 0;}
static int ready(struct nsc_win32 *s) {return s&&s->magic==NSC_WIN_MAGIC&&!s->blocked&&!s->printer&&!s->key;}
static int close_printer(struct nsc_win32 *s) {
  if(!s->printer)return 1;
  if(!ClosePrinter(s->printer))return error(s,GetLastError(),1);
  s->printer=NULL;return 1;
}
static int close_key(struct nsc_win32 *s) {
  if(!s->key)return 1;
  int32_t r=RegCloseKey(s->key);if(r)return error(s,(uint32_t)r,1);
  s->key=NULL;return 1;
}
static int text(void *ctx,struct nsm_text t,uint16_t *out,uint32_t capacity) {
  struct nsc_win32 *s=ctx;
  if(!out||!capacity||(!t.data&&t.bytes))return error(s,87,0);
  out[0]=0;if(!t.bytes)return 1;
  if(t.encoding==NSM_UTF16LE) {
    if((t.bytes&1)||t.bytes/2>=capacity)return error(s,122,0);
    for(uint32_t i=0;i<t.bytes/2;i++)out[i]=(uint16_t)(t.data[2*i]|(uint16_t)t.data[2*i+1]<<8);
    out[t.bytes/2]=0;return 1;
  }
  if(t.encoding!=NSM_ACP||t.bytes>INT32_MAX||capacity>INT32_MAX)return error(s,87,0);
  int n=MultiByteToWideChar(0,0,(const char *)t.data,(int)t.bytes,out,(int)capacity-1);
  if(n<=0)return error(s,GetLastError(),0);
  out[n]=0;return 1;
}
static const uint16_t *setting(uint32_t k) {return k==NSC_ALERT_MASK?u"AlertMask":u"Status";}
static int read_setting(void *ctx,const uint16_t *name,uint32_t kind,uint32_t *out) {
  struct nsc_win32 *s=ctx;
  if(!ready(s)||!out||kind>1)return error(s,5023,0),-1;
  if(!OpenPrinterW(name,&s->printer,NULL)) {
    uint32_t code=GetLastError();if(s->printer) {s->blocked=1;return error(s,code,1),-1;}
    error(s,code,0);return 0;
  }
  if(!s->printer)return error(s,6,1),-1;
  uint32_t value=0,type=0,needed=0;
  uint32_t r=GetPrinterDataW(s->printer,setting(kind),&type,&value,4,&needed);
  int result=r==2?2:r? -1:type==4&&needed==4?1:-1;
  if(!close_printer(s))return -1;
  if(result==1)*out=value;else if(result<0)error(s,r?r:13,0);
  return result;
}
static int write_setting(void *ctx,const uint16_t *name,uint32_t kind,uint32_t value) {
  struct nsc_win32 *s=ctx;
  if(!ready(s)||kind>1)return error(s,5023,0);
  struct nsc_printer_defaults defaults={NULL,NULL,4};
  if(!OpenPrinterW(name,&s->printer,&defaults)) {uint32_t code=GetLastError();if(s->printer)s->blocked=1;return error(s,code,s->printer!=NULL);}
  if(!s->printer)return error(s,6,1);
  uint32_t r=SetPrinterDataW(s->printer,setting(kind),4,&value,4);
  int closed=close_printer(s);if(!closed)return 0;
  return r?error(s,r,0):1;
}
static int load(void *ctx,uint32_t *id,struct nsc_cart *carts) {
  struct nsc_win32 *s=ctx;*id=UINT32_MAX;
  if(!ready(s))return error(s,5023,0),-1;
  int32_t r=RegOpenKeyExW((void *)(intptr_t)-2147483647,path,0,0x20019,&s->key);
  if(r) {if(s->key)return error(s,(uint32_t)r,1),-1;return r==2?0:(error(s,(uint32_t)r,0),-1);}
  if(!s->key)return error(s,6,1),-1;
  uint32_t type=0,n=4,v=0,value=UINT32_MAX;
  int32_t q=RegQueryValueExW(s->key,current,NULL,&type,&value,&n);
  if(!q&&type==4&&n==4)*id=value;
  n=4;type=0;q=RegQueryValueExW(s->key,version_name,NULL,&type,&v,&n);
  int valid=!q&&type==4&&n==4&&v==4;
  if(valid) {
    n=NSC_HISTORY_BYTES;type=0;q=RegQueryValueExW(s->key,data_name,NULL,&type,s->history,&n);
    valid=!q&&type==3&&n==NSC_HISTORY_BYTES&&nsc_cart_decode(carts,s->history,n,4);
  }
  if(!close_key(s))return -1;
  return valid;
}
static int save(void *ctx,uint32_t id,const struct nsc_cart *carts,uint32_t flags) {
  struct nsc_win32 *s=ctx;
  if(!ready(s)||!flags||flags>3)return error(s,5023,0);
  if((flags&NSC_HISTORY)&&!nsc_cart_encode(s->history,sizeof(s->history),carts))return error(s,13,0);
  int32_t r=RegCreateKeyExW((void *)(intptr_t)-2147483647,path,0,NULL,0,2,NULL,&s->key,NULL);
  if(r) {if(s->key)s->blocked=1;return error(s,(uint32_t)r,s->key!=NULL);}
  if(!s->key)return error(s,6,1);
  if(flags&NSC_CURRENT)r=RegSetValueExW(s->key,current,0,4,&id,4);
  uint32_t v=4;
  if(!r&&(flags&NSC_HISTORY))r=RegSetValueExW(s->key,version_name,0,4,&v,4);
  if(!r&&(flags&NSC_HISTORY))r=RegSetValueExW(s->key,data_name,0,3,s->history,NSC_HISTORY_BYTES);
  int closed=close_key(s);if(!closed)return 0;
  return r?error(s,(uint32_t)r,0):1;
}
static uint64_t seconds(uint64_t ticks) {
  uint64_t q=0;uint32_t remainder=0;
  for(int i=63;i>=0;i--) {remainder=remainder*2u+(uint32_t)(ticks>>i&1u);if(remainder>=10000000u) {remainder-=10000000u;q|=UINT64_C(1)<<i;}}
  return q;
}
static int64_t now(void *ctx) {
  (void)ctx;uint32_t file[2];GetSystemTimeAsFileTime(file);
  uint64_t ticks=file[0]|(uint64_t)file[1]<<32,epoch=UINT64_C(116444736000000000);
  return ticks>=epoch?(int64_t)seconds(ticks-epoch):-(int64_t)seconds(epoch-ticks);
}
static int show(void *ctx,const struct nsc_dialog *d,const uint16_t *printer,const uint16_t *media) {struct nsc_win32 *s=ctx;return s->show(s->ui,d,printer,media);}
static int hide(void *ctx,const struct nsc_dialog *d) {struct nsc_win32 *s=ctx;return s->hide(s->ui,d);}
static int ews(struct nsc_win32 *s,const uint16_t *printer,uint32_t operation) {
  if(!ready(s)||s->ews_failed)return 0;
  zero(&s->ews,sizeof(s->ews));
  int r=s->ews_configured?nse_run(&s->ews,&s->ews_transport,operation):nsw_run(&s->native_ews,printer,&s->ews,operation);
  if(!r) {s->ews_failed=1;return error(s,s->native_ews.error?s->native_ews.error:s->ews.error,0);}
  return 1;
}
static int serial_query(void *ctx,const uint16_t *printer,uint32_t *id) {
  struct nsc_win32 *s=ctx;uint32_t present=0,value=0;
  if(!id||!ews(s,printer,NSE_SERIAL))return 0;
  if(!nse_serial(&s->ews.response,&value,&present)) {s->ews_failed=1;return error(s,13,0);}
  *id=present?value:0;return 1;
}
static int device_cancel(void *ctx,const uint16_t *printer) {return ews(ctx,printer,NSE_CANCEL);}
int LM_CALL nsc_win32_ews(struct nsc_win32 *s,const struct nse_transport *transport) {
  if(!ready(s)||s->ews_configured||!transport||!transport->read||!transport->write)return 0;
  s->ews_transport=*transport;s->ews_configured=1;
  s->services.serial_query=serial_query;s->services.device_cancel=device_cancel;return 1;
}
int LM_CALL nsc_win32_initialize(struct nsc_win32 *s,void *ui,nsc_show_fn display,nsc_hide_fn dismiss) {
  if(!s||!display||!dismiss)return 0;
  if(s->magic||s->printer||s->key)return 0;
  zero(s,sizeof(*s));s->magic=NSC_WIN_MAGIC;s->ui=ui;s->show=display;s->hide=dismiss;
  s->services=(struct nsc_services){s,text,read_setting,write_setting,load,save,now,show,hide,serial_query,device_cancel};return 1;
}
int LM_CALL nsc_win32_close(struct nsc_win32 *s) {
  if(!s||s->magic!=NSC_WIN_MAGIC||s->blocked)return 0;
  if(!close_printer(s)||!close_key(s)||!nsw_close(&s->native_ews))return 0;
  s->magic=0;return 1;
}
