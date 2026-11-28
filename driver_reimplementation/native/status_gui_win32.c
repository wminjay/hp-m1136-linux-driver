/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "status_gui_win32.h"
enum { NSG_MAGIC=0x4e534731 };
static const uint16_t class_name[]=u"M1136.Independent.Status.1";
static void zero(void *p,size_t n) {unsigned char *d=p;for(size_t i=0;i<n;i++)d[i]=0;}
static int error(struct nsg_gui *s,uint32_t code) {s->error=code?code:1;SetLastError(s->error);return 0;}
static void append(uint16_t *text,uint32_t *at,const uint16_t *s) {while(*s&&*at<767)text[(*at)++]=*s++;text[*at]=0;}
static void number(uint16_t *text,uint32_t *at,uint32_t n) {uint16_t d[10];unsigned used=0;do {d[used++]=(uint16_t)('0'+n%10);n/=10;}while(n);while(used&&*at<767)text[(*at)++]=d[--used];text[*at]=0;}
static const uint16_t *description(uint32_t t) {
  switch(t) {
  case 0:return u"Manual feed requested. Load the required paper and follow the printer's instructions.";
  case 1:return u"Load paper in the input tray.";case 2:return u"The printer could not pick up paper. Check the tray and paper path.";
  case 3:return u"The printer needs attention before it can continue.";
  case 4:case 30:return u"The black cartridge is low. Prepare a replacement cartridge.";
  case 31:return u"Replace the black cartridge to continue printing.";
  case 5:return u"Check that the black cartridge is installed and the paper path is clear.";
  case 6:return u"An unrecognized cartridge is installed.";case 7:return u"A non-original cartridge is in use.";
  case 8:case 29:return u"Cartridge information could not be read. Check the cartridge installation.";
  case 10:return u"The printer does not have enough memory for this page.";
  case 19:case 20:return u"Close the printer's access door.";
  case 21:return u"Clear the jam in the printer paper path.";case 22:return u"Clear the jam at the input tray.";
  case 23:return u"Clear the jam at the output bin.";case 24:return u"A previously used supply is in use.";
  case 25:return u"Cartridge information is available.";
  case 26:case 27:return u"A fax notification was reported by the device.";
  case 32:return u"Check the installed cartridge and device status.";
  default:return u"The printer reported a condition that needs attention. Check the device display.";
  }
}
static void *control(struct nsg_view *v,unsigned index,const uint16_t *klass,const uint16_t *text,uint32_t style,int x,int y,int w,int h,unsigned id) {
  void *p=CreateWindowExW(0,klass,text,style|0x50000000u,x,y,w,h,v->window,(void *)(uintptr_t)id,v->owner->instance,NULL);
  if(p&&index<6)v->controls[index]=p;
  return p;
}
static int destroy(struct nsg_view *v) {
  if(!v->window)return 1;
  if(v->quarantined)return error(v->owner,5023);
  void *h=v->window;int ok=DestroyWindow(h);
  if(!v->window)return 1; /* WM_NCDESTROY independently confirmed release. */
  v->quarantined=1;return error(v->owner,ok?996:GetLastError());
}
static int settings(struct nsg_gui *g,void *parent);
static intptr_t LM_CALL procedure(void *window,uint32_t message,uintptr_t wp,intptr_t lp) {
  struct nsg_view *v;
  if(message==0x81) {
    if(!lp)return 0;
    v=*(struct nsg_view **)(uintptr_t)lp;
    if(!v||!v->owner||v->owner->magic!=NSG_MAGIC)return 0;
    v->window=window;SetLastError(0);
    if(!nsg_set_long(window,-21,(intptr_t)v)&&GetLastError()) {v->window=NULL;return 0;}
    return 1;
  }
  v=(struct nsg_view *)nsg_get_long(window,-21);
  if(!v)return DefWindowProcW(window,message,wp,lp);
  struct nsg_gui *g=v->owner;
  if(message==1) {
    if(v->type==33) {
      const uint16_t *labels[]={u"Show &errors",u"Show &warnings",u"Show &information",u"Enable status &monitor"};
      uint32_t enabled=1;int r=g->controller->services.read(g->controller->services.context,g->controller->printer,NSC_STATUS_ENABLED,&enabled);
      if(r!=1)enabled=1;
      for(unsigned i=0;i<4;i++) {
        void *h=control(v,i,u"BUTTON",labels[i],0x10003,20,20+(int)i*30,350,24,1001+i);if(!h)return -1;
        uint32_t checked=i==0?(g->controller->mask&1)!=0:i==1?(g->controller->mask&4)!=0:i==2?(g->controller->mask&2)!=0:enabled!=0;
        (void)SendMessageW(h,0xf1,checked,0);
      }
      if(!control(v,4,u"BUTTON",u"&Apply",0x10000,245,155,100,30,1005)||!control(v,5,u"BUTTON",u"&Close",0x10000,355,155,100,30,1006))return -1;
    } else {
      if(!control(v,0,u"STATIC",v->text,0,20,15,455,125,100)||
         !control(v,1,u"BUTTON",u"&Dismiss",0x10000,355,155,100,30,1)||
         !control(v,2,u"BUTTON",u"&Settings",0x10000,245,155,100,30,2))return -1;
    }
    return 0;
  }
  if(message==0x10||(message==0x111&&(wp&0xffffu)==(v->type==33?1006u:1u))) {
    if(v->type==33)(void)destroy(v);
    else if(!nsc_dismiss(g->controller,v->type,v->generation))error(g,g->controller->error);
    return 0;
  }
  if(message==0x111) {
    unsigned id=(unsigned)(wp&0xffffu);
    if(v->type!=33&&id==2) {(void)settings(g,window);return 0;}
    if(v->type==33&&id==1005) {
      uint32_t mask=0;
      if(SendMessageW(v->controls[0],0xf0,0,0)==1)mask|=1;
      if(SendMessageW(v->controls[1],0xf0,0,0)==1)mask|=4;
      if(SendMessageW(v->controls[2],0xf0,0,0)==1)mask|=2;
      uint32_t enabled=SendMessageW(v->controls[3],0xf0,0,0)==1;
      if(nsc_settings(g->controller,mask,enabled))(void)destroy(v);
      else (void)MessageBoxW(window,u"Some settings could not be saved. Check printer permissions and try again.",u"Printer settings",0x10);
      return 0;
    }
  }
  if(message==0x82) {
    (void)nsg_set_long(window,-21,0);v->window=NULL;
    for(unsigned i=0;i<6;i++)v->controls[i]=NULL;
    return DefWindowProcW(window,message,wp,lp);
  }
  return DefWindowProcW(window,message,wp,lp);
}
static int create(struct nsg_view *v,void *parent,const uint16_t *title) {
  void *window=CreateWindowExW(0x10000,class_name,title,0x00ca0000u,100+(int)v->type*8,100+(int)v->type*8,520,235,parent,NULL,v->owner->instance,v);
  if(!window) {
    if(v->window)v->quarantined=1;
    return error(v->owner,GetLastError());
  }
  if(v->window!=window) {v->window=window;v->quarantined=1;return error(v->owner,13);}
  (void)ShowWindow(window,5);(void)SetForegroundWindow(window);return 1;
}
static int settings(struct nsg_gui *g,void *parent) {
  struct nsg_view *v=&g->views[33];
  if(v->window) {(void)SetForegroundWindow(v->window);return 1;}
  return create(v,parent,u"Printer alerts and settings");
}
int LM_CALL nsg_initialize(struct nsg_gui *g,struct nsc_state *c,void *instance) {
  if(!g||!c||c->magic!=NSC_MAGIC||!instance||g->magic)return 0;
  zero(g,sizeof(*g));g->magic=NSG_MAGIC;g->controller=c;g->instance=instance;
  for(unsigned i=0;i<34;i++) {g->views[i].owner=g;g->views[i].type=i;}
  struct nsg_class klass={0,procedure,0,0,instance,NULL,LoadCursorW(NULL,(const uint16_t *)(uintptr_t)32512),(void *)(intptr_t)6,NULL,class_name};
  if(!RegisterClassW(&klass)) {g->magic=0;return error(g,GetLastError());}
  g->registered=1;return 1;
}
int LM_CALL nsg_show(struct nsg_gui *g,const struct nsc_dialog *d,const uint16_t *printer,const uint16_t *media) {
  if(!g||g->magic!=NSG_MAGIC||!d||d->type>=NSC_DIALOGS||!printer||!media)return 0;
  struct nsg_view *v=&g->views[d->type];
  if(v->window||v->quarantined)return error(g,5023);
  v->generation=d->generation;uint32_t at=0;
  if(*printer) {append(v->text,&at,printer);append(v->text,&at,u"\r\n\r\n");}
  append(v->text,&at,description(d->type));
  if(*media) {append(v->text,&at,u"\r\n");append(v->text,&at,media);}
  append(v->text,&at,u"\r\nStatus code: ");number(v->text,&at,d->status);
  return create(v,NULL,u"Printer status");
}
int LM_CALL nsg_hide(struct nsg_gui *g,const struct nsc_dialog *d) {
  if(!g||g->magic!=NSG_MAGIC||!d||d->type>=NSC_DIALOGS)return 0;
  struct nsg_view *v=&g->views[d->type];
  if(v->window&&v->generation!=d->generation)return error(g,6);
  return destroy(v);
}
int LM_CALL nsg_close(struct nsg_gui *g) {
  if(!g||g->magic!=NSG_MAGIC)return 0;
  for(unsigned i=0;i<34;i++)if(!destroy(&g->views[i]))return 0;
  if(g->registered&&!UnregisterClassW(class_name,g->instance))return error(g,GetLastError());
  g->registered=0;g->magic=0;return 1;
}
