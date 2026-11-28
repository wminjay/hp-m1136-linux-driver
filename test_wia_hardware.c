/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic registry/handles only. */
#include "wia_hardware_win32.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define HH_FAIL ((int32_t)0x80004005u)
static struct {
    unsigned opens,queries,closes,port_calls,file_calls,event_calls,handle_closes,live,keys;
    unsigned fail_open,fail_close_key,fail_event,fail_handle_close,bad_query,missing_storage,empty_port,unterminated_port,fail_file,fail_directory,fail_append;
    int32_t port_result;const uint16_t *adf,*scroll,*resolution;
    unsigned active[4];char trace[128];unsigned trace_count;
} hh;
static void hh_trace(char c) {assert(hh.trace_count<127);hh.trace[hh.trace_count++]=c;hh.trace[hh.trace_count]=0;}
static int hh_text(const uint16_t *a,const uint16_t *b) {while(*a && *a==*b) {a++;b++;}return *a==*b;}
static unsigned hh_copy(uint16_t *to,const uint16_t *from) {unsigned n=0;while(from[n]) {to[n]=from[n];n++;}to[n]=0;return n;}
static int32_t hh_open_key(void *c,void *parent,void **out) {
    assert(c==&hh && parent==(void *)40 && !hh.keys && !*out);hh_trace('O');
    if(++hh.opens==hh.fail_open)return 2;
    *out=(void *)41;hh.keys=1;return 0;
}
static int32_t hh_query(void *c,void *key,const uint16_t *name,uint32_t *type,void *data,uint32_t *bytes) {
    assert(c==&hh && key==(void *)41 && hh.keys && type && data && bytes);hh.queries++;hh_trace('Q');const uint16_t *value=NULL;
    if(hh_text(name,u"StoragePath")) {assert(*bytes==520);if(hh.missing_storage)return 2;value=u"C:\\scan-storage";}
    else if(hh_text(name,u"ADF"))value=hh.adf;
    else if(hh_text(name,u"ScrollFeederOnly"))value=hh.scroll;
    else {assert(hh_text(name,u"Resolutions"));value=hh.resolution;}
    if(!value)return 2;
    unsigned n=0;while(value[n])n++;assert((n+1)*2<=*bytes);
    hh_copy(data,value);*type=1;*bytes=(n+1)*2;
    if(hh.bad_query==1)*type=4;
    if(hh.bad_query==2)*bytes=1;
    if(hh.bad_query==3) {unsigned cap=hh_text(name,u"StoragePath")?260:128;for(unsigned i=0;i<cap;i++)((uint16_t *)data)[i]='a';*bytes=cap*2;}
    return 0;
}
static int32_t hh_close_key(void *c,void *key) {assert(c==&hh && key==(void *)41 && hh.keys);hh_trace('K');if(++hh.closes==hh.fail_close_key)return 6;hh.keys=0;return 0;}
static uint32_t hh_directory(void *c,uint16_t *out,uint32_t n) {assert(c==&hh && n==260);hh_trace('D');if(hh.fail_directory)return 260;return hh_copy(out,u"C:\\Windows");}
static int hh_append(void *c,uint16_t *out,const uint16_t *more) {assert(c==&hh && hh_text(more,u"ServiceProfiles\\LocalService\\Documents\\WIADRIVER\\STORAGE"));hh_trace('A');if(hh.fail_append)return 0;unsigned n=0;while(out[n])n++;out[n++]='\\';hh_copy(out+n,more);return 1;}
static int32_t hh_port(void *c,void *control,uint16_t *out,uint32_t n) {
    assert(c==&hh && control==(void *)42 && n==260);hh_trace('P');hh.port_calls++;
    if(hh.port_result<0)return hh.port_result;
    if(hh.unterminated_port)for(unsigned i=0;i<n;i++)out[i]='X';else if(!hh.empty_port)hh_copy(out,u"synthetic-scanner-port");return hh.port_result;
}
static int32_t hh_file(void *c,const uint16_t *name,void **out) {
    assert(c==&hh && hh_text(name,u"synthetic-scanner-port") && !*out && !hh.active[0]);hh_trace('F');hh.file_calls++;
    if(hh.fail_file)return (int32_t)0x80070005u;
    hh.active[0]=1;hh.live++;*out=(void *)100;return 0;
}
static int32_t hh_event(void *c,void **out) {
    assert(c==&hh && !*out);hh_trace('E');unsigned n=++hh.event_calls;assert(n<=3 && !hh.active[n]);if(n==hh.fail_event)return (int32_t)0x80070008u;
    hh.active[n]=1;hh.live++;*out=(void *)(uintptr_t)(100+n);return 0;
}
static int hh_close(void *c,void *handle) {
    assert(c==&hh);hh_trace('H');unsigned index=(unsigned)((uintptr_t)handle-100);assert(index<4 && hh.active[index] && hh.live);
    if(++hh.handle_closes==hh.fail_handle_close)return 1;
    hh.active[index]=0;hh.live--;return 0;
}
static const struct wh_services hh_services={&hh,hh_open_key,hh_query,hh_close_key,hh_directory,hh_append,hh_port,hh_file,hh_event,hh_close};
static struct wh_state hh_fresh(void) {
    assert(!hh.live && !hh.keys);memset(&hh,0,sizeof(hh));hh.adf=u"No";hh.scroll=u"No";hh.resolution=u"75,100 150,200,300,600,1200";struct wh_state s={0};s.services=hh_services;return s;
}
static int32_t hh_run(struct wh_state *s) {return wh_initialize(s,(void *)42,0xffffffffu,(void *)40,(void *)77);}
static void hh_discard(struct wh_state *s) {
    /* Only the fake knows these unresolved handles are intact; no real close,
     * retry, state reset or recovery shortcut exists in the product. */
    memset(&hh,0,sizeof(hh));memset(s,0,sizeof(*s));
}
int main(void) {
    unsigned groups=0;struct wh_state s=hh_fresh();assert(wh_initialize(&s,NULL,1,(void *)40,NULL)==WA_INVALIDARG && !hh.opens);assert(wh_initialize(&s,(void *)42,1,NULL,NULL)==WA_INVALIDARG && !hh.opens);groups++;
    hh.adf=u"yEs";hh.scroll=u"YES";assert(hh_run(&s)==0 && s.ready && s.adf && s.scroll_feeder_only && s.module==(void *)77 && hh.live==4 && !hh.keys && s.resolution_count==7 && s.resolutions[6]==1200 && hh_text(s.storage,u"C:\\scan-storage"));
    assert(!strcmp(hh.trace,"OQKPFEEEOQQQK") && wh_close(&s)==0 && !hh.live);groups++;
    s=hh_fresh();hh.missing_storage=1;assert(hh_run(&s)==0 && hh_text(s.storage,u"C:\\Windows\\ServiceProfiles\\LocalService\\Documents\\WIADRIVER\\STORAGE") && wh_close(&s)==0);groups++;
    s=hh_fresh();hh.fail_open=1;assert(hh_run(&s)==0 && !s.storage[0] && hh.opens==2 && hh.queries==3 && wh_close(&s)==0);groups++;
    s=hh_fresh();hh.port_result=HH_FAIL;assert(hh_run(&s)==HH_FAIL && !hh.live && !hh.file_calls);s=hh_fresh();hh.empty_port=1;assert(hh_run(&s)==WA_INVALIDARG && !hh.live);s=hh_fresh();hh.unterminated_port=1;assert(hh_run(&s)==WA_INVALIDARG && !hh.live);groups++;
    s=hh_fresh();hh.fail_file=1;assert(hh_run(&s)==(int32_t)0x80070005u && !hh.live && !hh.event_calls && !s.ready);groups++;
    for(unsigned n=1;n<=3;n++) {s=hh_fresh();hh.fail_event=n;assert(hh_run(&s)==(int32_t)0x80070008u && !hh.live && !hh.keys && hh.handle_closes==n && !s.blocked);}
    groups++;
    s=hh_fresh();hh.fail_open=2;assert(hh_run(&s)==HH_FAIL && !hh.live && hh.handle_closes==4 && !s.ready && !hh.keys);groups++;
    for(unsigned mode=1;mode<=3;mode++) {s=hh_fresh();hh.bad_query=mode;hh.adf=u"Yes";assert(hh_run(&s)==0 && !s.adf && !s.resolution_count && wh_close(&s)==0);}
    groups++;
    s=hh_fresh();hh.resolution=u"0x12c 0113 -1 +100 bad 4294967296 4294967295 -4294967295";assert(hh_run(&s)==0 && s.resolution_count==8);const uint32_t numbers[]={300,75,UINT32_MAX,100,0,UINT32_MAX,UINT32_MAX,1};assert(!memcmp(s.resolutions,numbers,sizeof(numbers)) && wh_close(&s)==0);
    s=hh_fresh();hh.resolution=u"1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21";assert(hh_run(&s)==0 && s.resolution_count==20 && s.resolutions[19]==20 && wh_close(&s)==0);groups++;
    for(unsigned n=1;n<=4;n++) {s=hh_fresh();assert(hh_run(&s)==0);hh.fail_handle_close=n;assert(wh_close(&s)==1 && s.blocked);unsigned count=hh.handle_closes;assert(hh_run(&s)==WA_UNEXPECTED && wh_close(&s)==1 && count==hh.handle_closes);hh_discard(&s);}
    for(unsigned n=1;n<=2;n++) {s=hh_fresh();hh.fail_close_key=n;assert(hh_run(&s)==WA_UNEXPECTED && s.blocked && hh.keys && hh.closes==n);unsigned calls=hh.opens;assert(hh_run(&s)==WA_UNEXPECTED && wh_close(&s)==1 && hh.opens==calls);hh_discard(&s);}
    groups++;
    s=hh_fresh();hh.port_result=1;assert(hh_run(&s)==0 && s.ready);unsigned opens=hh.opens;assert(hh_run(&s)==WA_UNEXPECTED && hh.opens==opens && wh_close(&s)==0);
    s=hh_fresh();hh.missing_storage=hh.fail_directory=1;assert(hh_run(&s)==0 && !s.storage[0] && wh_close(&s)==0);
    s=hh_fresh();hh.missing_storage=hh.fail_append=1;assert(hh_run(&s)==0 && !s.storage[0] && wh_close(&s)==0);groups++;
    s=hh_fresh();assert(hh_run(&s)==0);s.acquiring=1;assert(wh_close(&s)==1 && s.blocked && hh.live==4);hh_discard(&s);
    assert(groups==12);printf("12 WIA hardware groups passed; registry, device port and event lifecycle; synthetic services only\n");return 0;
}
