/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic Windows state only. */
#ifndef TEST_STATUS_CONTROLLER_FAKES_H
#define TEST_STATUS_CONTROLLER_FAKES_H
#include "status_controller_win32.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static void nswf_reset(void);
static int32_t nswf_reg(uint32_t *,void *,uint32_t *);
static int32_t nswf_reg_close(void);
static struct {unsigned opens,closes,gets,sets,reg_opens,reg_creates,reg_closes,queries,reg_sets,boxes;
  unsigned open_fail,open_partial,printer_close_fail,query_error,write_error,reg_error,reg_close_fail,reg_write_fail,reg_exists;
  uint32_t type,needed,mask,enabled,current,version,data_type,data_bytes,last_error,access;
  uint64_t ticks;unsigned char data[280];} nct;
static int same(const uint16_t *a,const uint16_t *b) {while(*a&&*a==*b) {a++;b++;}return *a==*b;}
static void nct_reset(void) {memset(&nct,0,sizeof(nct));nct.mask=7;nct.enabled=1;nct.type=4;nct.needed=4;nct.reg_exists=1;nct.current=456;nct.version=4;nct.data_type=3;nct.data_bytes=280;nct.ticks=UINT64_C(116444736000000000)+UINT64_C(100000000000000);nswf_reset();}
uint32_t GetLastError(void) {return nct.last_error;}
void SetLastError(uint32_t n) {nct.last_error=n;}
int OpenPrinterW(const uint16_t *name,void **out,void *defaults) {
  assert(name&&out);nct.opens++;nct.access=8;
  if(defaults) {const struct nsc_printer_defaults *d=defaults;assert(!d->datatype&&!d->devmode&&d->access==4);nct.access=d->access;}
  if(nct.open_fail) {nct.last_error=5;if(nct.open_partial)*out=(void *)(uintptr_t)11;return 0;}*out=(void *)(uintptr_t)11;return 1;
}
int ClosePrinter(void *p) {assert(p==(void *)(uintptr_t)11);nct.closes++;if(nct.printer_close_fail) {nct.last_error=6;return 0;}return 1;}
uint32_t GetPrinterDataW(void *p,const uint16_t *name,uint32_t *type,void *out,uint32_t bytes,uint32_t *needed) {
  assert(p==(void *)(uintptr_t)11&&name&&out&&type&&needed&&bytes==4);nct.gets++;
  *type=nct.type;*needed=nct.needed;*(uint32_t *)out=same(name,u"Status")?nct.enabled:nct.mask;return nct.query_error;
}
uint32_t SetPrinterDataW(void *p,const uint16_t *name,uint32_t type,const void *data,uint32_t bytes) {
  assert(p==(void *)(uintptr_t)11&&type==4&&data&&bytes==4&&nct.access==4);nct.sets++;if(nct.write_error)return nct.write_error;
  if(same(name,u"Status"))nct.enabled=*(const uint32_t *)data;else {assert(same(name,u"AlertMask"));nct.mask=*(const uint32_t *)data;}return 0;
}
int32_t RegOpenKeyExW(void *root,const uint16_t *name,uint32_t options,uint32_t access,void **out) {
  assert(root==(void *)(intptr_t)-2147483647&&same(name,u"Software\\Hewlett-Packard\\HPLJ1210 SM")&&!options&&access==0x20019&&out);nct.reg_opens++;
  if(nct.reg_error)return (int32_t)nct.reg_error;
  if(!nct.reg_exists)return 2;
  *out=(void *)(uintptr_t)12;return 0;
}
int32_t RegCreateKeyExW(void *root,const uint16_t *name,uint32_t reserved,uint16_t *klass,uint32_t options,uint32_t access,void *security,void **out,uint32_t *disposition) {
  assert(root==(void *)(intptr_t)-2147483647&&name&&!reserved&&!klass&&!options&&access==2&&!security&&out&&!disposition);nct.reg_creates++;
  if(nct.reg_error)return (int32_t)nct.reg_error;
  nct.reg_exists=1;*out=(void *)(uintptr_t)12;return 0;
}
int32_t RegCloseKey(void *key) {if(key==(void *)(uintptr_t)13)return nswf_reg_close();assert(key==(void *)(uintptr_t)12);nct.reg_closes++;return nct.reg_close_fail?6:0;}
int32_t RegQueryValueExW(void *key,const uint16_t *name,uint32_t *reserved,uint32_t *type,void *data,uint32_t *bytes) {
  if(key==(void *)(uintptr_t)13) {assert(same(name,u"PortName")&&!reserved);return nswf_reg(type,data,bytes);}
  assert(key==(void *)(uintptr_t)12&&name&&!reserved&&type&&data&&bytes);nct.queries++;
  if(same(name,u"CartData")) {assert(*bytes==280);uint32_t n=nct.data_bytes>280?280:nct.data_bytes;memcpy(data,nct.data,n);*bytes=nct.data_bytes;*type=nct.data_type;}
  else {assert(*bytes==4);*type=4;*bytes=4;if(same(name,u"CurrCart"))*(uint32_t *)data=nct.current;else {assert(same(name,u"CartDataVer"));*(uint32_t *)data=nct.version;}}
  return 0;
}
int32_t RegSetValueExW(void *key,const uint16_t *name,uint32_t reserved,uint32_t type,const void *data,uint32_t bytes) {
  assert(key==(void *)(uintptr_t)12&&name&&!reserved&&data);nct.reg_sets++;
  if(nct.reg_sets==nct.reg_write_fail)return 5;
  if(same(name,u"CartData")) {assert(type==3&&bytes==280);memcpy(nct.data,data,280);}
  else {assert(type==4&&bytes==4);if(same(name,u"CurrCart"))nct.current=*(const uint32_t *)data;else {assert(same(name,u"CartDataVer"));nct.version=*(const uint32_t *)data;}}
  return 0;
}
int MultiByteToWideChar(uint32_t cp,uint32_t flags,const char *in,int bytes,uint16_t *out,int capacity) {
  assert(!cp&&!flags&&in&&bytes>0&&out);if(bytes>capacity) {nct.last_error=122;return 0;}
  for(int i=0;i<bytes;i++)out[i]=(unsigned char)in[i];
  return bytes;
}
void GetSystemTimeAsFileTime(void *out) {uint32_t *p=out;p[0]=(uint32_t)nct.ticks;p[1]=(uint32_t)(nct.ticks>>32);}
#include "test_status_ews_win32_fakes.h"
#endif
