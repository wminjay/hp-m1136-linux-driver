/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_hardware.h"
#define WH_FAIL ((int32_t)0x80004005u)
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static int valid(const struct wh_state *s) {
    return s && s->services.open_key && s->services.query && s->services.close_key && s->services.windows_directory && s->services.append_path && s->services.port_name && s->services.open_file && s->services.create_event && s->services.close_handle;
}
static int terminated(const uint16_t *p,uint32_t bytes,uint32_t capacity) {
    if(bytes<2 || bytes>capacity*2 || (bytes&1))return 0;
    for(uint32_t i=0;i<bytes/2;i++)if(!p[i])return 1;
    return 0;
}
static int key_close(struct wh_state *s) {
    if(!s->key)return 0;
    if(s->services.close_key(s->services.context,s->key)) {s->blocked=1;return 1;}
    s->key=NULL;return 0;
}
int wh_close(struct wh_state *s) {
    if(!valid(s) || s->blocked)return 1;
    if(s->acquiring) {s->blocked=1;return 1;}
    s->ready=0;
    if(key_close(s))return 1;
    for(unsigned i=0;i<3;i++)if(s->events[i]) {
        if(s->services.close_handle(s->services.context,s->events[i])) {s->blocked=1;return 1;}
        s->events[i]=NULL;
    }
    if(s->file) {
        if(s->services.close_handle(s->services.context,s->file)) {s->blocked=1;return 1;}
        s->file=NULL;
    }
    return 0;
}
static uint32_t yes(struct wh_state *s,const uint16_t *name) {
    uint16_t value[128]={0};uint32_t type=0,bytes=sizeof(value);
    if(s->services.query(s->services.context,s->key,name,&type,value,&bytes) || type!=1 || !terminated(value,bytes,128))return 0;
    return (value[0]=='Y' || value[0]=='y') && (value[1]=='E' || value[1]=='e') && (value[2]=='S' || value[2]=='s') && !value[3];
}
static int space(uint16_t c) {return c==' ' || (c>=9 && c<=13);}
static unsigned digit(uint16_t c) {return c>='0' && c<='9'?c-'0':c>='A' && c<='F'?c-'A'+10:c>='a' && c<='f'?c-'a'+10:99;}
static uint32_t number(const uint16_t *p) {
    while(space(*p))p++;
    int negative=*p=='-';if(*p=='-' || *p=='+')p++;
    unsigned base=10;
    if(*p=='0') {base=8;if((p[1]=='x' || p[1]=='X') && digit(p[2])<16) {base=16;p+=2;}}
    uint32_t value=0;int overflow=0;
    for(unsigned d;(d=digit(*p))<base;p++) {
        if(value>(UINT32_MAX-d)/base)overflow=1;
        if(!overflow)value=value*base+d;
    }
    return overflow?UINT32_MAX:negative?0u-value:value;
}
static void resolutions(struct wh_state *s) {
    uint16_t value[128]={0};uint32_t type=0,bytes=sizeof(value);s->resolution_count=0;
    if(s->services.query(s->services.context,s->key,u"Resolutions",&type,value,&bytes) || type!=1 || !terminated(value,bytes,128))return;
    uint16_t *p=value;
    while(*p && s->resolution_count<20) {
        while(*p==' ' || *p==',')p++;
        if(!*p)break;
        uint16_t *start=p;while(*p && *p!=' ' && *p!=',')p++;
        uint16_t end=*p;*p=0;s->resolutions[s->resolution_count++]=number(start);
        if(!end)break;
        p++;
    }
}
static int32_t opened_key(struct wh_state *s,void *parent) {
    int32_t status=s->services.open_key(s->services.context,parent,&s->key);
    if((status && s->key) || (!status && !s->key)) {s->blocked=1;return WA_UNEXPECTED;}
    return status;
}
int32_t wh_initialize(struct wh_state *s,void *control,uint32_t version,void *key,void *module) {
    (void)version;
    if(!valid(s) || !control || !key)return WA_INVALIDARG;
    if(s->blocked || s->ready || s->file || s->key)return WA_UNEXPECTED;
    void *c=s->services.context;int32_t hr=opened_key(s,key);
    if(s->blocked)return WA_UNEXPECTED;
    if(!hr) {
        uint32_t type=1,bytes=sizeof(s->storage);zero(s->storage,sizeof(s->storage));
        int32_t queried=s->services.query(c,s->key,u"StoragePath",&type,s->storage,&bytes);
        if(queried || !terminated(s->storage,bytes,260)) {
            zero(s->storage,sizeof(s->storage));uint32_t n=s->services.windows_directory(c,s->storage,260);
            if(!n || n>=260 || !s->services.append_path(c,s->storage,u"ServiceProfiles\\LocalService\\Documents\\WIADRIVER\\STORAGE"))zero(s->storage,sizeof(s->storage));
        }
        if(key_close(s))return WA_UNEXPECTED;
    }
    if(module)s->module=module;
    zero(s->port,sizeof(s->port));hr=s->services.port_name(c,control,s->port,260);
    if(hr<0)return hr;
    if(!s->port[0] || !terminated(s->port,sizeof(s->port),260))return WA_INVALIDARG;
    hr=s->services.open_file(c,s->port,&s->file);
    if(hr<0 || !s->file) {
        if(s->file) {s->blocked=1;return WA_UNEXPECTED;}
        return hr<0?hr:WA_UNEXPECTED;
    }
    for(unsigned i=0;i<3;i++) {
        hr=s->services.create_event(c,&s->events[i]);
        if(hr<0 || !s->events[i]) {
            if(hr<0 && s->events[i]) {s->blocked=1;return WA_UNEXPECTED;}
            if(hr>=0)hr=WA_UNEXPECTED;
            goto failed;
        }
    }
    hr=opened_key(s,key);if(s->blocked)return WA_UNEXPECTED;
    if(hr) {hr=WH_FAIL;goto failed;}
    s->adf=yes(s,u"ADF");s->scroll_feeder_only=yes(s,u"ScrollFeederOnly");resolutions(s);
    if(key_close(s))return WA_UNEXPECTED;
    s->ready=1;return 0;
failed:
    return wh_close(s)?WA_UNEXPECTED:hr;
}
