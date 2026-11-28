/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic APIs; never opens a device. */
#include "language_monitor_stream_win32.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static struct {
    struct lm_state base;struct lms_state stream;
    uint32_t last,ticks,tick_step,values[11],read_code,read_count,io_code;
    unsigned writes,reads,opens,closes,aux_alive,gets,jobs,ends,port_closes,clock_calls;
    unsigned short_bytes,zero_calls,fail_at,over_at,read_fail,reentry;
    unsigned open_fail,open_dirty,open_null,close_fail,get_fail,wrong_type,wrong_size;
    unsigned fallback,no_module,no_proc,custom,shared,startup_calls,startup_result,startup_phase;
    unsigned tick_mode,kind,reader,named,recent,expect_blocked;
    char names[32][32];const unsigned char *ptrs[1024];uint32_t lengths[1024];
    unsigned char written[32768];size_t used;
} f;
static const uint16_t port_name[]={85,83,66,48,48,49,0},printer_name[]={80,114,105,110,116,101,114,0};
static const char *const properties[]={"zlmsReadTimeout","zlmsWriteTimeout","Density","JamRecovery","RecentChange","DuplexImageOffset","QuietMode","AutoOffCheck","AutoOff","Tsunami41","PowerDown"};
static void *handle(uintptr_t n) {
#if UINTPTR_MAX>UINT32_MAX
    n|=UINT64_C(0x123400000000);
#endif
    return (void *)n;
}
void SetLastError(uint32_t n) {f.last=n;}
uint32_t GetLastError(void) {return f.last;}
uint32_t GetCurrentThreadId(void) {return 99;}
uint32_t GetTickCount(void) {
    unsigned at=f.clock_calls++;
    if(f.tick_mode==1)return at<2?10:11;
    if(f.tick_mode==2)return at?at-1:UINT32_MAX;
    uint32_t n=f.ticks;f.ticks+=f.tick_step;return n;
}
void GetLocalTime(struct lms_time *out) {*out=(struct lms_time){2026,11,4,26,13,45,9,321};}
int WideCharToMultiByte(uint32_t cp,uint32_t flags,const uint16_t *in,int chars,char *out,int n,const char *replacement,int *used) {
    assert(!cp&&!flags&&chars== -1&&!replacement&&!used);unsigned i=0;while(in[i] && i+1<(unsigned)n) {out[i]=(char)in[i];i++;}out[i]=0;return (int)i+1;
}
static int open_w(const void *name,void **out,void *defaults) {assert(name==printer_name&&!defaults&&!*out);*out=handle(20);return 1;}
static int open_a(const char *name,void **out,const struct lms_printer_defaults *defaults) {
    assert(!strcmp(name,"Printer")&&!*out&&defaults&&!defaults->datatype&&!defaults->devmode);
    assert(defaults->access==8||defaults->access==0xf000c);f.opens++;
    if(f.open_fail==f.opens) {if(f.open_dirty) {*out=handle(100+f.opens);f.aux_alive++;}f.last=5;return 0;}
    if(!f.open_null) {*out=handle(100+f.opens);f.aux_alive++;}return 1;
}
static int close_printer(void *h) {
    if(h==handle(20))return 1;
    assert(h&&f.aux_alive);f.closes++;
    if(f.closes==f.close_fail) {f.last=6;return 0;}f.aux_alive--;return 1;
}
static uint32_t get_data(void *h,const char *name,uint32_t *type,void *out,uint32_t capacity,uint32_t *needed) {
    assert(h&&h!=handle(20)&&f.aux_alive&&capacity==4&&f.gets<32);strcpy(f.names[f.gets++],name);
    *type=f.wrong_type?1:4;*needed=f.wrong_size?3:4;
    for(unsigned i=0;i<11;i++)if(!strcmp(name,properties[i])) {*(uint32_t *)out=f.values[i];return f.get_fail?2:0;}
    assert(0);return 2;
}
static int set_job_a(void *h,uint32_t job,uint32_t level,const void *info,uint32_t command) {
    assert(h&&h!=handle(20)&&f.aux_alive&&job==123&&!level&&!info&&command==3);f.jobs++;return 1;
}
static int set_job_w(void *h,uint32_t job,uint32_t level,const void *info,uint32_t command) {assert(h==handle(20)&&job==123&&!level&&!info&&command==7);return 1;}
void *GetModuleHandleA(const char *name) {assert(!strcmp(name,"SPOOLSS")||!strcmp(name,"WINSPOOL.DRV"));return f.no_module||(!strcmp(name,"SPOOLSS")&&f.fallback)?NULL:handle(4);}
void *GetProcAddress(void *module,const char *name) {
    assert(module==handle(4));
    if(!strcmp(name,"OpenPrinterW"))return (void *)open_w;
    if(!strcmp(name,"SetJobW"))return (void *)set_job_w;
    if(!strcmp(name,"OpenPrinterA"))return f.no_proc==1?NULL:(void *)open_a;
    if(!strcmp(name,"GetPrinterDataA"))return f.no_proc==2?NULL:(void *)get_data;
    if(!strcmp(name,"SetJobA"))return f.no_proc==4?NULL:(void *)set_job_a;
    assert(!strcmp(name,"ClosePrinter"));return f.no_proc==3?NULL:(void *)close_printer;
}
static int port_open(const uint16_t *name,void **out) {assert(name==port_name&&!*out);*out=handle(11);return 1;}
static int port_start(void *p,const uint16_t *name,uint32_t job,uint32_t level,const void *info) {assert(p==handle(11)&&name==printer_name&&job==123&&level==1&&info);return 1;}
static int port_write(void *p,const void *data,uint32_t n,uint32_t *done) {
    assert(p==handle(11)&&n&&n<=4096u-((uintptr_t)data&4095u)&&f.writes<1024);unsigned at=f.writes++;f.ptrs[at]=data;f.lengths[at]=n;
    if(f.reentry) {uint32_t count=99;assert(!lms_write_win32(&f.stream,"r",1,&count)&&!count&&f.last==5023);}
    if(f.fail_at==f.writes) {*done=123456;f.last=f.io_code;return 0;}
    if(f.over_at==f.writes) {*done=n+1;return 1;}
    if(f.zero_calls) {f.zero_calls--;*done=0;f.last=f.io_code;return 1;}
    *done=f.short_bytes&&n>f.short_bytes?f.short_bytes:n;assert(f.used+*done<=sizeof(f.written));memcpy(f.written+f.used,data,*done);f.used+=*done;return 7;
}
static int port_read(void *p,void *data,uint32_t n,uint32_t *done) {
    assert(p==handle(11));f.reads++;*done=f.read_count;
    if(f.read_fail) {f.last=f.read_code;return 0;}
    if(n>=4)memcpy(data,"read",4);
    return 3;
}
static int port_end(void *p) {assert(p==handle(11));f.ends++;return 1;}
static int port_close(void *p) {assert(p==handle(11));f.port_closes++;return 1;}
static int startup(void *ctx,struct lms_state *s) {assert(ctx==&f&&s==&f.stream);f.startup_calls++;if(f.startup_phase)s->phase=f.startup_phase;return (int)f.startup_result;}
static int pump(void *ctx,struct lms_state *s) {assert(ctx==&f&&s==&f.stream);f.shared++;return -7;}
static uint32_t err(void *ctx) {assert(ctx==&f);return f.last;}
static void seterr(void *ctx,uint32_t code) {assert(ctx==&f);f.last=code;}
static uint32_t tick(void *ctx) {assert(ctx==&f);return GetTickCount();}
static int setting(void *ctx,struct lms_state *s,const char *name,uint32_t *out) {(void)ctx;(void)s;(void)name;*out=60;return 1;}
static void time_cb(void *ctx,struct lms_time *out) {assert(ctx==&f);GetLocalTime(out);}
static void finish(void) {
    assert(!f.stream.blocked&&!f.base.blocked&&!f.aux_alive);
    /* Restore fake module availability for the separate base cleanup path. */
    f.no_module=0;f.no_proc=0;assert(lm_end_win32(&f.base));assert(lm_close_win32(&f.base));assert(f.ends==1&&f.port_closes==1);
}
static void passed(const char *test) {printf("%s language monitor stream passed; synthetic APIs only\n",test);}
static int vectors(const char *path) {
    FILE *in=fopen(path,"rb");assert(in);uint32_t count=0;
    for(;;) {
        struct lms_job job;struct lms_settings settings;struct lms_time time;struct lms_plan expected,actual;
        size_t n=fread(&job,1,sizeof(job),in);if(!n)break;assert(n==sizeof(job));
        assert(fread(&settings,1,sizeof(settings),in)==sizeof(settings)&&fread(&time,1,sizeof(time),in)==sizeof(time)&&fread(&expected,1,sizeof(expected),in)==sizeof(expected));
        assert(expected.bytes>0&&expected.bytes<2048);char data[2048],out[2048];assert(fread(data,1,expected.bytes,in)==expected.bytes);memset(out,'~',sizeof(out));
        assert(!lms_prefix(&job,&settings,&time,out,expected.bytes-1,&actual)&&!memcmp(&actual,&expected,sizeof(actual)));
        for(unsigned i=0;i<sizeof(out);i++)assert(out[i]=='~');
        assert(lms_prefix(&job,&settings,&time,out,expected.bytes,&actual)&&!memcmp(&actual,&expected,sizeof(actual))&&!memcmp(out,data,expected.bytes));
        for(unsigned i=expected.bytes;i<sizeof(out);i++)assert(out[i]=='~');
        count++;
    }
    assert(!ferror(in)&&fclose(in)==0&&count==1600);printf("%u independent PJL vectors passed\n",count);return 0;
}
int main(int argc,char **argv) {
    if(argc==3&&!strcmp(argv[1],"vectors"))return vectors(argv[2]);
    assert(argc==2);const char *test=argv[1];f.tick_step=1;f.values[0]=60;f.values[1]=60;f.kind=1;f.reader=1;f.named=1;f.io_code=5;f.read_count=4;
    struct lm_monitor lower={NULL,port_open,NULL,port_start,port_write,port_read,port_end,port_close,NULL,NULL,NULL,NULL,NULL,NULL};
    struct lm_doc1 doc={printer_name,NULL,NULL};assert(lm_open_win32(&f.base,&lower,port_name,printer_name));assert(lm_start_win32(&f.base,printer_name,123,1,&doc));
    if(!strcmp(test,"invalid")) {
        uint32_t done=1;assert(!lms_begin_win32(NULL,&f.base,1,1,1)&&f.last==87);assert(!lms_write_win32(NULL,"x",1,&done)&&f.last==87);assert(!lms_read_win32(NULL,NULL,0,&done)&&f.last==87);finish();passed(test);return 0;
    }
    if(!strcmp(test,"settings")||!strcmp(test,"settings-skip")) {f.values[4]=1;f.values[5]=3;f.values[6]=1;f.values[7]=!strcmp(test,"settings");f.values[8]=15;f.values[9]=!strcmp(test,"settings-skip");f.values[10]=30;}
    if(!strcmp(test,"recent-other"))f.values[4]=2;
    if(!strcmp(test,"kind3"))f.kind=3;
    if(!strcmp(test,"no-reader"))f.reader=0;
    if(!strcmp(test,"no-named"))f.named=0;
    if(!strcmp(test,"fallback"))f.fallback=1;
    if(!strcmp(test,"no-module"))f.no_module=1;
    if(!strcmp(test,"no-open"))f.no_proc=1;
    if(!strcmp(test,"no-get"))f.no_proc=2;
    if(!strcmp(test,"no-close"))f.no_proc=3;
    if(!strcmp(test,"open-fail")||!strcmp(test,"open-dirty")) {f.open_fail=1;f.open_dirty=!strcmp(test,"open-dirty");}
    if(!strcmp(test,"open-null"))f.open_null=1;
    if(!strcmp(test,"close-fail"))f.close_fail=1;
    if(!strcmp(test,"get-fail"))f.get_fail=1;
    if(!strcmp(test,"wrong-type"))f.wrong_type=1;
    if(!strcmp(test,"wrong-size"))f.wrong_size=1;
    if(!strcmp(test,"timeouts")) {f.values[0]=17;f.values[1]=9;}
    if(!strcmp(test,"custom-init")) {
        struct lms_backend backend={&f,err,seterr,tick,setting,time_cb,NULL,NULL,NULL};assert(lms_initialize(&f.stream,&f.base,&backend,2,0,0));
    } else if(!lms_begin_win32(&f.stream,&f.base,f.kind,f.reader,f.named)) {
        assert(!strcmp(test,"open-dirty")||!strcmp(test,"open-null")||!strcmp(test,"close-fail")||!strcmp(test,"no-close"));assert(f.stream.blocked&&!f.writes&&f.stream.segment==0);unsigned opens=f.opens;uint32_t count=9;assert(!lms_write_win32(&f.stream,"x",1,&count)&&!count&&f.opens==opens);passed(test);return 0;
    }
    assert(f.stream.job.read_seconds==(!strcmp(test,"timeouts")?17u:60u));assert(f.stream.job.write_seconds==(!strcmp(test,"timeouts")?9u:60u));
    if(!strcmp(test,"reinitialize")) {assert(!lms_begin_win32(&f.stream,&f.base,1,1,1)&&f.last==5023);finish();passed(test);return 0;}
    if(!strcmp(test,"read-abort")||!strcmp(test,"read-fail")||!strcmp(test,"read-over")||!strcmp(test,"read")) {
        f.read_fail=!strcmp(test,"read-abort")||!strcmp(test,"read-fail");f.read_code=!strcmp(test,"read-abort")?995:5;f.read_count=!strcmp(test,"read-over")?9:4;
        char data[4]={0};uint32_t done=99;int ok=lms_read_win32(&f.stream,data,4,&done);
        if(!strcmp(test,"read-abort"))assert(ok&&done==0&&f.last==995);
        else if(!strcmp(test,"read-fail"))assert(!ok&&done==4&&f.last==5&&!f.stream.blocked);
        else if(!strcmp(test,"read-over"))assert(!ok&&f.stream.blocked&&f.base.blocked&&f.last==1117);
        else assert(ok&&done==4&&!memcmp(data,"read",4));
        assert(f.reads==1&&!f.writes);if(!f.stream.blocked)finish();passed(test);return 0;
    }
    if(!strcmp(test,"stale-job")) {assert(lm_end_win32(&f.base));uint32_t done=9;assert(!lms_write_win32(&f.stream,"x",1,&done)&&!done&&f.last==5023&&!f.writes);assert(lm_close_win32(&f.base));passed(test);return 0;}
    if(!strncmp(test,"phase",5))f.stream.phase=(uint32_t)(test[5]-'0');
    if(!strncmp(test,"hook",4)) {f.stream.backend.context=&f;f.stream.backend.startup=startup;f.startup_result=(unsigned)(test[4]-'0');if(!strcmp(test,"hook1-discard"))f.startup_phase=4;}
    if(!strcmp(test,"shared")||!strcmp(test,"shared-missing")) {f.stream.shared_active=1;if(!strcmp(test,"shared")) {f.stream.backend.context=&f;f.stream.backend.pump_shared=pump;}}
    if(!strcmp(test,"reentry"))f.reentry=1;
    if(!strcmp(test,"short"))f.short_bytes=17;
    if(!strcmp(test,"zero-retry"))f.zero_calls=1;
    if(!strcmp(test,"timeout-strict")||!strcmp(test,"timeout-wrap")) {f.stream.job.write_seconds=0;f.zero_calls=50;f.tick_mode=!strcmp(test,"timeout-strict")?1:2;}
    if(!strcmp(test,"prefix-fail"))f.fail_at=(4096u-((uintptr_t)f.stream.prefix&4095u)<10)?3:2;
    if(!strcmp(test,"payload-fail")||!strcmp(test,"overcount")||!strncmp(test,"cancel",6)) {
        f.stream.phase=3;if(!strcmp(test,"overcount"))f.over_at=1;else if(!strncmp(test,"cancel",6)) {f.zero_calls=1;f.io_code=1223;f.stream.cancel_requested=!strcmp(test,"cancel-both");if(!strcmp(test,"cancel-close-fail"))f.close_fail=f.closes+1;if(!strcmp(test,"cancel-no-setjob"))f.no_proc=4;}else f.fail_at=2;
    }
    _Alignas(4096) unsigned char payload[12288];for(size_t i=0;i<sizeof(payload);i++)payload[i]=(unsigned char)(i*37);
    const unsigned char *data=payload+4093;uint32_t n=5000,done=99;
    if(!strcmp(test,"empty"))n=0;
    if(!strcmp(test,"bad-args")) {assert(!lms_write_win32(&f.stream,NULL,1,&done)&&f.last==87);assert(!lms_write_win32(&f.stream,data,n,NULL)&&f.last==87);assert(!lms_read_win32(&f.stream,NULL,1,&done)&&f.last==87);assert(!f.writes&&!f.reads);finish();passed(test);return 0;}
    if(!strcmp(test,"overflow")) {assert(!lms_write_win32(&f.stream,(const void *)(UINTPTR_MAX-1),4,&done)&&f.last==87&&!done&&!f.writes);assert(!lms_read_win32(&f.stream,(void *)(UINTPTR_MAX-1),4,&done)&&f.last==87&&!f.reads);finish();passed(test);return 0;}
    int ok=lms_write_win32(&f.stream,data,n,&done);
    if(!strcmp(test,"prefix-fail")||!strcmp(test,"payload-fail")||!strcmp(test,"overcount")||!strncmp(test,"timeout-",8)||!strcmp(test,"cancel-close-fail")) {
        assert(!ok&&f.stream.blocked);unsigned writes=f.writes,opens=f.opens;uint32_t retry=99;assert(!lms_write_win32(&f.stream,data,n,&retry)&&!retry&&f.writes==writes&&f.opens==opens);
        if(!strncmp(test,"timeout-",8))assert(!done&&!f.stream.output_uncertain&&f.stream.confirmed_control==0&&f.writes==(!strcmp(test,"timeout-strict")?2u:1u));
        if(!strcmp(test,"payload-fail"))assert(done==3&&f.stream.confirmed_user==3&&f.stream.output_uncertain);
        if(!strcmp(test,"prefix-fail"))assert(done==0&&f.stream.confirmed_control==10&&f.stream.output_uncertain);
        if(!strcmp(test,"overcount"))assert(done==0&&f.stream.confirmed_user==0&&f.stream.output_uncertain);
        if(!strcmp(test,"cancel-close-fail"))assert(f.stream.aux_owned&&f.aux_alive==1&&f.stream.cancel_calls==1);
        passed(test);return 0;
    }
    if(!strcmp(test,"shared-missing"))assert(!ok&&!done&&!f.writes&&f.last==50);
    else if(!strcmp(test,"shared"))assert(ok&&done==n&&!f.writes&&f.shared==1&&f.stream.shared_user==n&&f.stream.last_shared_result== -7&&!f.stream.confirmed_user);
    else if(!strcmp(test,"hook1")||!strcmp(test,"hook2")||!strcmp(test,"hook1-discard")) {
        assert(!!ok==!!strcmp(test,"hook2"));assert(!done&&!f.writes&&f.startup_calls==1);
        if(!strcmp(test,"hook1-discard")) {assert(lms_write_win32(&f.stream,data,n,&done)&&done==n&&!f.writes&&f.startup_calls==1&&f.stream.discarded_user==n);}
    }
    else if(!strcmp(test,"phase4"))assert(ok&&done==n&&!f.writes&&f.stream.discarded_user==n&&!f.stream.confirmed_user);
    else if(!strcmp(test,"phase5"))assert(ok&&!done&&!f.writes&&f.stream.phase==5);
    else if(!strncmp(test,"cancel",6))assert(ok&&!done&&f.stream.cancel_calls==(!strcmp(test,"cancel-both")?2u:1u)&&f.jobs==(!strcmp(test,"cancel-no-setjob")?0u:f.stream.cancel_calls)&&!f.stream.confirmed_user);
    else {
        assert(ok&&done==n&&f.stream.confirmed_user==n&&f.stream.phase==3);
        size_t control=f.stream.confirmed_control;assert(f.used==control+n&&!memcmp(f.written+control,data,n));
        if(control) {
            assert(f.stream.prefix_ready&&f.stream.segment==4&&f.stream.plan.length[3]==0&&control==f.stream.plan.bytes&&!memcmp(f.written,f.stream.prefix,control));
            if(!strcmp(test,"zero-retry"))assert(f.ptrs[0]==f.ptrs[1]);
            if(!strcmp(test,"settings")) {assert(f.gets==11&&strstr(f.stream.prefix,"DUPLEXIMAGEADJUST=-0.5\n")&&strstr(f.stream.prefix,"POWERSAVETIME=15\n")&&strstr(f.stream.prefix,"INACTIVEOFFTIME=30\n"));}
            if(!strcmp(test,"settings-skip"))assert(f.gets==9&&!strstr(f.stream.prefix,"INACTIVEOFFTIME=30\n"));
            if(!strcmp(test,"recent-other"))assert(!strstr(f.stream.prefix,"DUPLEXIMAGEADJUST"));
            if(!strcmp(test,"kind3"))assert(!strstr(f.stream.prefix,"DENSITY")&&f.stream.job.named_job==1);
            if(!strcmp(test,"no-reader"))assert(!strstr(f.stream.prefix,"USTATUS")&&f.stream.job.named_job==0);
            if(!strcmp(test,"no-named"))assert(!strstr(f.stream.prefix,"JOB NAME"));
        }
        uint32_t previous=f.writes;assert(lms_write_win32(&f.stream,data,3,&done)&&done==3&&f.stream.confirmed_control==control&&f.writes==previous+1);
    }
    assert(f.stream.reported_user==f.stream.confirmed_user+f.stream.discarded_user+f.stream.shared_user);finish();passed(test);return 0;
}
