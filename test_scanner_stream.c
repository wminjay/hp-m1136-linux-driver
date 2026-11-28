/* SPDX-License-Identifier: GPL-2.0-or-later. Memory transport and copied pages. */
#include "scanner_acquire.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
struct guarded {unsigned char before[16],data[4096],after[16];};
struct saved {struct ac_page page;unsigned char source[512],pixels[512];};
static struct {
    struct ac_state state;struct guarded frame,source,pixels;
    unsigned char wire[65536],settings[100];uint32_t bytes,offset,commands[16],command_count;
    uint32_t events[256],event_count,seen,saved,stop_at,stop_code,stop_start,late,drain,abort_reply,allow_wait;
    struct saved copies[16];
} f;
static uint32_t get(const unsigned char *p) {return (uint32_t)p[0]<<24|(uint32_t)p[1]<<16|(uint32_t)p[2]<<8|p[3];}
static void put(unsigned char *p,uint32_t v) {p[0]=(unsigned char)(v>>24);p[1]=(unsigned char)(v>>16);p[2]=(unsigned char)(v>>8);p[3]=(unsigned char)v;}
static void append(unsigned op,const void *data,uint32_t bytes) {
    assert(f.bytes+32+bytes<=sizeof(f.wire));unsigned char *p=f.wire+f.bytes;memset(p,0,32);put(p,AC_MAGIC);put(p+4,op);put(p+20,bytes);
    if(bytes) {memcpy(p+32,data,bytes);}f.bytes+=32+bytes;
}
static void guards(void) {
    const struct guarded *all[]={&f.frame,&f.source,&f.pixels};
    for(unsigned a=0;a<3;a++)for(unsigned i=0;i<16;i++)assert(all[a]->before[i]==0xa5 && all[a]->after[i]==0xa5);
}
static void reentry(void) {
    assert(f.state.callback_busy);uint32_t consumed=0x4242,n=0x4343;const unsigned char *p=NULL;uint64_t now=f.state.now;
    assert(ac_tick(&f.state,1)==AC_ARGUMENT && ac_cancel(&f.state,1)==AC_ARGUMENT && ac_transport_failed(&f.state,1)==AC_ARGUMENT);
    assert(ac_feed(&f.state,NULL,0,&consumed,1)==AC_ARGUMENT && consumed==0x4242);
    assert(ac_next_write(&f.state,&p,&n)==AC_ARGUMENT && !p && n==0x4343);
    assert(ac_write_result(&f.state,0,0,1)==AC_ARGUMENT && f.state.now==now);
    assert(ac_action(&f.state)==AC_READ && ac_deadline(&f.state)>now);
}
static void event(void *ctx,uint32_t op,uint32_t state) {
    assert(ctx==&f && state==f.state.event && f.event_count<256);reentry();f.events[f.event_count++]=op;
    if(op==24)assert(f.state.more_pages);
    if(op==12)assert(!f.state.more_pages && !f.state.job_possible);
}
static int page(void *ctx,const struct ac_page *p) {
    assert(ctx==&f && p && p->source==f.source.data && p->pixels==f.pixels.data);
    assert(f.state.job_possible && f.state.ownership==2 && f.state.event==5 && f.state.page_complete);
    assert(p->index==f.seen++ && p->dpi==150 && p->source_bytes<=512 && p->pixel_bytes<=512);reentry();guards();
    if(f.stop_at==f.seen)return (int)f.stop_code;
    struct saved *save=&f.copies[f.saved++];save->page=*p;
    memcpy(save->source,p->source,p->source_bytes);memcpy(save->pixels,p->pixels,p->pixel_bytes);return AC_PAGE_ACCEPT;
}
static void begin(unsigned layout,unsigned limit) {
    memset(&f.state,0,sizeof(f.state));memset(&f.frame,0xa5,sizeof(f.frame));memset(&f.source,0xa5,sizeof(f.source));memset(&f.pixels,0xa5,sizeof(f.pixels));
    struct ac_config c={150,layout,0,0,100,100,0,0,30000,30000,180000};
    struct ac_storage storage={f.frame.data,f.source.data,f.pixels.data,4096,4096,4096};
    struct ac_receiver r={&f,page,event,limit,10000,UINT64_C(1)<<40};
    assert(ac_begin_stream(&f.state,&c,&storage,&r,0)==AC_WRITE);
}
static void image(unsigned index,unsigned layout,int varied) {
    unsigned width=varied?1+index%4:3,height=varied?1+index%5:2,stride=width+1,components=layout==AC_GRAY8?1:3;
    unsigned char raw[512]={0};put(raw,layout==AC_GRAY8?6:10);put(raw+12,1);put(raw+16,width);put(raw+20,stride);
    for(unsigned i=0;i<stride*height*components;i++)raw[24+i]=(unsigned char)(varied?index*41+i:i);
    append(5,raw,24+stride*height*components);
}
static void make(unsigned sheets,unsigned pages,unsigned explicit_new,unsigned layout,int varied) {
    unsigned char initial[100]={0};put(initial+88,1500);put(initial+92,850);append(6,initial,100);
    memcpy(f.settings,initial,100);put(f.settings+12,150);put(f.settings+60,layout==AC_GRAY8?6:10);put(f.settings+72,100);put(f.settings+76,100);put(f.settings+96,layout==AC_GRAY8?0:1);
    append(0,NULL,0);append(7,NULL,0);if(!f.late)append(2,NULL,0);append(9,f.settings,100);
    unsigned index=0;
    for(unsigned sheet=0;sheet<sheets;sheet++) {
        append(10,NULL,0);
        for(unsigned p=0;p<pages;p++) {
            append(11,NULL,0);if(f.stop_start==index+1)goto cancel;
            image(index++,layout,varied);append(14,NULL,0);if(f.stop_at==index)goto cancel;
        }
        append(13,NULL,0);if(explicit_new)append(24,NULL,0);
    }
    append(12,NULL,0);if(f.late)append(2,NULL,0);append(1,NULL,0);return;
cancel:
    if(f.drain) {image(15,layout,0);append(13,NULL,0);append(24,NULL,0);append(12,NULL,0);}
    if(f.late)append(2,NULL,0);
    append(f.abort_reply?4:3,NULL,0);append(1,NULL,0);
}
static int drive(unsigned chunk) {
    unsigned steps=0;int action;
    while((action=ac_action(&f.state))==AC_WRITE || action==AC_READ) {
        assert(++steps<100000);
        if(action==AC_WRITE) {
            const unsigned char *p;uint32_t n;assert(ac_next_write(&f.state,&p,&n)==AC_WRITE);
            if(n==32) {assert(f.command_count<16);f.commands[f.command_count++]=get(p+4);}
            assert(ac_write_result(&f.state,1,n,0)!=AC_ARGUMENT);
        } else {
            if(f.allow_wait && f.offset==f.bytes)break;
            assert(f.offset<f.bytes);uint32_t n=f.bytes-f.offset,used=0;if(n>chunk)n=chunk;
            int result=ac_feed(&f.state,f.wire+f.offset,n,&used,0);assert(result!=AC_ARGUMENT && used && used<=n);f.offset+=used;
        }
    }
    guards();return action;
}
static void run(unsigned sheets,unsigned pages,unsigned extra,unsigned layout,unsigned chunk,unsigned late,int varied) {
    memset(&f,0,sizeof(f));f.late=late;begin(layout,16);make(sheets,pages,extra,layout,varied);assert(drive(chunk)==AC_DONE && f.offset==f.bytes);
    assert(!f.state.ownership && !f.state.job_possible && !f.state.more_pages && f.state.event==8);
    assert(f.seen==sheets*pages && f.saved==f.seen && f.state.completed_pages==f.seen && f.state.delivered_pages==f.saved && f.state.sheets==sheets);
    assert(f.command_count==5 && !memcmp(f.commands,(uint32_t[]){6,0,7,2,1},20));
    for(unsigned i=0;i<f.saved;i++) {
        const struct saved *s=&f.copies[i];const struct ac_page *p=&s->page;unsigned components=layout==AC_GRAY8?1:3;
        assert(p->index==i && p->sheet==i/pages && p->sheet_page==i%pages && p->source_bytes==p->stride*p->rows*components && p->pixel_bytes==p->width*p->rows*components);
        for(unsigned j=0;j<p->source_bytes;j++)assert(s->source[j]==(unsigned char)(varied?i*41+j:j));
        for(unsigned y=0;y<p->rows;y++)for(unsigned x=0;x<p->width;x++)for(unsigned c=0;c<components;c++) {
            unsigned off=y*p->stride*components+(components==1?0:(c==0?1:c==1?2:0)*p->stride)+x;
            assert(s->pixels[(y*p->width+x)*components+c]==s->source[off]);
        }
    }
}
static void out32(uint32_t n) {unsigned char raw[4]={(unsigned char)n,(unsigned char)(n>>8),(unsigned char)(n>>16),(unsigned char)(n>>24)};assert(fwrite(raw,1,4,stdout)==4);}
static void vectors(unsigned sheets,unsigned pages,unsigned extra) {
    run(sheets,pages,extra,AC_GRAY8,13,0,0);out32(f.event_count);for(unsigned i=0;i<f.event_count;i++)out32(f.events[i]);out32(f.saved);
    for(unsigned i=0;i<f.saved;i++) {
        const struct saved *s=&f.copies[i];const struct ac_page *p=&s->page;
        const uint32_t fields[]={p->index,p->sheet,p->sheet_page,p->width,p->rows,p->stride,p->layout,p->dpi,p->source_bytes,p->pixel_bytes};
        for(unsigned j=0;j<10;j++) {out32(fields[j]);}assert(fwrite(s->source,1,p->source_bytes,stdout)==p->source_bytes);assert(fwrite(s->pixels,1,p->pixel_bytes,stdout)==p->pixel_bytes);
    }
}
int main(int argc,char **argv) {
    if(argc==5 && !strcmp(argv[1],"--vectors")) {vectors((unsigned)atoi(argv[2]),(unsigned)atoi(argv[3]),(unsigned)atoi(argv[4]));return 0;}
    assert(argc==1);unsigned flows=0;
    for(unsigned sheets=1;sheets<=4;sheets*=2)for(unsigned pages=1;pages<=3;pages++)for(unsigned extra=0;extra<2;extra++)for(unsigned layout=1;layout<=2;layout++)for(unsigned chunk=0;chunk<3;chunk++)for(unsigned late=0;late<2;late++) {
        run(sheets,pages,extra,layout,((unsigned[]){1,7,65536})[chunk],late,1);flows++;
    }
    assert(flows==216);
    for(unsigned late=0;late<2;late++)for(unsigned stop=1;stop<=2;stop++)for(unsigned reply=0;reply<2;reply++) {
        memset(&f,0,sizeof(f));f.late=late;f.stop_at=1;f.stop_code=stop;f.abort_reply=reply;begin(1,16);make(1,1,0,1,1);
        assert(drive(65536)==(stop==AC_PAGE_CANCEL?AC_CANCELLED:AC_FAILED));
        assert(f.offset==f.bytes && !f.state.ownership && !f.state.job_possible && !f.state.more_pages && f.seen==1 && !f.saved);
        assert(f.state.error==(stop==AC_PAGE_CANCEL?0:AC_ERROR_RECEIVER) && f.commands[f.command_count-2]==3 && f.commands[f.command_count-1]==1);
    }
    memset(&f,0,sizeof(f));f.stop_at=1;f.stop_code=AC_PAGE_ERROR;f.drain=1;begin(1,16);make(1,1,0,1,0);
    assert(drive(65536)==AC_FAILED && f.state.error==AC_ERROR_RECEIVER && f.state.drain_frames==4 && !f.state.ownership && !f.state.job_possible && f.seen==1);
    memset(&f,0,sizeof(f));f.stop_start=2;begin(1,1);make(1,2,0,1,1);assert(drive(65536)==AC_FAILED && f.state.error==AC_ERROR_BUDGET && !f.state.ownership && !f.state.job_possible && f.saved==1);
    memset(&f,0,sizeof(f));begin(1,16);
    /* Counter boundary only: no claim of physically transferring4GiB. */
    f.state.result=AC_READ;f.state.command=AC_NO_COMMAND;f.state.event=1;f.state.ownership=2;f.state.job_possible=1;f.state.wire_bytes=UINT32_MAX-15u;
    append(10,NULL,0);uint32_t used;assert(ac_feed(&f.state,f.wire,32,&used,0)==AC_READ && used==32 && f.state.wire_bytes==UINT64_C(0x100000010));
    f.state.receiver.max_wire_bytes=UINT64_MAX;f.state.wire_bytes=UINT64_MAX-31;
    assert(ac_feed(&f.state,f.wire,32,&used,0)==AC_FAILED && f.state.error==AC_ERROR_BUDGET);
    for(unsigned empty=0;empty<3;empty++) {
        memset(&f,0,sizeof(f));begin(1,16);make(1,1,0,1,0);
        /* Keep the prepared settings ACKs through StartJob, then replace the
         * remainder by an empty job, empty sheet, or empty page. */
        f.bytes=132+32+32+32+132;
        if(empty) {append(10,NULL,0);if(empty==2) {append(11,NULL,0);append(14,NULL,0);}append(13,NULL,0);}
        append(12,NULL,0);append(1,NULL,0);assert(drive(65536)==AC_DONE && !f.state.ownership && !f.state.job_possible);
        assert(f.seen==(unsigned)(empty==2) && f.saved==f.seen && (!f.saved || (!f.copies[0].page.rows && !f.copies[0].page.pixel_bytes)));
    }
    memset(&f,0,sizeof(f));f.stop_at=1;f.stop_code=AC_PAGE_ERROR;f.allow_wait=1;begin(1,16);make(1,1,0,1,0);f.bytes-=64;
    assert(drive(65536)==AC_READ && f.state.command==3 && f.state.delivery_error==AC_ERROR_RECEIVER && f.state.ownership==2 && f.state.job_possible);
    assert(ac_tick(&f.state,ac_deadline(&f.state))==AC_FAILED && f.state.error==AC_ERROR_TIMEOUT && f.state.ownership==2 && f.state.job_possible);
    puts("216 native stream flows and15 failure/counter/empty groups passed; synthetic frames only");return 0;
}
