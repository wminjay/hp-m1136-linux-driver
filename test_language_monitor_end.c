/* SPDX-License-Identifier: GPL-2.0-or-later. Entirely synthetic APIs. */
#include "language_monitor_end.h"
#define main old_stream_fixture_main
#include "test_language_monitor_stream.c"
#undef main
static struct {
    struct lme_state end;
    int offline,deleting,pending,hook;unsigned event_timeouts,event_waits,thread_waits,wait_fail,thread_timeout;
    unsigned resets,stops,stop_cancel,starts,defers,notices,readbacks,commands,completes,releases,shared;
    unsigned stop_fail,start_fail,start_dirty,defer_fail,reset_fail,notify_fail,read_fail,command_fail,complete_fail,release_fail,setting_fail,reentry;
    uint32_t complete_codes[4],command_codes[4],random;uint16_t language_id;
    unsigned settings,lang_calls;char calls[256];unsigned used;
} g;
static void record(struct lme_state *e,void *ctx,char c) {assert(e==&g.end&&ctx==&g&&g.used+1<sizeof(g.calls));g.calls[g.used++]=c;g.calls[g.used]=0;}
static int offline(void *ctx,struct lme_state *e) {record(e,ctx,'P');return g.offline;}
static int deleting(void *ctx,struct lme_state *e) {record(e,ctx,'D');return g.deleting;}
static int pending(void *ctx,struct lme_state *e) {record(e,ctx,'N');return g.pending==2?0:g.pending;}
static int notice(void *ctx,struct lme_state *e,uint32_t job) {record(e,ctx,'O');assert(job==123);g.notices++;return !g.notify_fail;}
static int readback(void *ctx,struct lme_state *e) {record(e,ctx,'B');g.readbacks++;return !g.read_fail;}
static uint32_t wait_for(void *ctx,struct lme_state *e,uint32_t target,uint32_t milliseconds) {
    record(e,ctx,target==LME_EVENT?'W':'T');assert(e->reader_present);
    if(target==LME_EVENT) {
        assert(milliseconds==(f.stream.job.named_job&&f.stream.job.kind==1?500u:5000u));g.event_waits++;
        if(g.wait_fail)return UINT32_MAX;
        if(g.event_waits<=g.event_timeouts) {
            if(g.pending==2)g.pending=1;
            return LME_TIMEOUT;
        }
        return 0;
    }
    assert(target==LME_THREAD&&(milliseconds==5000||milliseconds==UINT32_MAX));g.thread_waits++;
    if(e->sync_active)assert(!strcmp(e->sync_token,"@PJL ECHO SYNCEND1A"));
    return g.thread_timeout?LME_TIMEOUT:0;
}
static int reset_event(void *ctx,struct lme_state *e) {record(e,ctx,'R');g.resets++;return !g.reset_fail;}
static int stop_reader(void *ctx,struct lme_state *e,int cancel) {record(e,ctx,'X');assert(e->reader_present);g.stops++;g.stop_cancel+=(unsigned)cancel;return !g.stop_fail;}
static int start_reader(void *ctx,struct lme_state *e) {record(e,ctx,'S');assert(!e->reader_present);g.starts++;if(g.start_dirty) {e->reader_present=1;e->blocked=1;}return !g.start_fail;}
static int defer(void *ctx,struct lme_state *e,uint32_t job) {record(e,ctx,'Q');assert(job==123);g.defers++;return !g.defer_fail;}
static int write_setting(void *ctx,struct lme_state *e,const char *name,uint32_t value) {record(e,ctx,'G');assert(!strcmp(name,"RecentChange")&&!value);g.settings++;return !g.setting_fail;}
static uint16_t lang(void *ctx,struct lme_state *e) {record(e,ctx,'L');assert(f.gets==2);g.lang_calls++;return g.language_id;}
static uint32_t random_value(void *ctx,struct lme_state *e) {record(e,ctx,'H');return g.random;}
static int command(void *ctx,struct lme_state *e,uint32_t code) {record(e,ctx,'C');assert(g.commands<4);g.command_codes[g.commands++]=code;return !g.command_fail;}
static int completed(void *ctx,struct lme_state *e,uint32_t code) {
    record(e,ctx,'F');assert(g.completes<4);g.complete_codes[g.completes++]=code;
    if(g.reentry) {uint32_t done=99;assert(!lme_finish(e)&&!lms_write_win32(&f.stream,"x",1,&done)&&!done&&f.last==5023);}
    return !g.complete_fail;
}
static int release(void *ctx,struct lme_state *e) {record(e,ctx,'Z');assert(!f.base.printer_owned&&f.ends==1);g.releases++;return !g.release_fail;}
static int shared(void *ctx,struct lme_state *e) {record(e,ctx,'I');g.shared++;return g.hook;}
static int hook(void *ctx,struct lme_state *e) {record(e,ctx,'K');return g.hook;}
static void matches(const char *text) {assert(f.used==strlen(text)&&!memcmp(f.written,text,f.used)&&g.end.control_sent==f.used&&f.stream.confirmed_control==f.used&&!f.stream.confirmed_user);}
static void end_passed(const char *test) {printf("%s language monitor EndDoc passed; synthetic services only\n",test);}
static int end_port_write(void *p,const void *data,uint32_t n,uint32_t *done) {
    if(g.end.magic==LME_MAGIC&&!g.end.suffix&&(!f.stream.job.named_job||f.stream.job.kind!=1)&&!g.end.initial_error) {
        if(f.used<10)assert(!g.end.engine_exit);
        else if(!g.starts)assert(g.end.engine_exit);
    }
    return port_write(p,data,n,done);
}
static int end_vectors(const char *path) {
    FILE *in=fopen(path,"rb");assert(in);unsigned count=0;
    for(;;) {
        struct lms_job job;struct lme_frame expected,actual;size_t n=fread(&job,1,sizeof(job),in);if(!n)break;assert(n==sizeof(job));assert(fread(&expected,1,sizeof(expected),in)==sizeof(expected)&&expected.bytes<64);
        char data[64],out[64];assert(fread(data,1,expected.bytes,in)==expected.bytes);memset(out,'~',sizeof(out));
        assert(!lme_eoj(&job,out,expected.bytes-1,&actual)&&!memcmp(&actual,&expected,sizeof(actual)));for(unsigned i=0;i<64;i++)assert(out[i]=='~');
        assert(lme_eoj(&job,out,expected.bytes,&actual)&&!memcmp(&actual,&expected,sizeof(actual))&&!memcmp(out,data,expected.bytes));for(unsigned i=expected.bytes;i<64;i++)assert(out[i]=='~');
        count++;
    }
    assert(!ferror(in)&&fclose(in)==0&&count==1600);puts("1600 independent EOJ vectors passed");return 0;
}
int main(int argc,char **argv) {
    if(argc==3&&!strcmp(argv[1],"vectors"))return end_vectors(argv[2]);
    assert(argc==2);const char *test=argv[1];f.tick_step=1;f.values[0]=60;f.values[1]=60;g.random=0x1a;g.language_id=0x409;
    struct lm_monitor lower={NULL,port_open,NULL,port_start,end_port_write,port_read,port_end,port_close,NULL,NULL,NULL,NULL,NULL,NULL};
    struct lm_doc1 doc={printer_name,NULL,NULL};assert(lm_open_win32(&f.base,&lower,port_name,printer_name));assert(lm_start_win32(&f.base,printer_name,123,1,&doc));assert(lms_begin_win32(&f.stream,&f.base,1,1,1));f.stream.phase=3;
    struct lme_services services={&g,offline,deleting,pending,notice,readback,wait_for,reset_event,stop_reader,start_reader,defer,write_setting,lang,random_value,command,completed,release,shared,hook};
    if(!strcmp(test,"invalid")) {
        assert(!lme_initialize(NULL,&f.stream,&services,NULL));services.complete=NULL;assert(!lme_initialize(&g.end,&f.stream,&services,NULL)&&f.last==87);assert(!lme_finish(NULL));finish();end_passed(test);return 0;
    }
    const char *suffix=!strcmp(test,"suffix")||!strcmp(test,"named-suffix")?"@PJL COMMENT extra\n":!strcmp(test,"empty-suffix")?"":NULL;
    if(!strcmp(test,"generic")||!strcmp(test,"suffix")||!strcmp(test,"empty-suffix")||!strcmp(test,"generic-timeout")||!strcmp(test,"generic-deleting")||!strcmp(test,"unknown-generic"))f.stream.job.named_job=0;
    if(!strcmp(test,"kind3"))f.stream.job.kind=3;
    if(!strcmp(test,"no-reader")||!strcmp(test,"start-fail")||!strcmp(test,"start-dirty"))f.stream.job.reader_active=0;
    assert(lme_initialize(&g.end,&f.stream,&services,suffix));strcpy(g.end.language,"ENGLISH");
    if(!strcmp(test,"reinitialize")) {assert(!lme_initialize(&g.end,&f.stream,&services,NULL)&&f.last==5023);finish();end_passed(test);return 0;}
    if(!strcmp(test,"unknown")||!strcmp(test,"unknown-generic")||!strcmp(test,"tsunami")||!strcmp(test,"lang-fallback")||!strcmp(test,"start-fail")||!strcmp(test,"start-dirty")||!strcmp(test,"thread-timeout"))strcpy(g.end.language,"UnKnOwN");
    if(!strcmp(test,"lang-fallback"))g.language_id=0x411;
    if(!strcmp(test,"tsunami"))f.values[9]=1;
    if(!strcmp(test,"recent")||!strcmp(test,"setting-fail"))f.values[4]=2;
    if(!strcmp(test,"setting-fail"))g.setting_fail=1;
    if(!strcmp(test,"thread-timeout"))g.thread_timeout=1;
    if(!strncmp(test,"lang-",5)&&strcmp(test,"lang-fallback")) {strcpy(g.end.language,"unknown");assert(sscanf(test+5,"%hx",&g.language_id)==1);}
    if(!strcmp(test,"offline"))g.offline=1;
    if(!strcmp(test,"offline")||!strcmp(test,"offline-error")||!strcmp(test,"stop-fail"))g.end.legacy_platform=1;
    if(!strcmp(test,"offline-nt"))g.offline=1;
    if(!strcmp(test,"deleting")||!strcmp(test,"readback-fail")||!strcmp(test,"no-readback")||!strcmp(test,"notify-fail")||!strcmp(test,"generic-deleting"))g.deleting=1;
    if(!strcmp(test,"readback-fail"))g.read_fail=1;
    if(!strcmp(test,"no-readback"))g.end.services.readback=NULL;
    if(!strcmp(test,"notify-fail"))g.notify_fail=1;
    if(!strcmp(test,"deferred"))g.pending=1;
    if(!strcmp(test,"wait-deferred")) {g.pending=2;g.event_timeouts=1;}
    if(!strcmp(test,"generic-timeout")||!strcmp(test,"generic-deleting"))g.event_timeouts=2;
    if(!strcmp(test,"pending-error"))g.pending= -1;
    if(!strcmp(test,"offline-error"))g.offline= -1;
    if(!strcmp(test,"defer-fail")) {g.pending=1;g.defer_fail=1;}
    if(!strcmp(test,"reset-fail"))g.reset_fail=1;
    if(!strcmp(test,"wait-fail"))g.wait_fail=1;
    if(!strcmp(test,"stop-fail")) {g.offline=1;g.stop_fail=1;}
    if(!strcmp(test,"start-fail")||!strcmp(test,"start-dirty")) {g.start_fail=1;g.start_dirty=!strcmp(test,"start-dirty");}
    if(!strcmp(test,"cancel-request"))f.stream.cancel_requested=1;
    if(!strcmp(test,"cancel1223"))f.last=1223;
    if(!strcmp(test,"cancel1236"))f.last=1236;
    if(!strcmp(test,"cancel1167"))f.last=1167;
    if(!strcmp(test,"write-fail")) {f.fail_at=1;f.io_code=5;}
    if(!strcmp(test,"write-over"))f.over_at=1;
    if(!strcmp(test,"write-short"))f.short_bytes=3;
    if(!strcmp(test,"write-zero"))f.zero_calls=1;
    if(!strcmp(test,"write-timeout")) {f.stream.job.write_seconds=0;f.zero_calls=50;f.tick_mode=1;}
    if(!strcmp(test,"channel"))f.base.channel_thread=99;
    if(!strcmp(test,"complete-fail"))g.complete_fail=1;
    if(!strcmp(test,"release-fail"))g.release_fail=1;
    if(!strcmp(test,"reentry"))g.reentry=1;
    if(!strncmp(test,"hook",4)||!strcmp(test,"command-fail")||!strcmp(test,"null-hook")) {
        g.end.use_default=0;g.hook=!strcmp(test,"null-hook")?0:!strcmp(test,"hook2")?2:1;
        if(!strcmp(test,"null-hook"))g.end.services.end_hook=NULL;
        if(!strcmp(test,"hook-generic")||!strcmp(test,"command-fail"))f.stream.job.named_job=0;
        if(!strcmp(test,"command-fail"))g.command_fail=1;
        if(!strcmp(test,"hook-kind3"))f.stream.job.kind=3;
    }
    if(!strcmp(test,"shared")||!strcmp(test,"shared-missing")) {f.stream.shared_active=1;g.hook=1;if(!strcmp(test,"shared-missing"))g.end.services.shared_end=NULL;}
    int result=lme_finish(&g.end);
    if(strstr(test,"-fail")||!strcmp(test,"write-over")||!strcmp(test,"write-timeout")||!strcmp(test,"pending-error")||!strcmp(test,"offline-error")||!strcmp(test,"shared-missing")||!strcmp(test,"start-dirty")) {
        if(!strcmp(test,"readback-fail")||!strcmp(test,"start-fail"))assert(result&&g.end.finished&&!g.end.blocked);
        else {
            assert(!result&&!g.end.finished&&g.end.blocked&&f.stream.blocked);unsigned writes=f.writes,opens=f.opens;assert(!lme_finish(&g.end)&&f.writes==writes&&f.opens==opens);
            if(!strcmp(test,"release-fail"))assert(!f.base.printer_owned&&f.ends==1);
            else assert(f.base.printer_owned&&!f.ends);
            if(!strcmp(test,"stop-fail"))assert(g.end.reader_present&&g.end.cleanup_failed);
            if(!strcmp(test,"start-dirty"))assert(g.end.reader_present);
        }
        end_passed(test);return 0;
    }
    assert(g.end.finished&&!g.end.blocked&&!f.stream.blocked&&!f.base.printer_owned&&f.ends==1&&g.releases==1);
    assert(!lme_finish(&g.end)&&f.last==5023&&f.ends==1);
    if(!strcmp(test,"normal")||!strcmp(test,"write-short")||!strcmp(test,"write-zero")||!strcmp(test,"deleting")||!strcmp(test,"no-readback")||!strcmp(test,"recent")||!strcmp(test,"reentry")) {
        assert(result&&g.completes==1&&g.complete_codes[0]==0&&!f.base.suppress_sent);
        matches("\x1b%-12345X\n@PJL EOJ NAME = \"123\"\n\x1b%-12345X");
    }
    if(!strcmp(test,"generic")||!strcmp(test,"generic-timeout")||!strcmp(test,"generic-deleting")) {
        assert(result&&g.stops==1&&g.stop_cancel==1&&g.thread_waits==1&&!g.end.reader_present);
        matches("\x1b%-12345X\n@PJL EOJ\n\x1b%-12345X\x1b%-12345X\n@PJL USTATUSOFF\n\x1b%-12345X");
    }
    if(!strcmp(test,"suffix")||!strcmp(test,"empty-suffix")) {
        assert(result&&g.stops==1&&!g.stop_cancel&&g.thread_waits==1&&!g.end.reader_present);
        matches(!strcmp(test,"suffix")?"\x1b%-12345X\n@PJL EOJ\n\x1b%-12345X\x1b%-12345X\n@PJL COMMENT extra\n@PJL USTATUSOFF\n@PJL ECHO SYNCEND1A\n\x1b%-12345X":"\x1b%-12345X\n@PJL EOJ\n\x1b%-12345X\x1b%-12345X\n@PJL USTATUSOFF\n@PJL ECHO SYNCEND1A\n\x1b%-12345X");
    }
    if(!strcmp(test,"named-suffix")) {assert(result&&g.end.reader_present&&!g.stops);matches("\x1b%-12345X\n@PJL EOJ NAME = \"123\"\n\x1b%-12345X\x1b%-12345X\n@PJL COMMENT extra\n\x1b%-12345X");}
    if(!strcmp(test,"deferred")||!strcmp(test,"wait-deferred"))assert(!result&&g.end.deferred&&g.defers==1&&f.base.suppress_sent&&g.completes==0&&g.end.reader_present);
    if(!strcmp(test,"wait-deferred"))assert(g.event_waits==1);
    if(!strcmp(test,"offline")||!strncmp(test,"cancel1",7))assert(!result&&!f.writes&&g.stops==1&&f.base.suppress_sent&&!g.completes);
    if(!strcmp(test,"kind3"))assert(result&&g.end.hook_result==0&&g.completes==2&&g.complete_codes[0]==7&&g.complete_codes[1]==7&&g.commands==1&&g.command_codes[0]==6);
    if(!strcmp(test,"hook-kind3"))assert(!result&&g.completes==1&&g.complete_codes[0]==7&&!g.commands&&f.base.suppress_sent);
    if(!strcmp(test,"channel")||!strcmp(test,"null-hook"))assert(result&&!f.writes&&g.completes==1&&g.complete_codes[0]==0&&!g.event_waits);
    if(!strcmp(test,"offline-nt"))assert(result&&!strchr(g.calls,'P')&&g.end.hook_result==0&&f.writes);
    if(!strcmp(test,"hook-generic"))assert(result&&!f.writes&&g.completes==1&&g.complete_codes[0]==7&&g.commands==1&&g.command_codes[0]==6);
    if(!strcmp(test,"hook1")||!strcmp(test,"hook2")||!strcmp(test,"shared"))assert(!result&&!f.writes&&!g.completes&&f.base.suppress_sent);
    if(!strcmp(test,"unknown")||!strcmp(test,"lang-fallback")) {
        assert(result&&g.thread_waits==1&&g.stops==1&&!g.stop_cancel&&!g.end.sync_active&&!g.end.reader_present);
        matches("\x1b%-12345X\n@PJL EOJ NAME = \"123\"\n\x1b%-12345X\x1b%-12345X\n@PJL SET LANG=ENGLISH\n@PJL ECHO SYNCEND1A\n\x1b%-12345X");
    }
    if(!strcmp(test,"tsunami")) {assert(result&&g.lang_calls==1);matches("\x1b%-12345X\n@PJL EOJ NAME = \"123\"\n\x1b%-12345X\x1b%-12345X\n@PJL ECHO SYNCEND1A\n\x1b%-12345X");}
    if(!strcmp(test,"unknown-generic"))assert(result&&g.starts==1&&g.stops==2&&!g.end.reader_present);
    if(!strcmp(test,"thread-timeout"))assert(result&&g.stops==1&&g.stop_cancel==1&&!g.end.reader_present);
    if(!strncmp(test,"lang-",5)&&strcmp(test,"lang-fallback")) {
        static const char *const names[]={"FRENCH","ITALIAN","GERMAN","SPANISH","DANISH","DUTCH","FINNISH","NORWEGIAN","SWEDISH","RUSSIAN","TURKISH","POLISH","CZECH","HUNGARIAN","PORTUGUESE"};
        static const uint16_t ids[]={12,16,7,10,6,19,11,20,29,25,31,21,5,14,22};unsigned i=0;while(i<15&&ids[i]!=(g.language_id&511u))i++;assert(i<15);char expected[64];snprintf(expected,sizeof(expected),"@PJL SET LANG=%s\n",names[i]);assert(result&&strstr((char *)f.written,expected)&&!g.end.reader_present);
    }
    if(!strcmp(test,"recent"))assert(g.settings==1);
    if(!strcmp(test,"generic-deleting"))assert(g.notices==2&&g.readbacks==2&&g.event_waits==3);
    assert(lm_close_win32(&f.base));end_passed(test);return 0;
}
