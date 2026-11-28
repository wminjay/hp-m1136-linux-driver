/* SPDX-License-Identifier: GPL-2.0-or-later. ABI probe; synthetic handles only. */
#include "language_monitor_stream_win32.h"
#include "language_monitor_system.h"
#include "language_monitor_reply.h"
#include "language_monitor_workers.h"
#include "language_monitor_cache.h"
LM_IMPORT void *LM_CALL LoadLibraryW(const uint16_t *);
LM_IMPORT int LM_CALL FreeLibrary(void *);
LM_IMPORT void LM_CALL ExitProcess(uint32_t);
LM_IMPORT void *LM_CALL GetStdHandle(uint32_t);
LM_IMPORT int LM_CALL WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
typedef int (LM_CALL *prefix_entry)(const struct lms_job *,const struct lms_settings *,const struct lms_time *,char *,uint32_t,struct lms_plan *);
typedef int (LM_CALL *begin_entry)(struct lms_state *,struct lm_state *,uint32_t,uint32_t,uint32_t);
typedef int (LM_CALL *write_entry)(struct lms_state *,const void *,uint32_t,uint32_t *);
typedef int (LM_CALL *read_entry)(struct lms_state *,void *,uint32_t,uint32_t *);
static int LM_CALL port_write(void *p,const void *data,uint32_t n,uint32_t *done) {if(p!=(void *)(uintptr_t)0x1136||!data||!done||n>4096u-((uintptr_t)data&4095u))return 0;*done=n;return 1;}
static int LM_CALL port_read(void *p,void *data,uint32_t n,uint32_t *done) {if(p!=(void *)(uintptr_t)0x1136||n!=4||!data||!done)return 0;unsigned char *b=data;for(uint32_t i=0;i<4;i++)b[i]=(unsigned char)i;*done=4;return 1;}
static int equal(const char *a,const char *b,uint32_t n) {for(uint32_t i=0;i<n;i++)if(a[i]!=b[i])return 0;return 1;}
typedef int (LM_CALL *end_init_entry)(struct lme_state *,struct lms_state *,const struct lme_services *,const char *);
typedef int (LM_CALL *finish_entry)(struct lme_state *);
typedef int (LM_CALL *eoj_entry)(const struct lms_job *,char *,uint32_t,struct lme_frame *);
static int query(void *ctx,struct lme_state *e) {(void)ctx;(void)e;return 1;}
static int command(void *ctx,struct lme_state *e,uint32_t code) {(void)ctx;(void)e;(void)code;return 1;}
static uint32_t wait_for(void *ctx,struct lme_state *e,uint32_t target,uint32_t ms) {(void)ctx;(void)e;(void)target;(void)ms;return 0;}
static int stop(void *ctx,struct lme_state *e,int cancel) {(void)ctx;(void)e;(void)cancel;return 1;}
static int setting(void *ctx,struct lme_state *e,const char *name,uint32_t value) {(void)ctx;(void)e;(void)name;(void)value;return 1;}
static uint16_t language(void *ctx,struct lme_state *e) {(void)ctx;(void)e;return 0x409;}
static uint32_t random_value(void *ctx,struct lme_state *e) {(void)ctx;(void)e;return 0;}
static uint32_t thread(void *ctx) {(void)ctx;return 1;}
static int close_printer(void *ctx,void *p) {(void)ctx;return p==(void *)(uintptr_t)0x9ad;}
static int LM_CALL port_end(void *p) {return p==(void *)(uintptr_t)0x1136;}
static struct lme_state ending;
typedef int (LM_CALL *port_init_entry)(struct lmn_port *,const char *,const struct lmn_config *);
typedef int (LM_CALL *port_close_entry)(struct lmn_port *);
typedef int (LM_CALL *system_configure_entry)(struct lmn_state *,struct lme_state *,struct lms_state *,struct lmn_port *,const struct lme_services *,const char *);
typedef int (LM_CALL *detach_entry)(struct lmn_state *);
typedef int (LM_CALL *system_complete_entry)(struct lmn_state *,uint32_t);
static struct lmn_port system_port;
typedef int (LM_CALL *reply_init_entry)(struct lmp_state *,const struct lmp_effects *,const struct lmp_map *,uint32_t);
typedef int (LM_CALL *reply_frame_entry)(struct lmp_state *,const void *,uint32_t);
typedef int (LM_CALL *status_entry)(uint32_t,const struct lmp_map *,uint32_t,struct lmp_status *);
typedef uint32_t (LM_CALL *duplex_entry)(const char *);
typedef int (LM_CALL *worker_init_entry)(struct lmw_state *,struct lm_state *,struct lmn_port *,const struct lmw_config *);
typedef int (LM_CALL *worker_close_entry)(struct lmw_state *);
static struct lmw_state worker;
static int worker_read_setting(void *c,const char *n,uint32_t *v) {(void)c;(void)n;*v=0;return 0;}
static int worker_write_setting(void *c,const char *n,uint32_t v) {(void)c;(void)n;(void)v;return 0;}
static int worker_notify(void *c,uint32_t cat,uint32_t event,const void *p,uint32_t n) {(void)c;(void)cat;(void)event;(void)p;(void)n;return 0;}
static int worker_online(void *c,int value) {(void)c;(void)value;return 0;}
static int worker_delete(void *c) {(void)c;return 0;}
static int worker_status(void *c,uint32_t severity,uint32_t mask) {(void)c;(void)severity;(void)mask;return 0;}
static int worker_store(void *c,const char *section,const void *p,uint32_t n) {(void)c;(void)section;(void)p;(void)n;return 0;}
typedef uint32_t (LM_CALL *cache_mode_entry)(uint32_t,int,uint32_t);
typedef int (LM_CALL *cache_key_entry)(struct lmc_codec *,const void *,uint32_t);
typedef int (LM_CALL *cache_block_entry)(const struct lmc_codec *,void *,int);
typedef int (LM_CALL *cache_init_entry)(struct lmc_state *,const char *,const uint16_t *,const struct lmc_config *);
static struct lmc_codec cache_codec;
void lm_probe_main(void) {
    void *module=LoadLibraryW(L"m1136_language_monitor_cache_partial.dll");if(!module) {ExitProcess(2);return;}
    prefix_entry prefix=(prefix_entry)GetProcAddress(module,"M1136LMPrefix");begin_entry begin=(begin_entry)GetProcAddress(module,"M1136LMStreamBegin");
    write_entry write=(write_entry)GetProcAddress(module,"M1136LMStreamWrite");read_entry read=(read_entry)GetProcAddress(module,"M1136LMStreamRead");
    end_init_entry configure=(end_init_entry)GetProcAddress(module,"M1136LMEndConfigure");finish_entry finish=(finish_entry)GetProcAddress(module,"M1136LMFinish");eoj_entry eoj=(eoj_entry)GetProcAddress(module,"M1136LMEOJ");
    port_init_entry port_init=(port_init_entry)GetProcAddress(module,"M1136LMSystemPortInit");port_close_entry port_close=(port_close_entry)GetProcAddress(module,"M1136LMSystemPortClose");
    system_configure_entry system_configure=(system_configure_entry)GetProcAddress(module,"M1136LMSystemConfigure");detach_entry detach=(detach_entry)GetProcAddress(module,"M1136LMSystemDetach");system_complete_entry complete=(system_complete_entry)GetProcAddress(module,"M1136LMSystemComplete");
    reply_init_entry reply_init=(reply_init_entry)GetProcAddress(module,"M1136LMReplyInit");reply_frame_entry reply_frame=(reply_frame_entry)GetProcAddress(module,"M1136LMReplyFrame");status_entry map_status=(status_entry)GetProcAddress(module,"M1136LMReplyStatus");duplex_entry duplex=(duplex_entry)GetProcAddress(module,"M1136LMReplyDuplex");
    int pass=reply_init&&reply_frame&&map_status&&duplex&&prefix&&begin&&write&&read&&configure&&finish&&eoj&&port_init&&port_close&&system_configure&&detach&&complete;uint32_t done=99;
    struct lms_job job={3,0,1,0x80000000,60,60};struct lms_settings settings={0};struct lms_time time={2026,11,4,26,13,45,9,0};struct lms_plan plan={0};char output[32];
    struct lm_state base;unsigned char *b=(void *)&base;for(size_t i=0;i<sizeof(base);i++)b[i]=0;
    struct lms_state state;b=(void *)&state;for(size_t i=0;i<sizeof(state);i++)b[i]=0;
    if(pass) {
        pass=!begin(NULL,NULL,0,0,0)&&GetLastError()==87&&!write(NULL,NULL,0,&done)&&GetLastError()==87&&!read(NULL,NULL,0,&done)&&GetLastError()==87;
        const char expected[]="\x1b%-12345X\n@PJL JOB\n";
        pass=pass&&prefix(&job,&settings,&time,output,sizeof(output),&plan)&&plan.bytes==sizeof(expected)-1&&plan.named_job==1&&equal(output,expected,plan.bytes);
        base.magic=LM_MAGIC;base.port_owned=1;base.printer_owned=1;base.port=(void *)(uintptr_t)0x1136;base.job=123;base.lower.write=port_write;base.lower.read=port_read;
        state.magic=LMS_MAGIC;state.phase=3;state.base=&base;state.job.job_id=123;
        pass=pass&&write(&state,"test",4,&done)&&done==4&&state.confirmed_user==4&&state.reported_user==4;
        pass=pass&&read(&state,output,4,&done)&&done==4&&output[0]==0&&output[3]==3;
    }
    if(pass) {
        static const struct lme_services services={NULL,query,query,query,command,query,wait_for,query,stop,query,command,setting,language,random_value,command,command,query,query,query};
        pass=!configure(NULL,NULL,NULL,NULL)&&!finish(NULL);
        job.kind=1;job.named_job=1;job.job_id=0x80000000;struct lme_frame frame;
        char wire[64];const char expected[]="\x1b%-12345X\n@PJL EOJ NAME = \"-2147483648\"\n\x1b%-12345X";
        pass=pass&&eoj(&job,wire,sizeof(wire),&frame)&&frame.bytes==sizeof(expected)-1&&equal(wire,expected,frame.bytes);
        base.printer=(void *)(uintptr_t)0x9ad;base.backend.thread=thread;base.backend.close_printer=close_printer;base.lower.end=port_end;state.job.named_job=1;
        pass=pass&&configure(&ending,&state,&services,NULL);ending.use_default=0;
        pass=pass&&!finish(&ending)&&ending.finished&&!ending.blocked&&base.suppress_sent&&!base.printer_owned&&!base.job;
    }
    if(pass) {
        struct lmn_config config={0};config.os_major=6;config.all_done=(void *)(uintptr_t)0x1136;
        pass=!port_init(NULL,NULL,NULL)&&GetLastError()==87&&!port_close(NULL)&&GetLastError()==87&&!system_configure(NULL,NULL,NULL,NULL,NULL,NULL)&&GetLastError()==87&&!detach(NULL)&&GetLastError()==87&&!complete(NULL,0)&&GetLastError()==87;
        pass=pass&&port_init(&system_port,"synthetic-printer",&config)&&system_port.cs_owned&&system_port.query_budget==LMN_QUERY_LIMIT;
        if(system_port.magic==LMN_PORT_MAGIC)pass=port_close(&system_port)&&!system_port.cs_owned&&pass;
    }
    if(pass) {
        struct lmp_status status;pass=!reply_init(NULL,NULL,NULL,0)&&!reply_frame(NULL,NULL,0)&&map_status(30016,NULL,0,&status)&&status.code==30016&&status.severity==2&&status.mask==2097152&&duplex("-0.5")==3;
    }
    if(pass) {
        worker_init_entry worker_init=(worker_init_entry)GetProcAddress(module,"M1136LMWorkerInit");worker_close_entry worker_close=(worker_close_entry)GetProcAddress(module,"M1136LMWorkerClose");
        pass=worker_init&&worker_close&&!worker_init(NULL,NULL,NULL,NULL)&&!worker_close(NULL);
        static struct lmn_config pc;pc.os_major=6;pc.all_done=(void *)(uintptr_t)0x1136;
        static struct lmw_config wc;wc.effects.read_setting=worker_read_setting;wc.effects.write_setting=worker_write_setting;wc.effects.notify=worker_notify;wc.effects.online=worker_online;wc.effects.deleting=worker_delete;wc.effects.status=worker_status;wc.effects.store_report=worker_store;wc.upper.notify_deleting=command;wc.upper.release_buffers=query;wc.read_seconds=1;
        pass=pass&&port_init(&system_port,"synthetic-printer",&pc)&&worker_init(&worker,&base,&system_port,&wc);
        if(worker.magic==LMW_MAGIC)pass=worker_close(&worker)&&pass;
        if(system_port.magic==LMN_PORT_MAGIC)pass=port_close(&system_port)&&pass;
    }
    if(pass) {
        cache_mode_entry mode=(cache_mode_entry)GetProcAddress(module,"M1136LMCacheMode");cache_key_entry key=(cache_key_entry)GetProcAddress(module,"M1136LMCacheKey");cache_block_entry block=(cache_block_entry)GetProcAddress(module,"M1136LMCacheBlock");cache_init_entry init=(cache_init_entry)GetProcAddress(module,"M1136LMCacheInit");
        unsigned char zero[8]={0};unsigned char cipher[8]={0};const char expected[]={0x45,(char)0x97,(char)0xF9,0x4E,0x78,(char)0xDD,(char)0x98,0x61};
        pass=mode&&key&&block&&init&&!init(NULL,NULL,NULL,NULL)&&mode(1,1,0)==3&&mode(4,0,0)==0&&key(&cache_codec,zero,8)&&block(&cache_codec,cipher,0)&&equal((const char *)cipher,expected,8)&&block(&cache_codec,cipher,1)&&equal((const char *)cipher,(const char *)zero,8);
    }
    if(!FreeLibrary(module)) {ExitProcess(3);return;}if(!pass) {ExitProcess(1);return;}
    const char text[]="{\"result\":\"passed\",\"profile\":\"partial-language-monitor-cache-ABI\"}\r\n";
    if(!WriteFile(GetStdHandle((uint32_t)-11),text,sizeof(text)-1,&done,NULL)||done!=sizeof(text)-1) {ExitProcess(4);return;}ExitProcess(0);
}
