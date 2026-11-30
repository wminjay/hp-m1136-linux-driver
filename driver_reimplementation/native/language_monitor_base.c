/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_base.h"
enum {INVALID_PARAMETER=87,BUSY=170,IO_DEVICE=1117,INVALID_STATE=5023};
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static void error(struct lm_state *s,uint32_t n) {if(s && s->backend.set_error)s->backend.set_error(s->backend.context,n);}
static int enter(struct lm_state *s) {
    if(!s || s->magic!=LM_MAGIC) {error(s,INVALID_PARAMETER);return 0;}
    if(s->blocked || s->busy) {error(s,INVALID_STATE);return 0;}s->busy=1;return 1;
}
static int leave(struct lm_state *s,int result) {s->busy=0;return s->blocked?0:result;}
static int bad_cleanup(struct lm_state *s) {s->blocked=1;return 0;}
static int open_port(struct lm_state *s,const struct lm_backend *b,const void *lower,const uint16_t *port,const uint16_t *printer,uint32_t flags,const struct lm_port_opener *opener) {
    if(!s||!b||!lower||!b->set_error||!b->thread||!b->open_printer||!b->close_printer||!b->set_job||!b->copy_name)return 0;
    if(s->magic||s->port||s->printer||s->status_printer||s->blocked||s->busy) {b->set_error(b->context,INVALID_STATE);return 0;}
    zero(s,sizeof(*s));s->backend=*b;
    if(flags&LM_NT) {s->lower=*(const struct lm_monitor *)lower;s->lower.timeouts=NULL;}
    else {
        const struct lm_monitor_legacy *m=lower;const unsigned char *src=lower;unsigned char *dst=(void *)&s->lower;
        for(size_t i=0;i<9*sizeof(void *);i++)dst[i]=src[i];
        s->lower.configure=m->configure;s->lower.remove=m->remove;s->lower.data=m->data;s->lower.timeouts=m->timeouts;
    }
    if(opener?!opener->open:!s->lower.open) {b->set_error(b->context,INVALID_PARAMETER);return 0;}
    s->magic=LM_MAGIC;s->flags=flags;s->busy=1;
    (void)b->thread(b->context);
    if(printer)(void)b->copy_name(b->context,printer,(flags&LM_UNICODE)!=0,s->printer_name,sizeof(s->printer_name));
    int result=opener?opener->open(opener->monitor,port,&s->port):s->lower.open(port,&s->port);
    if(!result) {if(s->port)s->blocked=1;else s->magic=0;return leave(s,result);}
    if(!s->port) {s->blocked=1;return leave(s,0);}s->port_owned=1;
    if(flags&LM_LEGACY_STATUS) {
        int ok=b->open_printer(b->context,printer,(flags&LM_UNICODE)!=0,&s->status_printer);
        if(!ok && s->status_printer)s->blocked=1;
        else if(ok && !s->status_printer)s->blocked=1;
        else if(ok)s->status_owned=1;
    }
    return leave(s,result);
}
int LM_CALL lm_base_open(struct lm_state *s,const struct lm_backend *b,const void *lower,const uint16_t *port,const uint16_t *printer,uint32_t flags) {
    return open_port(s,b,lower,port,printer,flags,NULL);
}
int LM_CALL lm_base_open_monitor2(struct lm_state *s,const struct lm_backend *b,const struct lm_monitor *lower,const uint16_t *port,const uint16_t *printer,const struct lm_port_opener *opener) {
    return open_port(s,b,lower,port,printer,LM_UNICODE|LM_NT,opener);
}
static int close_job(struct lm_state *s) {
    if(!s->printer_owned)return 1;
    if(!s->backend.close_printer(s->backend.context,s->printer))return bad_cleanup(s);
    s->printer=NULL;s->printer_owned=0;return 1;
}
int LM_CALL lm_base_start(struct lm_state *s,const uint16_t *printer,uint32_t job,uint32_t level,const void *info) {
    if(!enter(s))return 0;
    uint32_t thread=s->backend.thread(s->backend.context);
    /* The acquired implementation checks the first BYTE even in Unicode mode. */
    if(!info||!printer||!*(const unsigned char *)printer) {error(s,INVALID_PARAMETER);return leave(s,0);}
    if(s->printer) {error(s,BUSY);return leave(s,0);}
    const struct lm_doc1 *doc=info;uint32_t mode=level==2?((const struct lm_doc2 *)info)->mode:0;
    int output=doc->output && *(const unsigned char *)doc->output;
    s->channel_thread=mode==1&&!output?thread:0;
    struct lm_doc1 filtered;
    if((s->flags&LM_NT) && level==1) {filtered=*doc;filtered.output=NULL;info=&filtered;}
    int result=s->backend.open_printer(s->backend.context,printer,(s->flags&LM_UNICODE)!=0,&s->printer);
    if(!result) {if(s->printer)s->blocked=1;return leave(s,0);}
    if(!s->printer) {s->blocked=1;return leave(s,0);}s->printer_owned=1;
    s->owner_thread=thread;s->job=job;
    (void)s->backend.copy_name(s->backend.context,printer,(s->flags&LM_UNICODE)!=0,s->printer_name,sizeof(s->printer_name));
    result=s->lower.start?s->lower.start(s->port,printer,job,level,info):0;
    if(!result)(void)close_job(s);
    return leave(s,result);
}
int LM_CALL lm_base_write(struct lm_state *s,const void *data,uint32_t n,uint32_t *done) {
    if(!enter(s))return 0;
    int result=s->lower.write?s->lower.write(s->port,data,n,done):0;
    if(s->lower.write && !result) {s->blocked=1;s->output_uncertain=1;}
    else if(result && done && *done>n) {s->blocked=1;s->output_uncertain=1;error(s,IO_DEVICE);result=0;}
    return leave(s,result);
}
int LM_CALL lm_base_read(struct lm_state *s,void *data,uint32_t n,uint32_t *done) {
    if(!enter(s))return 0;
    int result=s->lower.read?s->lower.read(s->port,data,n,done):0;
    if(result && done && *done>n) {s->blocked=1;error(s,IO_DEVICE);result=0;}
    return leave(s,result);
}
int LM_CALL lm_base_data(struct lm_state *s,uint32_t control,const uint16_t *value,const void *in,uint32_t in_bytes,void *out,uint32_t out_bytes,uint32_t *done) {
    if(!enter(s))return 0;
    int result=control && s->lower.data?s->lower.data(s->port,control,value,in,in_bytes,out,out_bytes,done):0;
    if(result && done && *done>out_bytes) {s->blocked=1;error(s,IO_DEVICE);return leave(s,0);}
    if(!result)error(s,INVALID_PARAMETER);
    return leave(s,result);
}
int LM_CALL lm_base_end(struct lm_state *s) {
    if(!enter(s))return 0;
    uint32_t thread=s->backend.thread(s->backend.context);
    if(s->channel_thread && s->owner_thread==thread)s->channel_thread=0;
    s->last_end_result=s->lower.end?s->lower.end(s->port):0;
    /* Original base EndDoc ignores the lower result and SetJob failure. This
     * is a spooler contract, not evidence that physical output succeeded.
     */
    if(!s->suppress_sent)s->last_set_job_result=s->backend.set_job(s->backend.context,s->printer,s->job,7,(s->flags&LM_UNICODE)!=0);
    s->job=0;s->owner_thread=0;
    if(!close_job(s))return leave(s,0);
    return leave(s,1);
}
int LM_CALL lm_base_close(struct lm_state *s) {
    if(!enter(s))return 0;
    /* Avoid the acquired base leak when called with a live printer job. No
     * automatic EndDoc/SetJob may declare an unfinished job sent to printer.
     */
    if(s->printer) {error(s,BUSY);return leave(s,0);}
    if(!s->lower.close) {s->blocked=1;error(s,127);return leave(s,0);}
    int result=s->lower.close(s->port);
    if(!result) {s->blocked=1;return leave(s,0);}s->port=NULL;s->port_owned=0;
    if(s->status_owned) {
        if(!s->backend.close_printer(s->backend.context,s->status_printer)) {s->blocked=1;return leave(s,0);}
        s->status_printer=NULL;s->status_owned=0;
    }
    s->magic=0;return leave(s,result);
}
