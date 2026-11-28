/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic replies and effects. */
#include "language_monitor_reply.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static struct {
    struct lmp_state s;uint32_t recent;int deleting,pending,hook,gate;char fatal,ordinary;
    unsigned used,reentry,reads,sleeps,stops,zero_tail,reenter_read;uint32_t ticks,step,last,sleep_value,stop_after;
    struct {char kind,name[32];uint32_t a,b,n;unsigned char bytes[512];} log[64];
    struct {const char *data;uint32_t n,error;int ok;} input[12];unsigned inputs;
} f;
static int log_effect(char kind,const char *name,uint32_t a,uint32_t b,const void *data,uint32_t n) {
    assert(f.used<64&&n<=512);unsigned i=f.used++;f.log[i].kind=kind;f.log[i].a=a;f.log[i].b=b;f.log[i].n=n;if(name) {assert(strlen(name)<32);strcpy(f.log[i].name,name);}if(n)memcpy(f.log[i].bytes,data,n);
    if(f.reentry)assert(!lmp_frame(&f.s,"USTATUS PAGE",12));
    return f.fatal==kind?-1:f.ordinary==kind?0:1;
}
static int get(void *ctx,const char *name,uint32_t *out) {assert(ctx==&f&&!strcmp(name,"RecentChange"));*out=f.recent;return log_effect('g',name,0,0,NULL,0);}
static int set(void *ctx,const char *name,uint32_t n) {assert(ctx==&f);return log_effect('w',name,n,0,NULL,0);}
static int notify(void *ctx,uint32_t category,uint32_t event,const void *p,uint32_t n) {assert(ctx==&f&&category==2&&(!n||p));return log_effect('n',NULL,event,0,p,n);}
static int online(void *ctx,int value) {assert(ctx==&f);return log_effect('o',NULL,(uint32_t)value,0,NULL,0);}
static int pending(void *ctx,uint32_t job,uint32_t code) {assert(ctx==&f);int n=log_effect('p',NULL,job,code,NULL,0);return n<0?n:f.pending;}
static int deleting(void *ctx) {assert(ctx==&f);int n=log_effect('d',NULL,0,0,NULL,0);return n<0?n:f.deleting;}
static int events(void *ctx,uint32_t mask) {assert(ctx==&f);return log_effect('e',NULL,mask,0,NULL,0);}
static int status(void *ctx,uint32_t severity,uint32_t mask) {assert(ctx==&f);return log_effect('s',NULL,severity,mask,NULL,0);}
static int store(void *ctx,const char *name,const void *p,uint32_t n) {assert(ctx==&f);return log_effect('r',name,0,0,p,n);}
static int hook(void *ctx,const char *p,uint32_t n) {assert(ctx==&f&&strlen(p)==n);(void)log_effect('h',NULL,0,0,NULL,0);return f.hook;}
static int gate(void *ctx) {assert(ctx==&f);(void)log_effect('t',NULL,0,0,NULL,0);return f.gate;}
static int read_port(void *ctx,void *data,uint32_t capacity,uint32_t *done) {
    assert(ctx==&f&&capacity==4095&&f.s.busy);
    if(f.reenter_read) {uint32_t error=99;struct lmp_input invalid={0};assert(!lmp_run(&f.s,&invalid,0,0,&error)&&!lmp_frame(&f.s,"USTATUS PAGE",12));}
    unsigned at=f.reads++;if(at>=f.inputs) {assert(f.zero_tail);*done=0;return 1;}
    *done=f.input[at].n;f.last=f.input[at].error;if(*done<=capacity&&*done)memcpy(data,f.input[at].data,*done);return f.input[at].ok;
}
static uint32_t error(void *ctx) {assert(ctx==&f);return f.last;}
static uint32_t tick(void *ctx) {assert(ctx==&f);uint32_t n=f.ticks;f.ticks+=f.step;return n;}
static void sleep_ms(void *ctx,uint32_t n) {assert(ctx==&f);f.sleeps++;f.sleep_value=n;f.ticks+=n;}
static int stopping(void *ctx) {assert(ctx==&f);f.stops++;return f.stop_after&&f.reads>=f.stop_after;}
static int process(const char *text) {return lmp_frame(&f.s,text,(uint32_t)strlen(text));}
static void kinds(const char *text) {assert(strlen(text)==f.used);for(unsigned i=0;i<f.used;i++)assert(f.log[i].kind==text[i]);}
static void written(unsigned i,const char *key,uint32_t n) {assert(i<f.used&&f.log[i].kind=='w'&&!strcmp(f.log[i].name,key)&&f.log[i].a==n);}
static uint32_t payload(unsigned i) {uint32_t n=0;assert(i<f.used&&f.log[i].n==4);memcpy(&n,f.log[i].bytes,4);return n;}
static int property(void *ctx,const char *section,const char *key,uint32_t key_n,const char *value,uint32_t value_n) {assert(ctx==&f&&!strcmp(section,"PrintSettings")&&key_n+1+value_n<=512);char name[32];assert(key_n<32);memcpy(name,key,key_n);name[key_n]=0;return log_effect('v',name,0,0,value,value_n);}
static void passed(const char *test) {printf("%s language monitor reply passed; synthetic effects only\n",test);}
static uint32_t hash_word(uint32_t h,uint32_t n) {for(unsigned i=0;i<4;i++) {h^=(n>>(8*i))&255u;h*=16777619u;}return h;}
static int oracles(void) {
    const struct lmp_map default_rows[]={{10007,1024,{0}},{10023,1024,{0}},{10031,512,{0}},{42000,8,{0}},{42001,8,{0}}};
    const struct lmp_map custom_rows[]={{10001,77,{0}},{19999,99,{0}},{0,0,{0}},{40021,1,{0}}};uint32_t hashes[3];
    for(unsigned mode=0;mode<3;mode++) {uint32_t hash=2166136261u;for(uint32_t code=0;code<65536;code++) {struct lmp_status result;assert(lmp_status_map(code,mode==1?default_rows:mode==2?custom_rows:NULL,mode==1?5:mode==2?4:0,&result));hash=hash_word(hash,result.code);hash=hash_word(hash,result.severity);hash=hash_word(hash,result.mask);}hashes[mode]=hash;}
    uint32_t random=1210;for(uint32_t i=0;i<16105;i++) {
        uint32_t raw;if(i<=100)raw=i;else if(i<105) {const uint32_t edges[]={0x7fffffffu,0x80000000u,0xfffffffeu,0xffffffffu};raw=edges[i-101];}else {random=random*1664525u+1013904223u;raw=random;}
        uint32_t delta=raw<4?4-raw:raw-4;char text[32];snprintf(text,sizeof(text),"%s%u.%c",raw<4?"-":"",delta>>1,delta&1?'5':'0');assert(lmp_duplex(text)==raw);
    }
    printf("reply_oracles status0=%u status1=%u status2=%u duplex=16105\n",hashes[0],hashes[1],hashes[2]);return 0;
}
int main(int argc,char **argv) {
    assert(argc==2);const char *test=argv[1];if(!strcmp(test,"oracles"))return oracles();f.step=1;f.pending=1;f.gate=1;
    struct lmp_effects e={&f,get,set,notify,online,pending,deleting,events,status,store,NULL,NULL};
    if(!strcmp(test,"invalid")) {assert(!lmp_initialize(NULL,&e,NULL,0));e.notify=NULL;assert(!lmp_initialize(&f.s,&e,NULL,0));passed(test);return 0;}
    assert(lmp_initialize(&f.s,&e,NULL,0));f.s.current_job=f.s.wait_job=123;f.s.named_job=1;
    if(!strcmp(test,"reinitialize")) {assert(!lmp_initialize(&f.s,&e,NULL,0));passed(test);return 0;}
    if(!strcmp(test,"bad-arguments")) {assert(!lmp_frame(&f.s,NULL,1)&&!lmp_batch(&f.s,NULL,1)&&!lmp_frame(&f.s,"x",4096));assert(!f.used&&!f.s.frames);passed(test);return 0;}
    if(!strcmp(test,"service-id")) {assert(process("@PJL INQUIRE SERVICEID\r\n123456"));kinds("w");written(0,"BornDate",123456);assert(!strcmp(f.s.service_id,"123456"));}
    else if(!strcmp(test,"service-overflow")) {assert(process("@PJL INQUIRE SERVICEID\n999999999999999"));written(0,"BornDate",UINT32_MAX);}
    else if(!strcmp(test,"service-long")) {assert(process("@PJL INQUIRE SERVICEID\n1234567890123456"));assert(!f.used&&f.s.rejected_tokens==1&&!f.s.service_id[0]);}
    else if(!strcmp(test,"duplex")) {assert(process("@PJL INQUIRE DUPLEXIMAGEADJUST\n-0.5"));kinds("gw");written(1,"DuplexImageOffset",3);}
    else if(!strcmp(test,"duplex-max")) {assert(process("@PJL INQUIRE DUPLEXIMAGEADJUST\n2147483645.5"));written(1,"DuplexImageOffset",UINT32_MAX);}
    else if(!strcmp(test,"recent")) {f.recent=2;assert(process("@PJL INQUIRE QUIETMODE\nON"));kinds("g");assert(!strcmp(f.s.quiet,"ON"));}
    else if(!strcmp(test,"quiet")) {assert(process("@PJL INQUIRE QUIETMODE oN\n"));written(1,"QuietMode",1);}
    else if(!strcmp(test,"quiet-other")) {assert(process("@PJL INQUIRE QUIETMODE yes\n"));written(1,"QuietMode",0);}
    else if(!strcmp(test,"power")) {assert(process("@PJL INQUIRE POWERSAVETIME\n15"));kinds("gww");written(1,"AutoOff",15);written(2,"AutoOffCheck",1);}
    else if(!strcmp(test,"power-zero")) {assert(process("@PJL INQUIRE POWERSAVETIME\n0"));kinds("gw");written(1,"AutoOffCheck",0);}
    else if(!strcmp(test,"power-invalid")) {assert(process("@PJL INQUIRE POWERSAVETIME\ninvalid"));written(1,"AutoOffCheck",0);}
    else if(!strcmp(test,"inactive")) {assert(process("@PJL INQUIRE INACTIVEOFFTIME\n-1"));written(1,"PowerDown",UINT32_MAX);}
    else if(!strcmp(test,"language")) {assert(process("@PJL INQUIRE LANG\r\nGERMAN"));assert(!f.used&&!strcmp(f.s.language,"GERMAN"));}
    else if(!strcmp(test,"scanf-whitespace")) {assert(process("@PJLINQUIRELANGGERMAN"));assert(!strcmp(f.s.language,"GERMAN"));}
    else if(!strcmp(test,"class-first")) {assert(process("@PJL INQUIRE LANG\nONLINE=FALSE"));assert(!f.used&&!f.s.offline&&!strcmp(f.s.language,"ONLINE=FALSE"));}
    else if(!strcmp(test,"hook-consume")) {f.s.effects.class_hook=hook;f.hook=1;assert(process("ONLINE=FALSE USTATUS PAGE"));kinds("h");assert(!f.s.offline);}
    else if(!strcmp(test,"hook-fallthrough")) {f.s.effects.class_hook=hook;assert(process("ONLINE=FALSE USTATUS PAGE"));kinds("hon");}
    else if(!strcmp(test,"no-default-hook")) {f.s.default_hook=0;assert(process("@PJL INQUIRE SERVICEID\n123"));assert(!f.used);}
    else if(!strcmp(test,"online")) {assert(process("ONLINE=FALSE ONLINE=TRUE"));kinds("o");assert(f.s.offline&&f.log[0].a==0);}
    else if(!strcmp(test,"online-true")) {f.s.offline=1;assert(process("ONLINE=TRUE"));assert(!f.s.offline&&f.log[0].a==1);}
    else if(!strcmp(test,"start")||!strcmp(test,"start-partial-number")) {assert(process(!strcmp(test,"start")?"@PJL USTATUS JOB\r\nSTART\r\nNAME=\"123\"":"USTATUS JOB\r\nSTART\nNAME=\"123oops"));kinds("n");assert(!f.log[0].a&&payload(0)==123);}
    else if(!strcmp(test,"start-unquoted")) {assert(process("USTATUS JOB\r\nSTART\nNAME=123"));assert(!f.log[0].n);}
    else if(!strncmp(test,"end",3)) {
        if(!strcmp(test,"end-generic")) {f.s.named_job=0;f.s.stop_after_end=1;}
        if(!strcmp(test,"end-other"))f.s.wait_job=999;
        if(!strcmp(test,"end-deleting"))f.deleting=1;
        const char *p=!strcmp(test,"end-min")?"USTATUS JOB\r\nEND\nNAME=\"-2147483648\"":!strcmp(test,"end-invalid-result")||!strcmp(test,"end-deleting")?"USTATUS JOB\r\nEND\nNAME=123\nRESULT=ERROR":!strcmp(test,"end-no-name")?"USTATUS JOB\r\nEND":"USTATUS JOB\r\nEND\nNAME=123\nRESULT=OK";
        assert(process(p));assert(f.log[0].kind=='n'&&f.log[0].a==1);if(!strcmp(test,"end-min"))assert(payload(0)==0x80000000u);
        if(!strcmp(test,"end-generic")) {kinds("ned");assert(f.s.exit_requested&&f.s.cancel_requested);}
        if(!strcmp(test,"end")) {kinds("nped");assert(f.s.cancel_requested&&!f.s.exit_requested&&f.log[1].b==7);}
        if(!strcmp(test,"end-other")) {kinds("npd");assert(!f.s.exit_requested);}
        if(!strcmp(test,"end-invalid-result"))assert(f.s.exit_requested);
        if(!strcmp(test,"end-deleting"))assert(!f.s.exit_requested);
        if(!strcmp(test,"end-no-name"))assert(!f.log[0].n);
    }
    else if(!strcmp(test,"canceled")||!strcmp(test,"canceled-generic")) {if(!strcmp(test,"canceled-generic"))f.s.named_job=0;assert(process("USTATUS JOB\r\nCANCELED\nNAME=123"));if(f.s.named_job) {kinds("npe");assert(f.log[1].b==3);}else kinds("n");assert(!f.s.cancel_requested&&!f.s.exit_requested);}
    else if(!strcmp(test,"sync-end")||!strcmp(test,"sync-wait")) {strcpy(f.s.sync_end,"@PJL ECHO SYNCEND1");strcpy(f.s.sync_wait,"@PJL ECHO SYNCWAIT1");assert(process(!strcmp(test,"sync-end")?"@PJL ECHO SYNCEND1":"@PJL ECHO SYNCWAIT1"));if(!strcmp(test,"sync-end"))assert(f.s.exit_requested&&!f.used);else {kinds("e");assert(f.log[0].a==LMP_SYNC);}}
    else if(!strcmp(test,"page")) {assert(process("xxUSTATUS PAGE 1"));kinds("n");assert(f.log[0].a==2&&!f.log[0].n);}
    else if(!strcmp(test,"memory")) {assert(process("@PJL INFO MEMORY\r\nTOTAL=65536"));written(0,"Memory",65536);}
    else if(!strcmp(test,"pagecount")||!strcmp(test,"pagecount-named")) {assert(process(!strcmp(test,"pagecount")?"@PJL INFO PAGECOUNT\n-1":"@PJL INFO PAGECOUNT\r\nPAGECOUNT = -1"));written(0,"PageCount",UINT32_MAX);}
    else if(!strcmp(test,"status")||!strcmp(test,"status-gate")) {if(!strcmp(test,"status-gate")) {f.s.effects.status_gate=gate;f.gate=0;}const char *p="@PJL INFO STATUS\r\nCODE=30016\r\nONLINE=TRUE";assert(process(p));if(f.s.effects.status_gate)kinds("ot");else {kinds("osnn");assert(f.log[1].a==2&&f.log[1].b==2097152&&f.log[2].a==3&&payload(2)==30016&&f.log[3].a==18&&f.log[3].n==strlen(p)-20&&!memcmp(f.log[3].bytes,p+20,strlen(p)-20));}}
    else if(!strcmp(test,"config")) {assert(process("@PJL INFO CONFIG\r\nIN TRAYS [4 ENUMERATED]\r\nINTRAY1 MP\r\nINTRAY2 PAPERTRAY\r\nINTRAY4 PAPERTRAY\r\n"));kinds("wwwww");written(0,"InTrays",4);written(1,"InTray1",1);written(2,"InTray2",1);written(3,"InTray3",0);written(4,"InTray4",1);}
    else if(!strncmp(test,"report-",7)) {
        static const char *const words[]={"UTMEMORY","UTPRINT","UTPAPER","UTPRODSETTING","PRODINFO","LOG","TRACKING","SUPPLIES","CONFIGPAGE","NETWORK"};static const char *const sections[]={"Memory","PrintSettings","PaperSettings","ProductSettings","ProductInformation","LogInformation","TrackingInformation","BlackSupply","PrintSettings","NetInfo"};unsigned i=0;while(i<10&&strcmp(test+7,words[i]))i++;assert(i<10);char text[128];snprintf(text,sizeof(text),"@PJL INFO %s\r\nA = B\r\n",words[i]);assert(process(text));kinds("nr");assert(f.log[0].a==4+i&&!strcmp(f.log[1].name,sections[i])&&f.log[1].n==7&&!memcmp(f.log[1].bytes,"A = B\r\n",7));
    }
    else if(!strcmp(test,"supplies")) {assert(process("@PJL INFO SUPPLIES\r\nCARTRIDGE = CYAN\r\nLEVEL = 20\r\n\r\nCARTRIDGE = BLACK\r\nLEVEL = 70\r\n\r\n"));kinds("nrr");assert(!strcmp(f.log[1].name,"CyanSupply")&&!strcmp(f.log[2].name,"BlackSupply"));assert(f.log[1].n==13&&!memcmp(f.log[1].bytes,"\nLEVEL = 20\r\n",13));}
    else if(!strcmp(test,"supplies-unknown")) {assert(process("@PJL INFO SUPPLIES\r\nCARTRIDGE = ORANGE\r\nLEVEL = 20\r\n\r\n"));kinds("n");}
    else if(!strcmp(test,"properties")||!strcmp(test,"properties-malformed")||!strcmp(test,"properties-negative")) {const char *p=!strcmp(test,"properties-malformed")?"A = B\n":" \r\nA = B\r\nC = D\r\nMARSLOGEND = 1\r\nbad";if(!strcmp(test,"properties-negative"))f.fatal='v';int ok=lmp_properties(p,(uint32_t)strlen(p),"PrintSettings",property,&f);assert(ok==!strcmp(test,"properties"));if(ok) {kinds("vv");assert(!strcmp(f.log[0].name,"A")&&f.log[0].n==1&&f.log[0].bytes[0]=='B');}}
    else if(!strcmp(test,"batch")||!strcmp(test,"batch-exit")) {strcpy(f.s.sync_end,"@PJL ECHO SYNCEND1");const char *p=!strcmp(test,"batch-exit")?"@PJL ECHO SYNCEND1\f@PJL INFO PAGECOUNT\n7\f":"USTATUS PAGE\fUSTATUS PAGE\ftail";assert(lmp_batch(&f.s,p,(uint32_t)strlen(p)));assert(f.s.frames==2&&f.s.batches==1);if(!strcmp(test,"batch-exit")) {written(0,"PageCount",7);assert(f.s.exit_requested);}else {kinds("nn");assert(f.s.dropped_tail==4);}}
    else if(!strcmp(test,"drop-tail")) {const char *p="USTATUS JOB\r\nST";assert(lmp_batch(&f.s,p,(uint32_t)strlen(p))&&lmp_batch(&f.s,"ART\f",4));assert(!f.used&&f.s.frames==1&&f.s.dropped_tail==strlen(p));}
    else if(!strcmp(test,"nul")) {const char p[]="USTATUS\0PAGE\fX\0Y";assert(lmp_batch(&f.s,p,sizeof(p)-1));assert(f.s.replaced_nul==2&&f.s.dropped_tail==3&&!f.used);}
    else if(!strcmp(test,"ordinary-failure")) {f.ordinary='w';assert(process("@PJL INQUIRE POWERSAVETIME 15"));kinds("gww");assert(f.s.ordinary_failures==2&&!f.s.blocked);}
    else if(!strcmp(test,"fatal")||!strcmp(test,"fatal-batch")) {f.fatal='w';const char *p="@PJL INFO PAGECOUNT\n7\fUSTATUS PAGE\f";assert(!(!strcmp(test,"fatal")?process("@PJL INFO PAGECOUNT\n7"):lmp_batch(&f.s,p,(uint32_t)strlen(p))));assert(f.s.blocked);if(!strcmp(test,"fatal-batch"))assert(f.s.unprocessed_bytes==13&&!memcmp(f.s.raw+f.s.unprocessed_offset,"USTATUS PAGE\f",13));unsigned used=f.used;assert(!process("USTATUS PAGE")&&f.used==used);}
    else if(!strcmp(test,"reentry")) {f.reentry=1;assert(process("USTATUS PAGE"));kinds("n");}
    else if(!strncmp(test,"run-",4)) {
        struct lmp_input input={&f,read_port,error,tick,sleep_ms,stopping};strcpy(f.s.sync_end,"@PJL ECHO SYNCEND1");static const char end[]="@PJL ECHO SYNCEND1\f";f.inputs=1;f.input[0].data=end;f.input[0].n=sizeof(end)-1;f.input[0].ok=1;
        if(!strcmp(test,"run-zero")||!strcmp(test,"run-abort")||!strcmp(test,"run-wrap")) {f.input[1]=f.input[0];memset(&f.input[0],0,sizeof(f.input[0]));f.input[0].ok=strcmp(test,"run-abort")!=0;f.input[0].error=995;f.inputs=2;if(!strcmp(test,"run-wrap"))f.ticks=UINT32_MAX-1;}
        if(!strcmp(test,"run-first-unlimited")) {for(unsigned i=6;i>0;i--)f.input[i]=f.input[0];for(unsigned i=0;i<6;i++) {f.input[i].n=0;f.input[i].ok=1;}f.inputs=7;f.step=500;}
        if(!strcmp(test,"run-error")) {f.input[0].ok=0;f.input[0].error=5;f.input[0].n=0;}
        if(!strcmp(test,"run-over"))f.input[0].n=4096;
        if(!strcmp(test,"run-stop")) {f.inputs=0;f.zero_tail=1;f.stop_after=1;}
        if(!strcmp(test,"run-reentry"))f.reenter_read=1;
        if(!strcmp(test,"run-timeout")||!strcmp(test,"run-no-timeout")) {f.input[0].data="x\f";f.input[0].n=2;f.zero_tail=1;f.step=500;if(!strcmp(test,"run-no-timeout"))f.stop_after=5;}
        if(!strcmp(test,"run-nul")) {static const char data[]="X\0Y\f@PJL ECHO SYNCEND1\f";f.input[0].data=data;f.input[0].n=sizeof(data)-1;}
        uint32_t code=99;int ok=lmp_run(&f.s,&input,!strcmp(test,"run-no-timeout")?0:1,0,&code);
        if(!strcmp(test,"run-error")||!strcmp(test,"run-timeout")) {assert(!ok);kinds("e");assert(f.log[0].a==3&&f.s.run_reason==(!strcmp(test,"run-error")?LMP_READ_FAILURE:LMP_READ_TIMEOUT));if(!strcmp(test,"run-error"))assert(code==5);}
        else if(!strcmp(test,"run-over"))assert(!ok&&code==1117&&f.s.blocked&&f.s.run_reason==LMP_OVERCOUNT);
        else {assert(ok&&!code&&f.s.run_reason==(!strcmp(test,"run-stop")||!strcmp(test,"run-no-timeout")?LMP_STOP_REQUESTED:LMP_MESSAGE_EXIT));if(!strcmp(test,"run-zero")||!strcmp(test,"run-wrap")||!strcmp(test,"run-abort"))assert(f.sleeps==1&&f.sleep_value==49);if(!strcmp(test,"run-nul"))assert(f.s.replaced_nul==1&&f.s.frames==2);}
        assert(!f.s.busy);
    }
    else if(!strcmp(test,"unknown")) {assert(process("unrecognized"));assert(!f.used);}
    else assert(0);
    passed(test);return 0;
}
