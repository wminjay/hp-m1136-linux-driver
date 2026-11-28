/* SPDX-License-Identifier: GPL-2.0-or-later. Synchronous Windows callback model. */
#ifndef TEST_STATUS_GUI_FAKES_H
#define TEST_STATUS_GUI_FAKES_H
#include "status_gui_win32.h"
#include "test_status_controller_fakes.h"
struct nst_window {unsigned active,root,checked;intptr_t user;struct nst_window *parent;uint16_t text[768];};
static struct {nsg_wndproc proc;unsigned registered,registrations,unregistrations,creates,destroys,register_fail,create_fail,child_fail,
  destroy_fail,destroy_false_after_notify,set_fail,unregister_fail,peeks,waits,wait_fail,quit_after_pumps,head,count;
  struct nsg_msg messages[16];struct nst_window windows[256];unsigned used;} ngt;
static void gui_reset(void) {memset(&ngt,0,sizeof(ngt));nct_reset();}
static void copy_text(uint16_t *out,const uint16_t *in) {unsigned i=0;while(in&&*in&&i<767)out[i++]=*in++;out[i]=0;}
static struct nst_window *window(void *h) {struct nst_window *w=h;assert(w>=ngt.windows&&w<ngt.windows+256&&w->active);return w;}
uint16_t RegisterClassW(const struct nsg_class *c) {
  assert(c&&c->procedure&&c->name&&c->instance);ngt.registrations++;
  if(ngt.register_fail) {nct.last_error=5;return 0;}
  assert(!ngt.registered);ngt.registered=1;ngt.proc=c->procedure;return 1;
}
int UnregisterClassW(const uint16_t *name,void *instance) {
  assert(name&&instance&&ngt.registered);ngt.unregistrations++;
  if(ngt.unregister_fail) {nct.last_error=1412;return 0;}
  for(unsigned i=0;i<ngt.used;i++)assert(!ngt.windows[i].active);
  ngt.registered=0;return 1;
}
intptr_t nsg_set_long(void *h,int index,intptr_t value) {struct nst_window *w=window(h);assert(index==-21);if(ngt.set_fail) {nct.last_error=5;return 0;}intptr_t old=w->user;w->user=value;return old;}
intptr_t nsg_get_long(void *h,int index) {assert(index==-21);return window(h)->user;}
intptr_t DefWindowProcW(void *h,uint32_t msg,uintptr_t wp,intptr_t lp) {(void)h;(void)msg;(void)wp;(void)lp;return 0;}
int DestroyWindow(void *h) {
  struct nst_window *w=window(h);ngt.destroys++;
  if(ngt.destroy_fail) {nct.last_error=6;return 0;}
  for(unsigned i=0;i<ngt.used;i++)if(ngt.windows[i].active&&ngt.windows[i].parent==w) {
    if(ngt.windows[i].root)assert(DestroyWindow(&ngt.windows[i]));else ngt.windows[i].active=0;
  }
  if(w->root)(void)ngt.proc(w,0x82,0,0);
  w->active=0;if(ngt.destroy_false_after_notify) {nct.last_error=6;return 0;}return 1;
}
void *CreateWindowExW(uint32_t ex,const uint16_t *klass,const uint16_t *title,uint32_t style,int x,int y,int width,int height,void *parent,void *id,void *instance,void *param) {
  (void)x;(void)y;assert(klass&&title&&width>0&&height>0&&instance);ngt.creates++;
  if((param&&ngt.create_fail)||(!param&&ngt.child_fail==ngt.creates)) {nct.last_error=8;return NULL;}
  assert(ngt.used<256);struct nst_window *w=&ngt.windows[ngt.used++];w->active=1;w->root=param!=NULL;w->parent=parent;copy_text(w->text,title);
  if(param) {
    assert(ngt.registered&&ex==0x10000&&style==0xca0000&&!id);struct {void *parameter;} creation={param};
    if(!ngt.proc(w,0x81,0,(intptr_t)&creation)) {w->active=0;return NULL;}
    if(ngt.proc(w,1,0,0)==-1) {assert(DestroyWindow(w));nct.last_error=8;return NULL;}
  } else assert(!ex&&parent&&id&&(style&0x50000000u)==0x50000000u);
  return w;
}
intptr_t SendMessageW(void *h,uint32_t msg,uintptr_t wp,intptr_t lp) {
  struct nst_window *w=window(h);
  if(msg==0xf1) {w->checked=(unsigned)wp;return 0;}
  if(msg==0xf0)return w->checked;
  assert(w->root);return ngt.proc(w,msg,wp,lp);
}
int ShowWindow(void *h,int n) {assert(window(h)&&n==5);return 0;}
int SetForegroundWindow(void *h) {assert(window(h));return 1;}
void *LoadCursorW(void *instance,const uint16_t *resource) {assert(!instance&&(uintptr_t)resource==32512);return (void *)(uintptr_t)13;}
int MessageBoxW(void *h,const uint16_t *text,const uint16_t *title,uint32_t flags) {assert(text&&title&&flags==0x10);if(h)assert(window(h));nct.boxes++;return 1;}
void *GetModuleHandleW(const uint16_t *name) {assert(!name);return (void *)(uintptr_t)9;}
int PeekMessageW(struct nsg_msg *msg,void *h,uint32_t first,uint32_t last,uint32_t remove) {
  assert(msg&&!h&&!first&&!last&&remove==1);ngt.peeks++;
  if(ngt.count) {*msg=ngt.messages[ngt.head++%16];ngt.count--;return 1;}
  if(ngt.quit_after_pumps&&ngt.peeks>=ngt.quit_after_pumps) {memset(msg,0,sizeof(*msg));msg->message=0x12;ngt.quit_after_pumps=0;return 1;}
  return 0;
}
int TranslateMessage(const struct nsg_msg *m) {assert(m);return 0;}
intptr_t DispatchMessageW(const struct nsg_msg *m) {assert(m&&m->window);return ngt.proc(m->window,m->message,m->wparam,m->lparam);}
int IsDialogMessageW(void *h,struct nsg_msg *m) {assert(window(h)&&m);return 0;}
uint32_t MsgWaitForMultipleObjectsEx(uint32_t count,void *const *handles,uint32_t ms,uint32_t mask,uint32_t flags) {
  assert(count<=1&&(count?handles&&*handles:!handles)&&ms==UINT32_MAX&&mask==0x4ff&&flags==4);ngt.waits++;
  if(ngt.wait_fail) {nct.last_error=6;return UINT32_MAX;}
  if(!count)for(unsigned i=0;i<ngt.used;i++)if(ngt.windows[i].active&&ngt.windows[i].root) {
    assert(ngt.count<16);struct nsg_msg *m=&ngt.messages[(ngt.head+ngt.count++)%16];memset(m,0,sizeof(*m));m->window=&ngt.windows[i];m->message=0x10;break;
  }
  return 0;
}
#endif
