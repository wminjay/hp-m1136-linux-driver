/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_stream.h"
struct builder {char *out;uint32_t n;};
static void byte(struct builder *b,char c) {if(b->out)b->out[b->n]=c;b->n++;}
static void text(struct builder *b,const char *s) {while(*s)byte(b,*s++);}
static void number(struct builder *b,uint32_t n,uint32_t minimum) {
    char digits[10];uint32_t count=0;do {digits[count++]=(char)('0'+n%10);n/=10;}while(n);
    for(uint32_t i=count;i<minimum;i++)byte(b,'0');
    while(count)byte(b,digits[--count]);
}
static void signed_number(struct builder *b,uint32_t n) {if(n&0x80000000u) {byte(b,'-');n=0u-n;}number(b,n,1);}
static void field(struct builder *b,const char *name,uint32_t value) {text(b,name);signed_number(b,value);byte(b,'\n');}
static void render(struct builder *b,const struct lms_job *j,const struct lms_settings *s,const struct lms_time *t,struct lms_plan *p) {
    p->offset[0]=b->n;text(b,"\x1b%-12345X\n");p->length[0]=b->n-p->offset[0];p->offset[1]=b->n;
    p->named_job=j->named_job;
    if(j->reader_active && j->kind==1) {
        text(b,"@PJL INFO STATUS\n@PJL USTATUS JOB = ON\n@PJL USTATUS PAGE = ON\n@PJL USTATUS DEVICE = ON\n@PJL USTATUS TIMED = ");number(b,j->read_seconds>>1,1);byte(b,'\n');
        if(j->named_job) {text(b,"@PJL JOB NAME = \"");signed_number(b,j->job_id);text(b,"\"\n");}else text(b,"@PJL JOB\n");
    } else {if(j->kind!=3)p->named_job=0;text(b,"@PJL JOB\n");}
    p->length[1]=b->n-p->offset[1];p->offset[2]=b->n;
    if(j->kind!=3) {
        uint32_t density=s->density;if((int32_t)density< -8 || (int32_t)density>8)density=0;
        field(b,"@PJL SET DENSITY=",density);text(b,s->jam_recovery?"@PJL SET JAMRECOVERY=ON\n":"@PJL SET JAMRECOVERY=OFF\n");
        text(b,"@PJL SET JOBATTR=\"JobAttr4=");number(b,t->year,4);number(b,t->month,2);number(b,t->day,2);number(b,t->hour,2);number(b,t->minute,2);number(b,t->second,2);text(b,"\"\n");
        if(s->recent_change==1) {
            text(b,"@PJL SET DUPLEXIMAGEADJUST=");uint32_t delta=s->duplex_offset<4?4-s->duplex_offset:s->duplex_offset-4;
            if(s->duplex_offset<4)byte(b,'-');
            number(b,delta>>1,1);byte(b,'.');byte(b,delta&1?'5':'0');byte(b,'\n');
            text(b,s->quiet_mode?"@PJL SET QUIETMODE=ON\n":"@PJL SET QUIETMODE=OFF\n");field(b,"@PJL SET POWERSAVETIME=",s->auto_off_check?s->auto_off:0);
            if(!s->tsunami41)field(b,"@PJL SET INACTIVEOFFTIME=",s->power_down);
        }
        if(j->kind==1)text(b,"@PJL INFO PAGECOUNT\n@PJL INQUIRE SERVICEID\n@PJL INQUIRE POWERSAVETIME\n@PJL INQUIRE INACTIVEOFFTIME\n@PJL INQUIRE LANG\n");
    }
    p->length[2]=b->n-p->offset[2];p->offset[3]=b->n;p->length[3]=0;p->bytes=b->n;
}
int LM_CALL lms_prefix(const struct lms_job *j,const struct lms_settings *s,const struct lms_time *t,char *out,uint32_t capacity,struct lms_plan *plan) {
    if(!j||!s||!t||!plan)return 0;
    struct builder count={NULL,0};render(&count,j,s,t,plan);
    if(!out || capacity<count.n)return 0;
    struct builder write={out,0};render(&write,j,s,t,plan);return 1;
}
