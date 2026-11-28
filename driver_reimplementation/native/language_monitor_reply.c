/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_reply.h"
#if defined(_WIN32) && !defined(LM_TEST_API)
LM_IMPORT double __cdecl strtod(const char *,char **);
int _fltused=0;
#else
#include <stdlib.h>
#endif
static void zero(void *p,size_t n) {unsigned char *d=p;for(size_t i=0;i<n;i++)d[i]=0;}
static void copy(void *p,const void *q,size_t n) {unsigned char *d=p;const unsigned char *s=q;for(size_t i=0;i<n;i++)d[i]=s[i];}
static uint32_t length(const char *s) {uint32_t n=0;while(s[n])n++;return n;}
static int white(char c) {return c==' '||c=='\t'||c=='\r'||c=='\n'||c=='\v'||c=='\f';}
static int report_white(char c) {return c==' '||c=='\r'||c=='\n';}
static const char *find(const char *s,const char *word) {for(;*s;s++) {uint32_t n=0;while(word[n]&&s[n]&&word[n]==s[n])n++;if(!word[n])return s;}return *word?NULL:s;}
static int equal_ci(const char *a,const char *b) {for(;;a++,b++) {unsigned char x=(unsigned char)*a,y=(unsigned char)*b;if(x>='A'&&x<='Z')x+=32;if(y>='A'&&y<='Z')y+=32;if(x!=y)return 0;if(!x)return 1;}}
/* scanf literal/whitespace matching; conversion follows separately. */
static const char *prefix(const char *s,const char *format) {while(*format) {if(white(*format)) {while(white(*format))format++;while(white(*s))s++;}else {if(*s++!=*format++)return NULL;}}return s;}
static int decimal(const char *s,uint32_t *out,int saturate) {
    while(white(*s))s++;
    int negative=*s=='-';if(*s=='+'||*s=='-')s++;
    if(*s<'0'||*s>'9')return 0;
    uint32_t n=0;int overflow=0;
    while(*s>='0'&&*s<='9') {uint32_t digit=(uint32_t)(*s++-'0');if(n>UINT32_MAX/10u||(n==UINT32_MAX/10u&&digit>UINT32_MAX%10u))overflow=1;n=n*10u+digit;}
    *out=saturate&&overflow?UINT32_MAX:negative?0u-n:n;return 1;
}
static int scan(const char *s,const char *format,uint32_t *out) {const char *p=prefix(s,format);return p?decimal(p,out,0):0;}
static const struct lmp_map defaults[]={{10007,1024,{0}},{10023,1024,{0}},{10031,512,{0}},{42000,8,{0}},{42001,8,{0}}};
static const struct lmp_map common[]={{10001,0,{0}},{10002,128,{0}},{10003,32768,{0}},{10004,512,{0}},{30016,2097152,{0}},{40010,262144,{0}},{40021,4194304,{0}}};
int LM_CALL lmp_status_map(uint32_t code,const struct lmp_map *custom,uint32_t count,struct lmp_status *out) {
    if(!out||(!custom&&count))return 0;
    out->code=code;out->severity=code<19999?3:code<20000?30000:2;out->mask=0;
    for(uint32_t i=0;i<count&&custom[i].code;i++)if(custom[i].code==code) {out->mask=custom[i].mask;return 1;}
    for(uint32_t i=0;i<sizeof(common)/sizeof(common[0]);i++)if(common[i].code==code) {out->mask=common[i].mask;return 1;}
    if(code-11000u<1000u||code-41000u<1000u)out->mask=16;
    else if(code-30000u<1000u)out->mask=64;
    else if(code-42000u<1000u)out->mask=8;
    else if(code-50000u<1000u)out->mask=2;
    else out->severity=0;
    return 1;
}
uint32_t LM_CALL lmp_duplex(const char *text) {
    if(!text)return 0;
    volatile double value=strtod(text,NULL)*2.0+4.0;
    union {double value;uint64_t bits;} bits;bits.value=value;
    uint32_t exponent=(uint32_t)(bits.bits>>52)&2047u;if(exponent<1023||exponent>=1086)return 0;
    uint64_t magnitude=(bits.bits&UINT64_C(0xfffffffffffff))|UINT64_C(0x10000000000000);uint32_t power=exponent-1023;
    magnitude=power>=52?magnitude<<(power-52):magnitude>>(52-power);
    if(bits.bits>>63)magnitude=0u-magnitude;
    return (uint32_t)magnitude;
}
static int effect(struct lmp_state *s,int result) {if(result<0)s->blocked=1;else if(!result)s->ordinary_failures++;return !s->blocked;}
static int notify(struct lmp_state *s,uint32_t event,const void *p,uint32_t n) {return effect(s,s->effects.notify(s->effects.context,2,event,p,n));}
static int write_setting(struct lmp_state *s,const char *name,uint32_t value) {return effect(s,s->effects.write_setting(s->effects.context,name,value));}
static uint32_t setting(struct lmp_state *s,const char *name) {uint32_t n=0;int ok=s->effects.read_setting(s->effects.context,name,&n);effect(s,ok);return ok>0?n:0;}
static int token(struct lmp_state *s,const char *frame,const char *format,char *out,uint32_t capacity) {
    const char *p=prefix(frame,format);if(!p)return 0;while(white(*p))p++;
    uint32_t n=0;while(p[n]&&!white(p[n]))n++;if(!n)return 0;
    if(n>=capacity) {out[0]=0;s->rejected_tokens++;return 0;}copy(out,p,n);out[n]=0;return 1;
}
static int inquiry(struct lmp_state *s,const char *p) {
    uint32_t n=0;
    if(token(s,p,"@PJL INQUIRE SERVICEID\n",s->service_id,sizeof(s->service_id))) {decimal(s->service_id,&n,1);write_setting(s,"BornDate",n);return 1;}
    if(token(s,p,"@PJL INQUIRE DUPLEXIMAGEADJUST\n",s->duplex,sizeof(s->duplex))) {if(!setting(s,"RecentChange")&&!s->blocked)write_setting(s,"DuplexImageOffset",lmp_duplex(s->duplex));return 1;}
    if(token(s,p,"@PJL INQUIRE QUIETMODE ",s->quiet,sizeof(s->quiet))) {if(!setting(s,"RecentChange")&&!s->blocked)write_setting(s,"QuietMode",equal_ci(s->quiet,"ON"));return 1;}
    if(token(s,p,"@PJL INQUIRE POWERSAVETIME ",s->power_save,sizeof(s->power_save))) {
        if(!setting(s,"RecentChange")&&!s->blocked) {decimal(s->power_save,&n,1);if(n&&!write_setting(s,"AutoOff",n))return 1;write_setting(s,"AutoOffCheck",n!=0);}return 1;
    }
    if(token(s,p,"@PJL INQUIRE INACTIVEOFFTIME ",s->power_down,sizeof(s->power_down))) {if(!setting(s,"RecentChange")&&!s->blocked) {decimal(s->power_down,&n,1);write_setting(s,"PowerDown",n);}return 1;}
    return token(s,p,"@PJL INQUIRE LANG\r\n",s->language,sizeof(s->language));
}
static int pending_job(struct lmp_state *s,uint32_t job,uint32_t code) {return effect(s,s->effects.pending_job(s->effects.context,job,code));}
static int event(struct lmp_state *s,uint32_t mask) {return effect(s,s->effects.events(s->effects.context,mask));}
static void reports(struct lmp_state *s,char *body,const char *section) {effect(s,s->effects.store_report(s->effects.context,section,body,length(body)));}
static void supplies(struct lmp_state *s,const char *body) {
    static const char *const colors[]={"CYAN","MAGENTA","YELLOW","BLACK"};static const char *const sections[]={"CyanSupply","MagentaSupply","YellowSupply","BlackSupply"};
    const char *p=body;
    while((p=find(p,"CARTRIDGE = "))!=NULL) {
        p+=12;while(report_white(*p))p++;uint32_t n=0;while(p[n]&&!report_white(p[n]))n++;if(!n||!p[n])return;
        unsigned index=0;for(;index<4;index++)if(length(colors[index])==n) {uint32_t i=0;while(i<n&&p[i]==colors[index][i])i++;if(i==n)break;}
        if(index==4)return;
        const char *start=p+n+1,*end=find(start,"\r\n\r\n");if(!end)return;
        int ok=s->effects.store_report(s->effects.context,sections[index],start,(uint32_t)(end+2-start));if(!effect(s,ok)||!ok)return;p=end+3;
    }
}
static void parse(struct lmp_state *s,char *p) {
    s->last_kind=0;
    if(s->effects.class_hook) {int result=s->effects.class_hook(s->effects.context,p,length(p));if(result<0) {s->blocked=1;return;}if(result) {s->last_kind=1;return;}}
    else if(s->default_hook&&inquiry(s,p)) {s->last_kind=1;return;}
    if(s->blocked)return;
    if(find(p,"ONLINE=FALSE")) {s->offline=1;if(!effect(s,s->effects.online(s->effects.context,0)))return;}
    else if(find(p,"ONLINE=TRUE")) {s->offline=0;if(!effect(s,s->effects.online(s->effects.context,1)))return;}
    uint32_t job=0;const char *name=find(p,"NAME=");
    if(find(p,"USTATUS JOB\r\nSTART")) {int valid=name&&scan(name,"NAME=\"",&job);s->last_kind=2;notify(s,0,valid?&job:NULL,valid?4:0);return;}
    if(find(p,"USTATUS JOB\r\nEND")) {
        int bad=find(p,"RESULT")&&!find(p,"RESULT=OK")&&!find(p,"RESULT=CANCELED");int valid=name&&(scan(name,"NAME=\"",&job)||scan(name,"NAME=",&job));s->last_kind=3;
        if(!notify(s,1,valid?&job:NULL,valid?4:0))return;
        if(s->named_job) {if(job==s->current_job)s->cancel_requested=1;if(!pending_job(s,job,7))return;if(job&&s->wait_job==job&&!event(s,LMP_DONE))return;}
        else {s->cancel_requested=1;if(!event(s,LMP_DONE))return;if(s->stop_after_end)s->exit_requested=1;}
        int deleting=s->effects.deleting(s->effects.context);if(deleting<0) {s->blocked=1;return;}if(!deleting&&bad)s->exit_requested=1;return;
    }
    if(find(p,"USTATUS JOB\r\nCANCELED")) {
        int valid=name&&(scan(name,"NAME=\"",&job)||scan(name,"NAME=",&job));s->last_kind=4;if(!notify(s,1,valid?&job:NULL,valid?4:0))return;
        if(s->named_job) {if(!pending_job(s,job,3))return;if(job&&s->wait_job==job)(void)event(s,LMP_DONE);}return;
    }
    if(s->sync_end[0]&&find(p,s->sync_end)) {s->exit_requested=1;s->last_kind=5;return;}
    if(s->sync_wait[0]&&find(p,s->sync_wait)) {s->last_kind=6;event(s,LMP_SYNC);return;}
    if(find(p,"USTATUS PAGE")) {s->last_kind=7;notify(s,2,NULL,0);return;}
    uint32_t value=0;
    if(scan(p,"@PJL INFO MEMORY\r\nTOTAL=",&value)) {s->last_kind=8;write_setting(s,"Memory",value);return;}
    if(scan(p,"@PJL INFO PAGECOUNT\n",&value)||scan(p,"@PJL INFO PAGECOUNT\nPAGECOUNT = ",&value)) {s->last_kind=9;write_setting(s,"PageCount",value);return;}
    if(scan(p,"@PJL INFO STATUS\r\nCODE=",&value)||scan(p,"@PJL USTATUS DEVICE\r\nCODE=",&value)||scan(p,"@PJL USTATUS TIMED\r\nCODE=",&value)) {
        s->last_kind=10;if(s->effects.status_gate) {int gate=s->effects.status_gate(s->effects.context);if(gate<0)s->blocked=1;if(gate<=0)return;}
        lmp_status_map(value,s->custom,s->custom_count,&s->last_status);
        if(!effect(s,s->effects.status(s->effects.context,s->last_status.severity,s->last_status.mask))||!notify(s,3,&value,4))return;
        uint32_t n=length(p),skip=n<20?n:20;notify(s,18,p+skip,n-skip);return;
    }
    static const char *const heads[]={"@PJL INFO UTMEMORY\r\n","@PJL INFO UTPRINT\r\n","@PJL INFO UTPAPER\r\n","@PJL INFO UTPRODSETTING\r\n","@PJL INFO PRODINFO\r\n","@PJL INFO LOG\r\n","@PJL INFO TRACKING\r\n","@PJL INFO SUPPLIES\r\n","@PJL INFO CONFIGPAGE\r\n","@PJL INFO NETWORK\r\n"};
    static const char *const sections[]={"Memory","PrintSettings","PaperSettings","ProductSettings","ProductInformation","LogInformation","TrackingInformation","BlackSupply","PrintSettings","NetInfo"};
    for(uint32_t i=0;i<10;i++)if(find(p,heads[i])==p) {
        s->last_kind=11+i;char *body=p+length(heads[i]);if(!notify(s,4+i,body,length(body)))return;
        if(i==7&&find(body,"CARTRIDGE = "))supplies(s,body);else reports(s,body,sections[i]);return;
    }
    if(find(p,"@PJL INFO CONFIG\r\n")==p) {
        s->last_kind=21;char *body=p+18;value=0;(void)scan(body,"IN TRAYS [",&value);if(!write_setting(s,"InTrays",value))return;
        if(!write_setting(s,"InTray1",find(body,"INTRAY1 PRIORITY\r\n")||find(body,"INTRAY1 MP\r\n")))return;
        for(uint32_t i=2;i<=4;i++) {char text[]="INTRAY2 PAPERTRAY\r\n",key[]="InTray2";text[6]=(char)('0'+i);key[6]=(char)('0'+i);if(!write_setting(s,key,find(body,text)!=NULL))return;}return;
    }
}
int LM_CALL lmp_initialize(struct lmp_state *s,const struct lmp_effects *e,const struct lmp_map *maps,uint32_t count) {
    if(!s||!e||(!maps&&count)||!e->read_setting||!e->write_setting||!e->notify||!e->online||!e->pending_job||!e->deleting||!e->events||!e->status||!e->store_report)return 0;
    if(s->magic||s->busy||s->blocked)return 0;
    zero(s,sizeof(*s));s->magic=LMP_MAGIC;s->default_hook=1;copy(&s->effects,e,sizeof(*e));s->custom=maps?maps:defaults;s->custom_count=maps?count:5;copy(s->language,"unknown",8);return 1;
}
static int enter(struct lmp_state *s) {if(!s||s->magic!=LMP_MAGIC||s->busy||s->blocked)return 0;s->busy=1;return 1;}
static int leave(struct lmp_state *s) {s->busy=0;return !s->blocked;}
static void frame(struct lmp_state *s,const unsigned char *p,uint32_t n) {for(uint32_t i=0;i<n;i++) {unsigned char c=p[i];if(!c)s->replaced_nul++;s->frame[i]=c?(char)c:'!';}s->frame[n]=0;s->frames++;parse(s,s->frame);}
int LM_CALL lmp_frame(struct lmp_state *s,const void *p,uint32_t n) {if((!p&&n)||n>=LMP_CAPACITY||!enter(s))return 0;frame(s,p,n);return leave(s);}
int LM_CALL lmp_batch(struct lmp_state *s,const void *data,uint32_t n) {
    if((!data&&n)||n>=LMP_CAPACITY||!enter(s))return 0;
    (void)lmp_batch_locked(s,data,n);return leave(s);
}
int lmp_batch_locked(struct lmp_state *s,const void *data,uint32_t n) {
    if(!s||s->magic!=LMP_MAGIC||!s->busy||s->blocked||(!data&&n)||n>=LMP_CAPACITY)return 0;
    const unsigned char *input=data;for(uint32_t i=0;i<n;i++) {unsigned char c=input[i];if(!c)s->replaced_nul++;s->raw[i]=c?(char)c:'!';}s->raw[n]=0;
    const unsigned char *p=(const void *)s->raw;uint32_t start=0;s->batches++;s->unprocessed_offset=s->unprocessed_bytes=0;
    for(uint32_t i=0;i<n&&!s->blocked;i++)if(p[i]=='\f') {frame(s,p+start,i-start);start=i+1;}
    if(s->blocked) {s->unprocessed_offset=start;s->unprocessed_bytes=n-start;}else s->dropped_tail+=n-start;
    return !s->blocked;
}
int LM_CALL lmp_properties(const void *data,uint32_t n,const char *section,lmp_property_visitor visitor,void *context) {
    if((!data&&n)||!section||!visitor)return 0;
    const char *p=data;uint32_t at=0;
    while(at<n) {
        while(at<n&&report_white(p[at]))at++;
        if(at==n)return 1;
        uint32_t key=at,separator=at;while(separator+2<n&&!(p[separator]==' '&&p[separator+1]=='='&&p[separator+2]==' '))separator++;
        if(separator+2>=n)return 0;
        uint32_t value=separator+3,end=value;while(end+1<n&&!(p[end]=='\r'&&p[end+1]=='\n'))end++;if(end+1>=n)return 0;
        if(separator-key==10) {uint32_t i=0;while(i<10&&p[key+i]=="MARSLOGEND"[i])i++;if(i==10)return 1;}
        if(visitor(context,section,p+key,separator-key,p+value,end-value)<0)return 0;
        at=end+1;
    }
    return 1;
}
