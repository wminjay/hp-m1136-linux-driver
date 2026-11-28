/* SPDX-License-Identifier: GPL-2.0-or-later. No spooler, printer or device use. */
#include "language_monitor_win32.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static struct {
    struct lm_state state;uint32_t flags,last,tid;unsigned windows,fallback,no_module,no_proc,convert_fail;
    unsigned opens,port_alive,port_fail,port_dirty,port_null,starts,start_fail,writes,write_fail,write_short,write_over,reads,read_fail,read_over;
    unsigned ends,end_fail,closes,close_fail,data_calls,data_fail,data_over,pr_opens,pr_fail,pr_dirty,pr_alive,pr_closes,pr_close_fail,jobs,job_fail,reentrant;
    unsigned expect_output,idle;void *job_printer,*status_printer;uint16_t *printer;char calls[128];unsigned used;
} f;
static const uint16_t port_name[]={85,83,66,48,48,49,0},printer_name[]={80,114,105,110,116,101,114,0},out_name[]={111,117,116,0},datatype[]={82,65,87,0};
static void *handle(uintptr_t n) {
#if UINTPTR_MAX>UINT32_MAX
    n|=UINT64_C(0x123400000000);
#endif
    return (void *)n;
}
static void note(char c) {assert(f.used+1<sizeof(f.calls));f.calls[f.used++]=c;f.calls[f.used]=0;}
static void err(void *ctx,uint32_t n) {assert(ctx==&f);f.last=n;}
void SetLastError(uint32_t n) {f.last=n;}
static uint32_t thread(void *ctx) {assert(ctx==&f);return f.tid;}
uint32_t GetCurrentThreadId(void) {return f.tid;}
static int open_printer(void *ctx,const uint16_t *name,int unicode,void **out) {
    assert(ctx==&f && name==f.printer && unicode==!!(f.flags&LM_UNICODE) && !*out);note('P');f.pr_opens++;
    int fail=f.pr_opens==f.pr_fail;
    if(!fail || f.pr_dirty) {*out=handle(20+f.pr_opens);f.pr_alive++;if(f.flags&LM_LEGACY_STATUS && f.pr_opens==1)f.status_printer=*out;else f.job_printer=*out;}
    if(fail) {f.last=5;return 0;}return 3;
}
static int close_printer(void *ctx,void *p) {
    assert(ctx==&f && p && (p==f.job_printer||p==f.status_printer));note('C');f.pr_closes++;
    if(f.pr_closes==f.pr_close_fail) {f.last=6;return 0;}
    assert(f.pr_alive);f.pr_alive--;return 1;
}
static int set_job(void *ctx,void *p,uint32_t job,uint32_t command,int unicode) {
    assert(ctx==&f && p==f.job_printer && job==(f.idle?0u:123u) && command==7 && unicode==!!(f.flags&LM_UNICODE));note('J');f.jobs++;
    if(f.job_fail || !p) {f.last=5;return 0;}return 1;
}
static int copy_name(void *ctx,const uint16_t *text,int unicode,char *out,uint32_t n) {
    assert(ctx==&f && n==260);
    if(f.convert_fail)return 0;
    unsigned i=0;
    if(unicode) {while(i+1<n && text[i]) {out[i]=text[i]<128?(char)text[i]:'?';i++;}}
    else {const char *s=(const void *)text;while(i+1<n && s[i]) {out[i]=s[i];i++;}}
    out[i]=0;return (int)i+1;
}
int WideCharToMultiByte(uint32_t cp,uint32_t flags,const uint16_t *text,int chars,char *out,int n,const char *replacement,int *used) {
    assert(!cp && !flags && chars== -1 && !replacement && !used);return copy_name(&f,text,1,out,(uint32_t)n);
}
static int system_open(const void *text,void **out,void *defaults) {assert(!defaults);return open_printer(&f,text,1,out);}
static int system_close(void *p) {return close_printer(&f,p);}
static int system_job(void *p,uint32_t job,uint32_t level,const void *info,uint32_t command) {assert(!level && !info);return set_job(&f,p,job,command,1);}
void *GetModuleHandleA(const char *name) {assert(!strcmp(name,"SPOOLSS") || !strcmp(name,"WINSPOOL.DRV"));return f.no_module||(!strcmp(name,"SPOOLSS") && f.fallback)?NULL:handle(4);}
void *GetProcAddress(void *module,const char *name) {
    assert(module==handle(4));
    if(f.no_proc && ((!strcmp(name,"OpenPrinterW") && f.no_proc==1)||(!strcmp(name,"ClosePrinter") && f.no_proc==2)||(!strcmp(name,"SetJobW") && f.no_proc==3)))return NULL;
    if(!strcmp(name,"OpenPrinterW"))return (void *)system_open;
    if(!strcmp(name,"ClosePrinter"))return (void *)system_close;
    assert(!strcmp(name,"SetJobW"));return (void *)system_job;
}
static int port_open(const uint16_t *name,void **out) {
    assert(name==port_name && !*out);note('O');f.opens++;
    if(!f.port_null && (!f.port_fail || f.port_dirty)) {*out=handle(11);f.port_alive++;}
    if(f.port_fail) {f.last=5;return 0;}return 7;
}
static int port_start(void *p,const uint16_t *name,uint32_t job,uint32_t level,const void *data) {
    assert(p==handle(11) && name==f.printer && job==123 && data);note('S');f.starts++;
    const struct lm_doc1 *doc=data;
    assert(doc->name==printer_name && doc->type==datatype && (doc->output!=NULL)==f.expect_output);
    if(level==2)assert(((const struct lm_doc2 *)data)->job==99);
    if(f.start_fail) {f.last=5;return 0;}return 9;
}
static int port_write(void *p,const void *data,uint32_t n,uint32_t *done) {
    assert(p==handle(11) && n==4 && !memcmp(data,"test",4));note('W');f.writes++;
    if(f.reentrant)assert(!lm_base_end(&f.state) && f.last==5023);
    if(f.write_fail) {*done=999;f.last=5;return 0;}*done=f.write_over?n+1:f.write_short?n-1:n;return 7;
}
static int port_read(void *p,void *data,uint32_t n,uint32_t *done) {
    assert(p==handle(11) && n==4);note('R');f.reads++;
    if(f.read_fail) {f.last=5;return 0;}memcpy(data,"read",4);*done=f.read_over?n+1:n;return 3;
}
static int port_end(void *p) {assert(p==handle(11));note('E');f.ends++;return f.end_fail?0:5;}
static int port_close(void *p) {assert(p==handle(11));note('X');f.closes++;if(f.close_fail) {f.last=5;return 0;}assert(f.port_alive==1);f.port_alive=0;return 11;}
static int port_data(void *p,uint32_t control,const uint16_t *value,const void *in,uint32_t in_n,void *out,uint32_t out_n,uint32_t *done) {
    assert(p==handle(11) && control==0x11223344 && value==datatype && in_n==2 && !memcmp(in,"in",2) && out_n==5);note('D');f.data_calls++;
    if(f.data_fail) {f.last=5;return 0;}memcpy(out,"value",5);*done=f.data_over?6:5;return 13;
}
static int port_timeouts(void *p,const struct lm_timeouts *t,uint32_t reserved) {(void)p;(void)t;(void)reserved;assert(0);return 0;}
static int start(uint32_t level,const struct lm_doc2 *info) {return f.windows?lm_start_win32(&f.state,f.printer,123,level,info):lm_base_start(&f.state,f.printer,123,level,info);}
static int finish(void) {return f.windows?lm_end_win32(&f.state):lm_base_end(&f.state);}
static int close_port(void) {return f.windows?lm_close_win32(&f.state):lm_base_close(&f.state);}
int main(int argc,char **argv) {
    assert(argc==2);const char *test=argv[1];f.flags=LM_UNICODE|LM_NT;f.tid=99;f.printer=(uint16_t *)printer_name;
    if(!strncmp(test,"win32",5))f.windows=1;
    if(!strcmp(test,"legacy") || !strcmp(test,"legacy-output")) {f.flags=LM_LEGACY_STATUS;f.printer=(uint16_t *)(void *)"Printer";}
    if(!strcmp(test,"status-fail") || !strcmp(test,"status-dirty") || !strcmp(test,"status-close-fail"))f.flags|=LM_LEGACY_STATUS;
    if(!strcmp(test,"status-fail") || !strcmp(test,"status-dirty")) {f.pr_fail=1;f.pr_dirty=!strcmp(test,"status-dirty");}
    if(!strcmp(test,"port-fail") || !strcmp(test,"port-dirty")) {f.port_fail=1;f.port_dirty=!strcmp(test,"port-dirty");}
    if(!strcmp(test,"port-null"))f.port_null=1;
    if(!strcmp(test,"convert-fail"))f.convert_fail=1;
    const struct lm_backend backend={&f,err,thread,open_printer,close_printer,set_job,copy_name};
    struct lm_monitor lower={NULL,port_open,NULL,port_start,port_write,port_read,port_end,port_close,NULL,NULL,NULL,NULL,port_data,NULL};
    if(!strcmp(test,"missing-read"))lower.read=NULL;
    if(!strcmp(test,"missing-write"))lower.write=NULL;
    if(!strcmp(test,"missing-start"))lower.start=NULL;
    if(!strcmp(test,"missing-close"))lower.close=NULL;
    if(!strcmp(test,"missing-data"))lower.data=NULL;
    if(!strcmp(test,"timeout-slot-ignored"))lower.timeouts=port_timeouts;
    struct lm_monitor_legacy legacy={lower.enum_ports,lower.open,lower.open_ex,lower.start,lower.write,lower.read,lower.end,lower.close,lower.add,lower.configure,lower.remove,lower.data,lower.timeouts};
    const void *provider=f.flags&LM_NT?(const void *)&lower:(const void *)&legacy;
    int result=f.windows?lm_open_win32(&f.state,&lower,port_name,f.printer):lm_base_open(&f.state,&backend,provider,port_name,f.printer,f.flags);
    if(f.port_fail || f.port_null || f.pr_dirty) {
        assert(!result && f.state.blocked==(f.port_dirty||f.port_null||f.pr_dirty));
        if(f.state.blocked) {unsigned calls=f.used;assert(!close_port() && f.used==calls);}goto done;
    }
    assert(result==7 && f.opens==1 && f.state.magic==LM_MAGIC && f.state.port_owned);
    assert(!f.state.lower.timeouts);
    if(!f.convert_fail)assert(!strcmp(f.state.printer_name,"Printer"));
    if(!strcmp(test,"invalid")) {
        assert(!lm_base_start(&f.state,NULL,123,1,NULL) && f.last==87 && !f.pr_opens);
        assert(lm_base_open(&f.state,&backend,provider,port_name,f.printer,f.flags)==0 && f.last==5023);assert(close_port()==11);goto clean;
    }
    if(!strcmp(test,"win32-invalid")) {assert(!lm_start_win32(NULL,NULL,0,0,NULL) && f.last==87);assert(close_port()==11);goto clean;}
    if(!strcmp(test,"end-idle")) {f.idle=1;assert(finish()==1 && f.ends==1 && f.jobs==1 && !f.pr_closes && !f.state.last_set_job_result);assert(close_port()==11);goto clean;}
    if(!strcmp(test,"job-open-fail") || !strcmp(test,"job-open-dirty")) {f.pr_fail=1;f.pr_dirty=!strcmp(test,"job-open-dirty");}
    if(!strcmp(test,"start-fail") || !strcmp(test,"start-close-fail"))f.start_fail=1;
    if(!strcmp(test,"start-close-fail") || !strcmp(test,"job-close-fail"))f.pr_close_fail=1;
    if(!strcmp(test,"status-close-fail"))f.pr_close_fail=2;
    if(!strcmp(test,"win32-fallback"))f.fallback=1;
    if(!strcmp(test,"win32-no-module"))f.no_module=1;
    if(!strcmp(test,"win32-no-open"))f.no_proc=1;
    if(!strcmp(test,"win32-no-close"))f.no_proc=2;
    if(!strcmp(test,"win32-no-setjob"))f.no_proc=3;
    uint32_t level=1;struct lm_doc2 doc={{printer_name,NULL,datatype},0,99};
    if(strstr(test,"output"))doc.info.output=out_name;
    if(!strncmp(test,"channel",7)) {level=2;doc.mode=1;}
    f.expect_output=doc.info.output && (!(f.flags&LM_NT)||level!=1);
    uint16_t special[]={0x100,0};if(!strcmp(test,"unicode-zero-low"))f.printer=special;
    result=start(level,&doc);
    if(f.start_fail || !lower.start || f.pr_dirty || f.pr_fail==1 || f.no_module || f.no_proc==1 || !strcmp(test,"unicode-zero-low")) {
        if(!strcmp(test,"status-fail")) {assert(result==9);goto running;}
        assert(!result);
        if(f.state.blocked) {unsigned calls=f.used;assert(!close_port() && f.used==calls);goto done;}
        assert(!f.state.printer && !f.pr_alive && !f.jobs);
        if(f.no_module)assert(f.last==126);
        if(f.no_proc==1)assert(f.last==127);
        assert(close_port()==11);goto clean;
    }
running:
    assert(result==9 && f.state.job==123 && f.state.owner_thread==99 && f.state.printer_owned);
    assert(doc.info.output==(strstr(test,"output")?out_name:NULL));
    if(!strncmp(test,"channel",7))assert(f.state.channel_thread==(doc.info.output?0u:99u));
    if(!strcmp(test,"close-active"))assert(!close_port() && f.last==170 && !f.closes && !f.ends && !f.jobs);
    if(!strcmp(test,"write-fail"))f.write_fail=1;
    if(!strcmp(test,"write-short"))f.write_short=1;
    if(!strcmp(test,"write-over"))f.write_over=1;
    if(!strcmp(test,"reentrant"))f.reentrant=1;
    uint32_t count=0;f.last=99;result=f.windows?lm_write_win32(&f.state,"test",4,&count):lm_base_write(&f.state,"test",4,&count);
    if(f.write_fail || f.write_over) {assert(!result && f.state.blocked && f.state.output_uncertain);unsigned calls=f.used;assert(!finish() && !close_port() && f.used==calls && !f.jobs);goto done;}
    if(lower.write)assert(result==7 && count==(f.write_short?3u:4u));else assert(!result && f.last==99 && !f.state.blocked);
    if(!strcmp(test,"read-fail"))f.read_fail=1;
    if(!strcmp(test,"read-over"))f.read_over=1;
    char bytes[5]={0};count=0;f.last=99;result=f.windows?lm_read_win32(&f.state,bytes,4,&count):lm_base_read(&f.state,bytes,4,&count);
    if(f.read_over) {assert(!result && f.state.blocked && f.last==1117);goto done;}
    if(f.read_fail)assert(!result && f.last==5);
    else if(lower.read)assert(result==3 && count==4 && !memcmp(bytes,"read",4));else assert(!result && f.last==99);
    if(!strcmp(test,"data-fail"))f.data_fail=1;
    if(!strcmp(test,"data-over"))f.data_over=1;
    uint32_t control=!strcmp(test,"data-zero")?0:0x11223344;count=0;
    result=f.windows?lm_data_win32(&f.state,control,datatype,"in",2,bytes,5,&count):lm_base_data(&f.state,control,datatype,"in",2,bytes,5,&count);
    if(f.data_over) {assert(!result && f.state.blocked && f.last==1117);goto done;}
    if(!control || !lower.data || f.data_fail)assert(!result && f.last==87);else assert(result==13 && count==5 && !memcmp(bytes,"value",5));
    if(!strcmp(test,"end-fail"))f.end_fail=1;
    if(!strcmp(test,"setjob-fail"))f.job_fail=1;
    if(!strcmp(test,"suppress-sent"))f.state.suppress_sent=1;
    if(!strcmp(test,"channel-other-thread"))f.tid=101;
    result=finish();
    if(f.pr_close_fail==1 || f.no_proc==2) {assert(!result && f.state.blocked && f.state.printer_owned);goto done;}
    assert(result==1 && f.ends==1 && f.state.last_end_result==(f.end_fail?0:5) && !f.state.job && !f.state.owner_thread);
    assert(f.jobs==(!f.state.suppress_sent && f.no_proc!=3?1u:0u));
    if(!strcmp(test,"channel-other-thread"))assert(f.state.channel_thread==99);
    else assert(!f.state.channel_thread);
    if(!strcmp(test,"close-fail"))f.close_fail=1;
    result=close_port();
    if(f.close_fail || !lower.close || f.pr_close_fail==2) {assert(!result && f.state.blocked);goto done;}
    assert(result==11);
clean:
    assert(!f.state.magic && !f.state.port_owned && !f.state.printer_owned && !f.state.status_owned && !f.port_alive && !f.pr_alive);
    if(!strcmp(test,"normal"))assert(!strcmp(f.calls,"OPSWRDEJCX"));
done:
    printf("%s language monitor base passed; synthetic port/spooler only\n",test);return 0;
}
