/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_end.h"
static uint32_t length(const char *s) {uint32_t n=0;if(s)while(s[n])n++;return n;}
static void copy(char *out,const char *s) {while((*out++=*s++)) {}}
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static void bytes_copy(void *out,const void *in,size_t n) {unsigned char *d=out;const unsigned char *s=in;for(size_t i=0;i<n;i++)d[i]=s[i];}
static void error(struct lme_state *e,uint32_t code) {if(e&&e->stream&&e->stream->backend.set_error)e->stream->backend.set_error(e->stream->backend.context,code);}
static int block(struct lme_state *e,uint32_t code) {e->blocked=1;error(e,code);return 0;}
static int require(struct lme_state *e,int result) {if(e->stream->blocked)e->blocked=1;if(!result)return block(e,5023);return !e->blocked;}
int LM_CALL lme_eoj(const struct lms_job *job,char *out,uint32_t capacity,struct lme_frame *plan) {
    if(!job||!plan)return 0;
    char line[48];uint32_t n=0;const char *head=job->named_job&&job->kind==1?"@PJL EOJ NAME = \"":"@PJL EOJ";
    while(*head)line[n++]=*head++;
    if(job->named_job&&job->kind==1) {
        uint32_t id=job->job_id;if(id&0x80000000u) {line[n++]='-';id=0u-id;}
        char digits[10];uint32_t count=0;do {digits[count++]=(char)('0'+id%10);id/=10;}while(id);
        while(count)line[n++]=digits[--count];
        line[n++]='"';
    }
    line[n++]='\n';plan->offset[0]=0;plan->length[0]=10;plan->offset[1]=10;plan->length[1]=n;plan->offset[2]=10+n;plan->length[2]=9;plan->bytes=19+n;
    if(!out||capacity<plan->bytes)return 0;
    const char prologue[]="\x1b%-12345X\n",delimiter[]="\x1b%-12345X";
    for(uint32_t i=0;i<10;i++)out[i]=prologue[i];
    for(uint32_t i=0;i<n;i++)out[10+i]=line[i];
    for(uint32_t i=0;i<9;i++)out[10+n+i]=delimiter[i];
    return 1;
}
int LM_CALL lme_initialize(struct lme_state *e,struct lms_state *s,const struct lme_services *b,const char *suffix) {
    if(!e||!s||!b||s->magic!=LMS_MAGIC||s->busy||s->blocked||!s->base||s->base->magic!=LM_MAGIC||!s->base->port_owned||!s->base->printer_owned||s->base->blocked||s->base->busy||s->base->job!=s->job.job_id)return 0;
    if(e->magic||e->busy||e->blocked||e->reader_present) {s->backend.set_error(s->backend.context,5023);return 0;}
    if(!b->offline||!b->deleting||!b->pending||!b->notify_deleting||!b->wait||!b->reset||!b->stop_reader||!b->start_reader||!b->defer||!b->write_setting||!b->language_id||!b->random||!b->command||!b->complete||!b->release_buffers) {s->backend.set_error(s->backend.context,87);return 0;}
    zero(e,sizeof(*e));e->magic=LME_MAGIC;e->stream=s;bytes_copy(&e->services,b,sizeof(*b));e->suffix=suffix;e->reader_present=s->job.reader_active;e->use_default=1;copy(e->language,"unknown");return 1;
}
static int send(struct lme_state *e,const char *text,uint32_t n) {
    if(e->publish&&!require(e,e->publish(e->publish_context,e)))return 0;
    uint32_t sent=0;int ok=lms_control_locked(e->stream,text,n,&sent);e->control_sent+=sent;
    if(!ok)e->blocked=1;
    return ok;
}
static int send_text(struct lme_state *e,const char *s) {return send(e,s,length(s));}
static int prologue(struct lme_state *e) {return send_text(e,"\x1b%-12345X\n");}
static int delimiter(struct lme_state *e) {return send_text(e,"\x1b%-12345X");}
static int stop(struct lme_state *e,int cancel) {
    if(!e->reader_present)return 1;
    if(!e->services.stop_reader(e->services.context,e,cancel)) {e->cleanup_failed=1;return block(e,5023);}
    e->reader_present=0;e->sync_active=0;e->sync_token[0]=0;return 1;
}
static int reset(struct lme_state *e) {return require(e,e->services.reset(e->services.context,e));}
static int query(struct lme_state *e,int (*fn)(void *,struct lme_state *)) {int n=fn(e->services.context,e);if(n<0||e->blocked||e->stream->blocked) {block(e,5023);return -1;}return n;}
static int fail_eoj(struct lme_state *e) {(void)stop(e,1);(void)reset(e);return 0;}
static int deferred(struct lme_state *e) {
    if(!require(e,e->services.defer(e->services.context,e,e->stream->job.job_id)))return fail_eoj(e);
    e->deferred=1;e->wait_job=0;return reset(e);
}
static int deleted(struct lme_state *e) {
    if(!require(e,e->services.notify_deleting(e->services.context,e,e->stream->job.job_id)))return 0;
    if(e->services.readback&&!e->services.readback(e->services.context,e))return 0;
    return !e->blocked&&!e->stream->blocked;
}
static int sync_end(struct lme_state *e) {
    uint32_t n=e->services.random(e->services.context,e),at=17;copy(e->sync_token,"@PJL ECHO SYNCEND");
    /* The literal is 17 bytes; append uppercase %X without leading zeros. */
    char digits[8];uint32_t count=0;do {digits[count++]="0123456789ABCDEF"[n&15u];n>>=4;}while(n);
    while(count)e->sync_token[at++]=digits[--count];
    e->sync_token[at]=0;e->sync_active=1;
    int ok=send_text(e,e->sync_token)&&send_text(e,"\n")&&delimiter(e);
    if(ok&&e->reader_present) {
        uint32_t result=e->services.wait(e->services.context,e,LME_THREAD,UINT32_MAX);
        if(result==0)return stop(e,0);
        /* Failed observation does not prove exit; cancel and join is required. */
    }
    if(!stop(e,1))return 0;
    e->sync_active=0;e->sync_token[0]=0;return ok;
}
static int tail(struct lme_state *e) {
    if(!e->reader_present)return 1;
    int ok=prologue(e)&&(!e->suffix||send_text(e,e->suffix))&&send_text(e,"@PJL USTATUSOFF\n");
    if(ok) {
        if(e->suffix)return sync_end(e);
        if(e->engine_exit)(void)e->services.wait(e->services.context,e,LME_THREAD,5000);
        ok=delimiter(e);
    }
    if(!stop(e,1))return 0;
    return ok;
}
static int wait_end(struct lme_state *e) {
    if(!e->reader_present) {(void)reset(e);return 0;}
    int named=e->stream->job.named_job&&e->stream->job.kind==1,notified=0;e->wait_job=named?e->stream->job.job_id:0;
    for(;;) {
        uint32_t result=e->services.wait(e->services.context,e,LME_EVENT,named?500:5000);
        if(result==0)break;
        if(result!=LME_TIMEOUT) {block(e,5023);return fail_eoj(e);}
        int removing=query(e,e->services.deleting);if(removing<0)return fail_eoj(e);
        if(removing&&(!notified||named)) {if(!deleted(e))return fail_eoj(e);notified=1;if(named)break;}
        if(named) {int pending=query(e,e->services.pending);if(pending<0)return fail_eoj(e);if(pending)return deferred(e);}
    }
    e->wait_job=0;if(!reset(e))return fail_eoj(e);
    if(!e->stream->job.named_job)(void)tail(e);
    else if(e->suffix) {if(prologue(e)&&send_text(e,e->suffix))(void)delimiter(e);}
    return 0;
}
static int eoj(struct lme_state *e) {
    uint32_t code=e->initial_error;
    if(code==1223||code==1236||code==1167) {if(!stop(e,1))return 0;return reset(e);}
    int offline=e->legacy_platform?query(e,e->services.offline):0;if(offline<0)return fail_eoj(e);
    if(offline) {if(!stop(e,1))return 0;return reset(e);}
    if(e->stream->cancel_requested)return fail_eoj(e);
    if(e->stream->job.named_job&&e->stream->job.kind==1)e->wait_job=e->stream->job.job_id;
    int removing=query(e,e->services.deleting);if(removing<0)return fail_eoj(e);if(removing&&!deleted(e))return fail_eoj(e);
    char data[64];struct lme_frame plan;if(!lme_eoj(&e->stream->job,data,sizeof(data),&plan))return block(e,87);
    if(!send(e,data+plan.offset[0],plan.length[0]))return fail_eoj(e);
    if((!e->stream->job.named_job||e->stream->job.kind!=1)&&!e->suffix)e->engine_exit=1;
    for(unsigned i=1;i<3;i++)if(!send(e,data+plan.offset[i],plan.length[i]))return fail_eoj(e);
    /* Original class-3 branch stops/resets and returns zero, unlike the
     * cancellation paths that return the ResetEvent result. */
    if(e->stream->job.kind==3) {(void)fail_eoj(e);return 0;}
    if(e->stream->job.named_job&&e->stream->job.kind==1) {int pending=query(e,e->services.pending);if(pending<0)return fail_eoj(e);if(pending)return deferred(e);}
    return wait_end(e);
}
static int unknown(const char *s) {const char word[]="unknown";for(unsigned i=0;i<8;i++) {unsigned char c=(unsigned char)s[i];if(c>='A'&&c<='Z')c+=32;if(c!=(unsigned char)word[i])return 0;}return 1;}
static const char *language(uint16_t id) {
    static const uint16_t ids[]={9,12,16,7,10,6,19,11,20,29,25,31,21,5,14,22};
    static const char *const names[]={"ENGLISH","FRENCH","ITALIAN","GERMAN","SPANISH","DANISH","DUTCH","FINNISH","NORWEGIAN","SWEDISH","RUSSIAN","TURKISH","POLISH","CZECH","HUNGARIAN","PORTUGUESE"};
    for(unsigned i=0;i<16;i++)if(ids[i]==(id&511u))return names[i];
    return "ENGLISH";
}
static int prepare_language(struct lme_state *e) {
    if(!prologue(e)||!reset(e))return 0;
    e->engine_exit=0;e->wait_job=0;
    if(!e->reader_present&&e->stream->job.kind==1) {
        int ok=e->services.start_reader(e->services.context,e);if(e->blocked||e->stream->blocked)return 0;
        if(!ok)return 0;
        e->reader_present=1;
    }
    return 1;
}
int lme_default_end(void *context,struct lme_state *e) {
    (void)context;int result=eoj(e);
    if(e->blocked||e->stream->blocked)return result;
    if(unknown(e->language)&&prepare_language(e)) {
        const char *name=language(e->services.language_id(e->services.context,e));
        uint32_t value=0;(void)e->stream->backend.read_setting(e->stream->backend.context,e->stream,"Tsunami41",&value);
        if(e->stream->blocked) {e->blocked=1;return result;}
        if(!value) {
            char text[64];copy(text,"@PJL SET LANG=");copy(text+14,name);uint32_t n=length(text);text[n++]='\n';text[n]=0;
            if(!send(e,text,n))return result;
        }
        (void)sync_end(e);
    }
    if(e->blocked||e->stream->blocked)return result;
    uint32_t value=0;(void)e->stream->backend.read_setting(e->stream->backend.context,e->stream,"RecentChange",&value);
    if(e->stream->blocked) {e->blocked=1;return result;}
    if(value)(void)require(e,e->services.write_setting(e->services.context,e,"RecentChange",0));
    return result;
}
static int complete(struct lme_state *e,uint32_t command) {e->completed_calls++;return require(e,e->services.complete(e->services.context,e,command));}
int LM_CALL lme_finish(struct lme_state *e) {
    if(!e||e->magic!=LME_MAGIC)return 0;
    struct lms_state *s=e->stream;struct lm_state *base=s?s->base:NULL;
    if(e->busy||e->blocked||e->finished||!s||s->magic!=LMS_MAGIC||s->busy||s->blocked||!base||base->magic!=LM_MAGIC||base->busy||base->blocked||!base->port_owned||!base->printer_owned||base->job!=s->job.job_id) {error(e,5023);return 0;}
    e->busy=1;s->busy=1;e->initial_error=s->backend.error(s->backend.context);base->suppress_sent=0;
    int hook=0,active=base->channel_thread==0;
    if(active) {
        if(s->shared_active) {
            if(!e->services.shared_end) {block(e,50);goto out;}
            hook=e->services.shared_end(e->services.context,e);
        } else if(e->use_default||e->services.end_hook) {
            if(s->job.kind==3&&!complete(e,7))goto out;
            hook=e->use_default?lme_default_end(NULL,e):e->services.end_hook(e->services.context,e);
        }
    }
    e->hook_result=(uint32_t)hook;if(e->blocked||s->blocked)goto out;
    int command6=hook?!s->job.named_job:s->job.kind==3;
    if(command6) {e->command_calls++;if(!require(e,e->services.command(e->services.context,e,6)))goto out;}
    if(hook&&s->job.named_job) {base->suppress_sent=1;e->upper_result=0;}
    else {if(!complete(e,hook||s->job.kind==3?7:0))goto out;e->upper_result=1;}
    e->base_result=(uint32_t)lm_base_end(base);
    if(base->blocked) {e->blocked=1;goto out;}
    if(!require(e,e->services.release_buffers(e->services.context,e)))goto out;
    e->finished=1;
out:
    if(e->blocked)s->blocked=1;
    s->busy=0;e->busy=0;return e->blocked?0:(int)e->upper_result;
}
