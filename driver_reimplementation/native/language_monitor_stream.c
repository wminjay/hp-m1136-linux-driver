/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_stream.h"
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static void error(struct lms_state *s,uint32_t code) {if(s && s->backend.set_error)s->backend.set_error(s->backend.context,code);}
static int enter(struct lms_state *s) {
    if(!s || s->magic!=LMS_MAGIC) {error(s,87);return 0;}
    if(s->busy || s->blocked || !s->base || s->base->magic!=LM_MAGIC || s->base->blocked || s->base->busy || !s->base->port_owned || !s->base->printer_owned || s->base->job!=s->job.job_id) {error(s,5023);return 0;}s->busy=1;return 1;
}
static int leave(struct lms_state *s,int result) {s->busy=0;return s->blocked?0:result;}
static uint32_t setting(struct lms_state *s,const char *name,uint32_t fallback) {
    uint32_t value=0;return s->backend.read_setting(s->backend.context,s,name,&value)?value:fallback;
}
int LM_CALL lms_initialize(struct lms_state *s,struct lm_state *base,const struct lms_backend *b,uint32_t kind,uint32_t reader,uint32_t named) {
    if(!s||!base||!b||!b->error||!b->set_error||!b->tick||!b->read_setting||!b->local_time||base->magic!=LM_MAGIC||!base->port_owned||!base->printer_owned||base->blocked||base->busy)return 0;
    if(s->magic || s->aux_handle || s->blocked || s->busy) {b->set_error(b->context,5023);return 0;}
    zero(s,sizeof(*s));s->base=base;s->backend=*b;s->magic=LMS_MAGIC;s->busy=1;s->job.kind=kind;s->job.reader_active=reader;s->job.named_job=named;s->job.job_id=base->job;
    s->job.read_seconds=setting(s,"zlmsReadTimeout",60);
    if(!s->blocked)s->job.write_seconds=setting(s,"zlmsWriteTimeout",60);
    return leave(s,1);
}
static void cancellation(struct lms_state *s,uint32_t code) {
    if(!s->backend.cancel_job)return;
    if(s->cancel_requested) {s->cancel_calls++;(void)s->backend.cancel_job(s->backend.context,s);}
    if(code==1223 || code==1236 || code==1167) {s->cancel_calls++;(void)s->backend.cancel_job(s->backend.context,s);}
}
static int chunks(struct lms_state *s,const unsigned char *data,uint32_t n,uint32_t *done,int control) {
    uint32_t remaining=n;int result=1;*done=0;
    while(remaining) {
        uint32_t take=4096u-((uintptr_t)data&4095u);if(take>remaining)take=remaining;
        uint32_t actual=0;result=lm_base_write(s->base,data,take,&actual);
        if(!result || !actual) {
            uint32_t code=s->backend.error(s->backend.context);s->last_io_error=code;cancellation(s,code);
            if(!result) {s->blocked=1;s->output_uncertain=1;break;}
            if(!actual)break;
        }
        if(actual>take) {s->blocked=1;s->output_uncertain=1;error(s,1117);result=0;break;}
        data+=actual;remaining-=actual;*done+=actual;
        if(control==1)s->confirmed_control+=actual;else if(control==2)s->confirmed_shared+=actual;else s->confirmed_user+=actual;
    }
    /* Failed writes cannot establish bytes, even when a lower driver writes a
     * nonzero output count. The acquired helper trusted it; we retain/block.
     */
    if(s->blocked)return 0;
    return *done?1:result;
}
/* Internal control path for serialized upper EndDoc. Caller holds stream busy.
 * Kept separate from user Write phases; never starts a job or counts user data.
 */
int lms_shared_write_locked(struct lms_state *s,const void *data,uint32_t n,uint32_t *done) {
    if(!s||s->magic!=LMS_MAGIC||!s->busy||!s->shared_active||s->blocked||!done||(!data&&n))return 0;
    if(n&&(uintptr_t)data>UINTPTR_MAX-(n-1u)) {error(s,87);return 0;}
    return chunks(s,data,n,done,2);
}
int lms_control_locked(struct lms_state *s,const void *data,uint32_t n,uint32_t *sent) {
    if(!s||s->magic!=LMS_MAGIC||!s->busy||s->blocked||!sent||(!data&&n))return 0;
    *sent=0;if(n&&(uintptr_t)data>UINTPTR_MAX-(n-1u)) {error(s,87);return 0;}
    uint32_t last=s->backend.tick(s->backend.context),limit=s->job.write_seconds*1000u;
    while(*sent<n) {
        uint32_t count=0;int ok=chunks(s,(const unsigned char *)data+*sent,n-*sent,&count,1);*sent+=count;
        if(!ok)return 0;
        uint32_t now=s->backend.tick(s->backend.context);
        if(count)last=now;
        else if(now-last>limit) {s->blocked=1;error(s,1460);return 0;}
    }
    return 1;
}
static int flush_prefix(struct lms_state *s) {
    uint32_t limit=s->job.write_seconds*1000u;
    while(s->segment<4) {
        uint32_t length=s->plan.length[s->segment],offset=s->plan.offset[s->segment];
        uint32_t last=s->backend.tick(s->backend.context);
        while(s->segment_sent<length) {
            uint32_t actual=0;int ok=chunks(s,(const unsigned char *)s->prefix+offset+s->segment_sent,length-s->segment_sent,&actual,1);
            s->segment_sent+=actual;
            if(!ok)return 0;
            uint32_t now=s->backend.tick(s->backend.context);
            if(actual)last=now;
            else if(now-last>limit) {s->blocked=1;error(s,1460);return 0;}
        }
        s->segment++;s->segment_sent=0;
    }
    return 1;
}
int lms_default_startup(void *context,struct lms_state *s) {
    (void)context;
    if(!s->prefix_ready) {
        s->settings.density=setting(s,"Density",0);if(s->blocked)return 2;
        s->settings.jam_recovery=setting(s,"JamRecovery",0);if(s->blocked)return 2;
        s->settings.recent_change=setting(s,"RecentChange",0);if(s->blocked)return 2;
        s->backend.local_time(s->backend.context,&s->time);
        if(s->settings.recent_change==1) {
            s->settings.duplex_offset=setting(s,"DuplexImageOffset",0);if(s->blocked)return 2;
            s->settings.quiet_mode=setting(s,"QuietMode",0);if(s->blocked)return 2;
            s->settings.auto_off_check=setting(s,"AutoOffCheck",0);if(s->blocked)return 2;
            if(s->settings.auto_off_check) {s->settings.auto_off=setting(s,"AutoOff",0);if(s->blocked)return 2;}
            s->settings.tsunami41=setting(s,"Tsunami41",0);if(s->blocked)return 2;
            if(!s->settings.tsunami41) {s->settings.power_down=setting(s,"PowerDown",0);if(s->blocked)return 2;}
        }
        if(!lms_prefix(&s->job,&s->settings,&s->time,s->prefix,sizeof(s->prefix),&s->plan)) {s->blocked=1;error(s,8);return 2;}
        s->job.named_job=s->plan.named_job;s->prefix_ready=1;
    }
    return flush_prefix(s)?0:2;
}
int LM_CALL lms_write(struct lms_state *s,const void *data,uint32_t n,uint32_t *done) {
    if(!done || (!data && n)) {error(s,87);return 0;}*done=0;
    if(!enter(s))return 0;
    if(n && (uintptr_t)data>UINTPTR_MAX-(n-1u)) {error(s,87);return leave(s,0);}
    if(s->shared_active) {
        if(!s->backend.pump_shared) {error(s,50);return leave(s,0);}
        s->last_shared_result=s->backend.pump_shared(s->backend.context,s);if(s->blocked)return leave(s,0);*done=n;s->shared_user+=n;s->reported_user+=n;return leave(s,1);
    }
    if(!s->phase)s->phase=1;
    if(s->phase==1) {
        if(s->backend.startup) {
            int result=s->backend.startup(s->backend.context,s);
            if(s->blocked)return leave(s,0);
            if(result)return leave(s,result==1);
        }
        s->phase=2;
    }
    if(s->phase==2)s->phase=3;
    if(s->phase==4) {*done=n;s->discarded_user+=n;s->reported_user+=n;return leave(s,1);}
    if(s->phase!=3)return leave(s,1);
    int result=chunks(s,data,n,done,0);s->reported_user+=*done;return leave(s,result);
}
int LM_CALL lms_read(struct lms_state *s,void *data,uint32_t n,uint32_t *done) {
    if(!done || (!data && n)) {error(s,87);return 0;}*done=0;
    if(!enter(s))return 0;
    if(n && (uintptr_t)data>UINTPTR_MAX-(n-1u)) {error(s,87);return leave(s,0);}
    int result=lm_base_read(s->base,data,n,done);
    if(!result && s->backend.error(s->backend.context)==995) {*done=0;result=1;}
    if(s->base->blocked)s->blocked=1;
    return leave(s,result);
}
