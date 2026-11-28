/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic APIs, no device access. */
#include "language_monitor_system.h"
#define GetProcAddress old_GetProcAddress
#define GetModuleHandleA old_GetModuleHandleA
#define main old_stream_main
#include "test_language_monitor_stream.c"
#undef main
#undef GetProcAddress
#undef GetModuleHandleA
#include <stdlib.h>
static struct {
    struct lmn_port port;struct lmn_state native;struct lme_state end;
    unsigned active,cs_inits,cs_enters,cs_leaves,cs_deletes,depth,init_fail,symbol_fallback,module_fallbacks,aux_fallback,primary_misses,spoolss_fallbacks;
    unsigned opens,closes,alive,open_fail,open_dirty,open_null,close_fail,missing;
    unsigned allocs,frees,alloc_fail,free_fail,heap_alive,job_calls,printer_calls,enum_calls,job_ansi,job_unicode;
    unsigned first_fail,second_fail,small,oversize,overread,jobs,returned,enum_empty,enum_bad_count,enum_short;
    unsigned setjobs,commands[8],setjob_fail,setprinter_calls,setprinter_fail,reg_calls,reg_fail;
    unsigned events,event_fail,listener_calls,listener_fail,broadcasts,no_delivery,broker_fail,signals,signal_fail,ui_calls,reentry;
    unsigned release_calls,start_calls,stop_calls,resets,waits,base_sent;
    uint32_t status,signal_job,last_access,packets[4][5];
    char calls[256];unsigned used;
} h;
static void note_system(char c) {assert(h.used+1<sizeof(h.calls));h.calls[h.used++]=c;h.calls[h.used]=0;}
void *LocalAlloc(uint32_t flags,size_t bytes) {assert(flags==0x40&&bytes&&bytes<1024*1024);note_system('A');h.allocs++;if(h.alloc_fail==h.allocs) {f.last=8;return NULL;}void *p=calloc(1,bytes);assert(p);h.heap_alive++;return p;}
void *LocalFree(void *p) {assert(p&&h.heap_alive);note_system('F');h.frees++;if(h.free_fail==h.frees) {f.last=6;return p;}free(p);h.heap_alive--;return NULL;}
uint16_t GetSystemDefaultLangID(void) {note_system('L');return 0x407;}
int SetEvent(void *p) {assert(p==handle(800));note_system('E');h.events++;if(h.event_fail) {f.last=6;return 0;}return 1;}
int InitializeCriticalSectionAndSpinCount(struct lmn_cs *cs,uint32_t spin) {assert(cs==&h.port.cs&&!spin);h.cs_inits++;if(h.init_fail) {f.last=8;return 0;}cs->debug=handle(801);return 1;}
void EnterCriticalSection(struct lmn_cs *cs) {assert(cs==&h.port.cs&&cs->debug==handle(801));h.cs_enters++;h.depth++;}
void LeaveCriticalSection(struct lmn_cs *cs) {assert(cs==&h.port.cs&&h.depth);h.cs_leaves++;h.depth--;}
void DeleteCriticalSection(struct lmn_cs *cs) {assert(cs==&h.port.cs&&!h.depth);h.cs_deletes++;cs->debug=NULL;}
static int system_open(const char *name,void **out,const struct lms_printer_defaults *d) {
    assert(!strcmp(name,"Printer")&&!*out&&d&&!d->datatype&&!d->devmode&&(d->access==8||d->access==0xf000c));note_system('O');h.opens++;h.last_access=d->access;
    if(h.open_fail==h.opens) {if(h.open_dirty) {*out=handle(1000+h.opens);h.alive++;f.aux_alive++;}f.last=5;return 0;}
    if(!h.open_null) {*out=handle(1000+h.opens);h.alive++;f.aux_alive++;}return 1;
}
static int system_close(void *p) {if(p==handle(20))return close_printer(p);assert(p&&h.alive);note_system('C');h.closes++;if(h.close_fail==h.closes) {f.last=6;return 0;}h.alive--;f.aux_alive--;return 1;}
static int get_job(void *p,uint32_t job,uint32_t level,void *out,uint32_t bytes,uint32_t *needed) {
    assert(p==handle(20)&&job==123&&level==1);note_system('J');h.job_calls++;
    if(!bytes) {assert(!out);*needed=h.small?sizeof(struct lmn_job1)-1:h.oversize?h.port.query_budget+1:sizeof(struct lmn_job1)+16;f.last=h.first_fail==1?5:122;return 0;}
    assert(out&&bytes>=sizeof(struct lmn_job1));*needed=h.overread?bytes+1:bytes;
    ((struct lmn_job1 *)out)->status=h.status;if(h.second_fail==1) {f.last=5;return 0;}return 1;
}
static int get_printer(void *p,uint32_t level,void *out,uint32_t bytes,uint32_t *needed) {
    assert(p&&p!=handle(20)&&h.alive&&level==2);note_system('P');h.printer_calls++;
    if(!bytes) {assert(!out);*needed=h.small?sizeof(struct lmn_printer2)-1:h.oversize?h.port.query_budget+1:sizeof(struct lmn_printer2)+16;f.last=h.first_fail==1?5:122;return 0;}
    assert(out&&bytes>=sizeof(struct lmn_printer2));*needed=h.overread?bytes+1:bytes;((struct lmn_printer2 *)out)->jobs=h.jobs;
    if(h.second_fail==1) {f.last=5;return 0;}return 1;
}
static int enum_jobs(void *p,uint32_t first,uint32_t jobs,uint32_t level,void *out,uint32_t bytes,uint32_t *needed,uint32_t *returned) {
    assert(p&&p!=handle(20)&&h.alive&&!first&&jobs==h.jobs&&level==2);note_system('N');h.enum_calls++;
    if(!bytes) {assert(!out);*returned=0;*needed=h.enum_empty?0:(uint32_t)(h.returned*sizeof(struct lmn_job2)+16);f.last=h.first_fail==2?5:122;return h.enum_empty?1:0;}
    assert(out&&bytes>=h.returned*sizeof(struct lmn_job2));*needed=h.enum_short?sizeof(struct lmn_job2)-1:h.overread==2?bytes+1:bytes;*returned=h.enum_bad_count?h.jobs+1:h.returned;
    struct lmn_job2 *items=out;for(unsigned i=0;i<h.returned;i++)items[i].status=i==1?1:i==3?16:0;
    if(h.second_fail==2) {f.last=5;return 0;}return 1;
}
static int system_job(void *p,uint32_t job,uint32_t level,const void *info,uint32_t code) {
    if(p==handle(20)) {h.base_sent++;return set_job_w(p,job,level,info,code);}
    assert(p&&h.alive&&job==123&&!level&&!info&&h.setjobs<8);note_system('j');h.commands[h.setjobs++]=code;
    if(code==h.setjob_fail) {f.last=5;return 0;}return 1;
}
static int system_printer(void *p,uint32_t level,const void *info,uint32_t code) {assert(p&&h.alive&&!level&&!info&&code==4);note_system('p');h.setprinter_calls++;if(h.setprinter_fail) {f.last=5;return 0;}return 1;}
static uint32_t system_setting(void *p,const char *name,uint32_t type,const void *value,uint32_t bytes) {assert(p&&h.alive&&!strcmp(name,"RecentChange")&&type==4&&bytes==4&&*(const uint32_t *)value==0);note_system('r');h.reg_calls++;return h.reg_fail?5:0;}
void *GetModuleHandleA(const char *name) {if(h.active&&(h.symbol_fallback||h.aux_fallback)&&!strcmp(name,"WINSPOOL.DRV"))return handle(5);return old_GetModuleHandleA(name);}
void *GetProcAddress(void *module,const char *name) {
    assert(module==handle(4)||module==handle(5));if(!h.active)return old_GetProcAddress(module,name);
    if((h.symbol_fallback&&module==handle(4))||(h.aux_fallback&&module==handle(5))) {h.primary_misses++;return NULL;}
    if(module==handle(5))h.module_fallbacks++;
    if(module==handle(4)&&h.aux_fallback)h.spoolss_fallbacks++;
    if((h.missing==1&&!strcmp(name,"GetJobW"))||(h.missing==2&&!strcmp(name,"GetPrinterA"))||(h.missing==3&&!strcmp(name,"EnumJobsA"))||(h.missing==4&&!strcmp(name,"OpenPrinterA"))||(h.missing==5&&!strcmp(name,"ClosePrinter"))||(h.missing==6&&!strcmp(name,"SetPrinterDataA"))||(h.missing==7&&!strcmp(name,"SetJobA"))||(h.missing==8&&!strcmp(name,"SetPrinterA")))return NULL;
    if(!strcmp(name,"OpenPrinterA"))return (void *)system_open;
    if(!strcmp(name,"ClosePrinter"))return (void *)system_close;
    if(!strcmp(name,"GetJobW")) {h.job_unicode++;return (void *)get_job;}
    if(!strcmp(name,"GetJobA")) {h.job_ansi++;return (void *)get_job;}
    if(!strcmp(name,"GetPrinterA"))return (void *)get_printer;
    if(!strcmp(name,"EnumJobsA"))return (void *)enum_jobs;
    if(!strcmp(name,"SetJobA")||!strcmp(name,"SetJobW"))return (void *)system_job;
    if(!strcmp(name,"SetPrinterA"))return (void *)system_printer;
    if(!strcmp(name,"SetPrinterDataA"))return (void *)system_setting;
    return old_GetProcAddress(handle(4),name);
}
static int listener_close(void *ctx,void *listener) {assert(ctx==&h&&listener==handle(802));note_system('x');h.listener_calls++;return !h.listener_fail;}
static int broadcast_packet(void *ctx,const uint32_t *words,uint32_t bytes) {assert(ctx==&h&&bytes==20&&words[0]==0x534d4c5a&&!words[1]&&words[3]==0x11361210&&h.broadcasts<4);assert((words[2]==10&&!words[4])||(words[2]==4&&words[4]==4));assert(!memcmp(words,"ZLMS",4)&&!memcmp((const char *)words+12,"\x10\x12\x36\x11",4));note_system('b');memcpy(h.packets[h.broadcasts++],words,20);return h.broker_fail?-1:h.no_delivery?0:1;}
static int job_signal(void *ctx,uint32_t job) {assert(ctx==&h);note_system('s');h.signals++;h.signal_job=job;return h.signal_fail?-1:1;}
static void ui_notify(void *ctx,void *target,uint32_t code) {assert(ctx==&h&&target==handle(803)&&code==3);note_system('u');h.ui_calls++;if(h.reentry) {unsigned count=h.setjobs;assert(!lmn_complete(&h.native,7)&&h.setjobs==count&&f.last==5023);}}
static int worker_query(void *ctx,struct lme_state *e) {assert(ctx==&h&&e==&h.end);return 1;}
static int worker_start(void *ctx,struct lme_state *e) {assert(ctx==&h&&e==&h.end);h.start_calls++;return 1;}
static int worker_stop(void *ctx,struct lme_state *e,int cancel) {assert(ctx==&h&&e==&h.end&&(cancel==0||cancel==1));h.stop_calls++;return 1;}
static int worker_reset(void *ctx,struct lme_state *e) {assert(ctx==&h&&e==&h.end);h.resets++;return 1;}
static uint32_t worker_wait(void *ctx,struct lme_state *e,uint32_t target,uint32_t ms) {assert(ctx==&h&&e==&h.end&&target==LME_THREAD&&ms==UINT32_MAX);h.waits++;return 0;}
static int worker_job(void *ctx,struct lme_state *e,uint32_t job) {assert(ctx==&h&&e==&h.end&&job==123);return 1;}
static uint32_t worker_random(void *ctx,struct lme_state *e) {assert(ctx==&h&&e==&h.end);return 0x1a;}
static int worker_release(void *ctx,struct lme_state *e) {assert(ctx==&h&&e==&h.end&&!f.base.printer_owned);h.release_calls++;return 1;}
static void passed_system(const char *test) {printf("%s language monitor system passed; synthetic Win32 only\n",test);}
static void destroy(void) {
    assert(!h.native.blocked&&!h.heap_alive&&!h.alive&&!h.depth);h.end.finished=1;h.end.reader_present=0;h.end.deferred=0;
    assert(lmn_detach(&h.native)&&!h.port.active);atomic_store(&h.port.outstanding,0);h.port.listener=NULL;assert(lmn_port_close(&h.port)&&h.cs_deletes==1&&h.cs_enters==h.cs_leaves);
    f.no_module=0;f.no_proc=0;if(f.base.printer_owned)assert(lm_end_win32(&f.base));if(h.symbol_fallback)assert(h.primary_misses>=2);h.active=0;assert(lm_close_win32(&f.base));
}
int main(int argc,char **argv) {
    assert(argc==2);const char *test=argv[1];f.tick_step=1;f.values[0]=f.values[1]=60;h.jobs=h.returned=5;
    struct lm_monitor lower={NULL,port_open,NULL,port_start,port_write,port_read,port_end,port_close,NULL,NULL,NULL,NULL,NULL,NULL};struct lm_doc1 doc={printer_name,NULL,NULL};assert(lm_open_win32(&f.base,&lower,port_name,printer_name)&&lm_start_win32(&f.base,printer_name,123,1,&doc));assert(lms_begin_win32(&f.stream,&f.base,1,0,0));f.stream.phase=3;h.active=1;
    struct lmn_config config={.outstanding=1,.os_major=6,.notifications=1,.port_id=0x11361210,.all_done=handle(800),.listener=handle(802),.ui_target=handle(803),.callbacks={&h,listener_close,broadcast_packet,job_signal,ui_notify}};
    struct lme_services delegate={.context=&h,.notify_deleting=worker_job,.readback=worker_query,.wait=worker_wait,.reset=worker_reset,.stop_reader=worker_stop,.start_reader=worker_start,.defer=worker_job,.random=worker_random,.release_buffers=worker_release};
    if(!strcmp(test,"init-invalid")) {assert(!lmn_port_initialize(NULL,"Printer",&config)&&f.last==87);config.callbacks.broadcast=NULL;assert(!lmn_port_initialize(&h.port,"Printer",&config)&&f.last==87);passed_system(test);return 0;}
    if(!strcmp(test,"cs-fail"))h.init_fail=1;
    if(!strcmp(test,"no-notifications"))config.notifications=0;
    if(!strcmp(test,"legacy-complete"))config.os_major=5;
    if(!strcmp(test,"count-two")||!strcmp(test,"count-two-generic"))config.outstanding=2;
    if(!strcmp(test,"underflow"))config.outstanding=0;
    if(!strcmp(test,"no-listener"))config.listener=NULL;
    if(!strcmp(test,"custom-budget"))config.query_budget=1024;
    if(!strncmp(test,"once-",5))config.completion_policy=LMN_COUNT_ONCE;
    if(!strcmp(test,"once-two-bindings"))config.outstanding=2;
    if(!strcmp(test,"once-empty"))config.outstanding=0;
    if(!strcmp(test,"policy-invalid")){config.completion_policy=2;assert(!lmn_port_initialize(&h.port,"Printer",&config)&&f.last==87&&!h.cs_inits);passed_system(test);return 0;}
    if(!lmn_port_initialize(&h.port,"Printer",&config)) {assert(!strcmp(test,"cs-fail")&&h.port.blocked&&!h.port.cs_owned&&!h.cs_deletes);passed_system(test);return 0;}
    if(!strcmp(test,"double-init")) {assert(!lmn_port_initialize(&h.port,"Printer",&config)&&f.last==5023);h.port.listener=NULL;atomic_store(&h.port.outstanding,0);assert(lmn_port_close(&h.port));passed_system(test);return 0;}
    if(!strcmp(test,"bind-invalid")) {delegate.wait=NULL;assert(!lmn_configure(&h.native,&h.end,&f.stream,&h.port,&delegate,NULL)&&f.last==87);passed_system(test);return 0;}
    if(!strcmp(test,"no-optionals"))delegate.readback=NULL;
    assert(lmn_configure(&h.native,&h.end,&f.stream,&h.port,&delegate,NULL));strcpy(h.end.language,"ENGLISH");
    if(!strcmp(test,"symbol-fallback")||!strcmp(test,"job-symbol-fallback"))h.symbol_fallback=1;
    if(!strcmp(test,"aux-symbol-fallback"))h.aux_fallback=1;
    if(!strcmp(test,"no-optionals")) {assert(!h.end.services.readback&&!h.end.services.shared_end&&!h.end.services.end_hook);destroy();passed_system(test);return 0;}
    if(!strcmp(test,"busy-close")) {assert(!lmn_port_close(&h.port)&&f.last==170);assert(!lmn_detach(&h.native)&&f.last==170);destroy();passed_system(test);return 0;}
    if(!strcmp(test,"double-bind")) {assert(!lmn_configure(&h.native,&h.end,&f.stream,&h.port,&delegate,NULL)&&f.last==5023);destroy();passed_system(test);return 0;}
    if(strstr(test,"no-module"))f.no_module=1;
    if(strstr(test,"no-proc"))h.missing=!strncmp(test,"job",3)?1:!strncmp(test,"pending",7)?2:!strncmp(test,"setting",7)?6:7;
    if(strstr(test,"no-enum"))h.missing=3;
    if(strstr(test,"open-fail")||strstr(test,"open-dirty")) {h.open_fail=1;h.open_dirty=strstr(test,"open-dirty")!=NULL;}
    if(strstr(test,"open-null"))h.open_null=1;
    if(strstr(test,"no-open"))h.missing=4;
    if(strstr(test,"no-close"))h.missing=5;
    if(strstr(test,"first-fail"))h.first_fail=1;
    if(strstr(test,"second-fail"))h.second_fail=1;
    if(strstr(test,"enum-first-fail"))h.first_fail=2;
    if(strstr(test,"enum-second-fail"))h.second_fail=2;
    if(strstr(test,"alloc-fail"))h.alloc_fail=1;
    if(strstr(test,"enum-alloc-fail"))h.alloc_fail=2;
    if(strstr(test,"free-fail"))h.free_fail=1;
    if(strstr(test,"enum-free-fail"))h.free_fail=2;
    if(strstr(test,"close-fail"))h.close_fail=1;
    if(strstr(test,"small"))h.small=1;
    if(strstr(test,"oversize"))h.oversize=1;
    if(strstr(test,"overread"))h.overread=1;
    if(strstr(test,"enum-overread"))h.overread=2;
    if(strstr(test,"enum-empty"))h.enum_empty=1;
    if(strstr(test,"enum-count"))h.enum_bad_count=1;
    if(strstr(test,"enum-short"))h.enum_short=1;
    if(!strcmp(test,"pending-zero"))h.jobs=0;
    if(!strncmp(test,"once-",5)) {
        h.port.named_job=1;
        if(!strcmp(test,"once-empty")){
            assert(!lmn_complete(&h.native,7)&&h.native.blocked&&h.native.last_error==5023&&!h.native.counter_consumed&&!atomic_load(&h.port.outstanding)&&!h.opens&&!h.setjobs&&!h.events);
        }else if(!strcmp(test,"once-two-bindings")){
            assert(lmn_complete(&h.native,0)&&lmn_complete(&h.native,0));
            assert(atomic_load(&h.port.outstanding)==1&&!h.events&&!h.listener_calls);
            struct lmn_state second={0};second.magic=LMN_MAGIC;second.port=&h.port;second.job=124;
            assert(lmn_complete(&second,0)&&second.counter_consumed&&h.native.counter_consumed);
            assert(!atomic_load(&h.port.outstanding)&&h.events==1&&h.listener_calls==1&&h.setprinter_calls==3);
        }else{
            assert(lmn_complete(&h.native,7));
            if(!strcmp(test,"once-diagnostic-wrap"))h.native.completion_count=UINT32_MAX;
            assert(lmn_complete(&h.native,0));
            if(!strcmp(test,"once-diagnostic-wrap")){assert(!h.native.completion_count);assert(lmn_complete(&h.native,0));}
            assert(!atomic_load(&h.port.outstanding)&&h.events==1&&h.listener_calls==1&&h.native.counter_consumed);
            assert(h.setjobs==2&&h.commands[0]==7&&h.commands[1]==9);
        }
    } else if(!strncmp(test,"job",3)) {
        if(!strcmp(test,"job-ansi"))f.base.flags&=~LM_UNICODE;
        h.status=!strcmp(test,"job-offline")?32:!strcmp(test,"job-both")?36:!strcmp(test,"job-clear")?2:4;
        int result=!strcmp(test,"job-offline")?h.end.services.offline(&h.native,&h.end):h.end.services.deleting(&h.native,&h.end);
        if(h.native.blocked)assert(result== -1);else if(h.first_fail||h.second_fail||h.alloc_fail||h.missing||f.no_module)assert(result==0);else assert(result==!(!strcmp(test,"job-clear")));
        assert(!h.opens&&!h.closes);if(!h.native.blocked)assert(!h.heap_alive);
        if(!strcmp(test,"job-ansi"))assert(h.job_ansi==1&&!h.job_unicode);
        if(!strcmp(test,"job-symbol-fallback"))assert(h.primary_misses==1&&h.job_unicode==1);
    } else if(!strncmp(test,"pending",7)||!strcmp(test,"custom-budget")) {
        int result=h.end.services.pending(&h.native,&h.end);
        if(h.native.blocked)assert(result== -1);else if(h.first_fail||h.second_fail||h.alloc_fail||h.missing||f.no_module||!h.jobs||h.enum_empty||h.open_fail)assert(result==0);else assert(result==3);
        if(!h.native.blocked)assert(!h.heap_alive&&!h.alive);
        if(!strcmp(test,"pending")||!strcmp(test,"custom-budget"))assert(h.opens==1&&h.closes==1&&h.allocs==2&&h.frees==2&&h.enum_calls==2);
    } else if(!strncmp(test,"setting",7)) {
        if(!strcmp(test,"setting-fail"))h.reg_fail=1;
        int ok=h.end.services.write_setting(&h.native,&h.end,"RecentChange",0);assert(!!ok==!(h.reg_fail||h.missing||h.open_fail||h.native.blocked));if(!h.native.blocked)assert(!h.alive);
    } else if(!strncmp(test,"command",7)) {
        if(!strcmp(test,"command-fail"))h.setjob_fail=6;
        int ok=h.end.services.command(&h.native,&h.end,6);assert(!!ok==!(h.setjob_fail||h.missing||h.open_fail||h.native.blocked));if(!h.native.blocked)assert(!h.alive);
    } else if(!strncmp(test,"finish",6)) {
        if(!strcmp(test,"finish-unknown")) {strcpy(h.end.language,"unknown");f.values[4]=1;}
        if(!strcmp(test,"finish-kind3")) {f.stream.job.kind=3;atomic_store(&h.port.outstanding,2);}
        if(!strcmp(test,"finish-null-hook")) {f.stream.job.kind=3;h.end.use_default=0;}
        assert(lme_finish(&h.end)&&h.end.finished&&!h.end.blocked&&h.release_calls==1&&h.base_sent==1&&h.native.completion_count==(!strcmp(test,"finish-kind3")?2u:1u));
        if(!strcmp(test,"finish-unknown"))assert(h.reg_calls==1&&h.start_calls==1&&h.stop_calls==1&&h.waits==1&&strstr((char *)f.written,"@PJL SET LANG=GERMAN\n"));
    } else {
        h.port.named_job=!strcmp(test,"count-two")?1:!strcmp(test,"named-two")?2:!strcmp(test,"count-two-generic")?0:1;
        if(!strcmp(test,"current-job"))h.port.current_job=999;
        if(!strcmp(test,"release-fallback"))h.setjob_fail=9;
        if(!strcmp(test,"first-command-fail"))h.setjob_fail=7;
        if(!strcmp(test,"setprinter-fail"))h.setprinter_fail=1;
        if(!strcmp(test,"listener-fail"))h.listener_fail=1;
        if(!strcmp(test,"event-fail"))h.event_fail=1;
        if(!strcmp(test,"broker-fail"))h.broker_fail=1;
        if(!strcmp(test,"signal-fail"))h.signal_fail=1;
        if(!strcmp(test,"no-delivery"))h.no_delivery=1;
        if(!strcmp(test,"reentry"))h.reentry=1;
        uint32_t code=!strcmp(test,"complete-zero")?0:7;int ok=lmn_complete(&h.native,code);
        if(h.native.blocked)assert(!ok);else {
            assert(ok&&h.native.completion_count==1&&h.native.completion_step==4&&h.ui_calls==1&&h.setprinter_calls==1&&!h.heap_alive&&!h.alive);
            uint32_t remaining=config.outstanding-1u;assert(atomic_load(&h.port.outstanding)==remaining&&h.events==!remaining);
            if(h.broadcasts)assert(h.packets[0][2]==(!remaining?10u:4u));
            if(h.signals)assert(h.signal_job==(!strcmp(test,"current-job")?999u:123u));
            if(!strcmp(test,"named-two"))assert(h.broadcasts==1&&!h.signals);
            if(!strcmp(test,"count-two"))assert(!h.broadcasts&&!h.signals);
            if(!strcmp(test,"count-two-generic"))assert(h.broadcasts==1&&h.signals==1);
            if(!strcmp(test,"legacy-complete"))assert(h.setjobs==2&&h.commands[0]==7&&h.commands[1]==5);
            if(!strcmp(test,"release-fallback"))assert(h.setjobs==3&&h.commands[0]==7&&h.commands[1]==9&&h.commands[2]==5);
            if(!strcmp(test,"no-notifications"))assert(!h.broadcasts&&!h.signals);
            if(!strcmp(test,"no-delivery"))assert(h.broadcasts==2&&!h.signals);
            if(!strcmp(test,"symbol-fallback"))assert(h.module_fallbacks>=9);
            if(!strcmp(test,"aux-symbol-fallback"))assert(h.primary_misses>=9&&h.spoolss_fallbacks>=9);
        }
    }
    if(h.native.blocked) {unsigned o=h.opens,a=h.allocs,j=h.setjobs,free_count=h.frees,close_count=h.closes;assert(!lmn_complete(&h.native,7)&&h.opens==o&&h.allocs==a&&h.setjobs==j&&h.frees==free_count&&h.closes==close_count);if(h.free_fail)assert(h.native.buffer&&h.heap_alive&&h.frees==h.free_fail);if(h.close_fail||h.missing==5)assert(h.native.aux&&h.native.aux_owned);passed_system(test);return 0;}
    destroy();passed_system(test);return 0;
}
