/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scanner_acquire.h"
#include <stddef.h>
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static void copy(void *d,const void *s,size_t n) {unsigned char *a=d;const unsigned char *b=s;for(size_t i=0;i<n;i++)a[i]=b[i];}
static uint32_t word(const unsigned char *p) {return (uint32_t)p[0]<<24|(uint32_t)p[1]<<16|(uint32_t)p[2]<<8|p[3];}
static void put(unsigned char *p,uint32_t v) {p[0]=(unsigned char)(v>>24);p[1]=(unsigned char)(v>>16);p[2]=(unsigned char)(v>>8);p[3]=(unsigned char)v;}
static int failed(struct ac_state *s,uint32_t error) {if(s->result!=AC_FAILED)s->error=error;s->result=AC_FAILED;return AC_FAILED;}
int ac_action(const struct ac_state *s) {return s?(int)s->result:AC_ARGUMENT;}
uint64_t ac_deadline(const struct ac_state *s) {
    uint64_t d=s->finish_at;
    if(s->command!=AC_NO_COMMAND && s->command_at<d)d=s->command_at;
    if(s->idle_at && s->idle_at<d)d=s->idle_at;
    return d;
}
static int clock_set(struct ac_state *s,uint64_t now) {
    if(now<s->now)return failed(s,AC_ERROR_CLOCK);
    s->now=now;return 0;
}
static int expired(struct ac_state *s) {return s->now>=ac_deadline(s)?failed(s,AC_ERROR_TIMEOUT):0;}
static int offer(struct ac_state *s,uint32_t op) {
    if(op>7 || (s->issued&(1u<<op)))return failed(s,AC_ERROR_SEQUENCE);
    s->issued|=1u<<op;s->command=op;s->tx_part=0;s->idle_at=0;
    s->command_at=s->now+s->config.command_ms;
    zero(s->command_header,32);put(s->command_header,AC_MAGIC);put(s->command_header+4,op);
    put(s->command_header+20,op==7?100:0);s->result=AC_WRITE;return AC_WRITE;
}
static int release_scan(struct ac_state *s) {
    if(s->ownership!=2 || s->job_possible)return failed(s,AC_ERROR_SEQUENCE);
    return offer(s,1);
}
int ac_begin(struct ac_state *s,const struct ac_config *c,const struct ac_storage *b,uint64_t now) {
    if(!s || !c || !b || !b->frame || !b->source || !b->pixels || b->frame_capacity<100 ||
       b->frame_capacity>16u*1024*1024 || !b->source_capacity || b->source_capacity>64u*1024*1024 ||
       !b->pixel_capacity || b->pixel_capacity>64u*1024*1024 || !c->dpi || c->dpi>32767 ||
       (c->layout!=AC_GRAY8 && c->layout!=AC_BRG8) || c->top>=c->bottom || c->left>=c->right ||
       c->bottom>1169 || c->right>850 || c->expected_width>16384 || c->expected_rows>10000 ||
       !c->command_ms || c->command_ms>3600000 || !c->idle_ms || c->idle_ms>3600000 ||
       !c->total_ms || c->total_ms>3600000 || now>UINT64_MAX-c->total_ms-c->command_ms-c->idle_ms)return AC_ARGUMENT;
    zero(s,sizeof(*s));s->config=*c;s->storage=*b;s->now=now;s->finish_at=now+c->total_ms;
    s->command=AC_NO_COMMAND;return offer(s,6);
}
int ac_begin_stream(struct ac_state *s,const struct ac_config *c,const struct ac_storage *b,const struct ac_receiver *r,uint64_t now) {
    if(!r || !r->page || !r->max_pages || r->max_pages>65535 || !r->max_frames || r->max_wire_bytes<32)return AC_ARGUMENT;
    struct ac_receiver receiver;copy(&receiver,r,sizeof(receiver));
    int result=ac_begin(s,c,b,now);if(result!=AC_WRITE)return result;
    copy(&s->receiver,&receiver,sizeof(receiver));return result;
}
static void notify(struct ac_state *s,uint32_t op) {
    if(s->receiver.event) {s->callback_busy=1;s->receiver.event(s->receiver.context,op,s->event);s->callback_busy=0;}
}
static int decline_page(struct ac_state *s,uint32_t error) {
    s->delivery_error=error;s->cancel=1;
    return s->command==AC_NO_COMMAND?offer(s,3):(int)s->result;
}
static int new_page(struct ac_state *s) {
    if(s->event==3 || s->event==4)s->event=5;
    else if(s->event==5 || s->event==6)s->event=6;
    else return failed(s,AC_ERROR_SEQUENCE);
    s->more_pages=1;notify(s,24);return AC_READ;
}
int ac_next_write(struct ac_state *s,const unsigned char **data,uint32_t *size) {
    if(!s || s->callback_busy || !data || !size || s->result!=AC_WRITE || s->command==AC_NO_COMMAND || s->tx_part>1)return AC_ARGUMENT;
    *data=s->tx_part?s->settings:s->command_header;*size=s->tx_part?100:32;return AC_WRITE;
}
int ac_write_result(struct ac_state *s,int known,uint32_t count,uint64_t now) {
    if(!s || s->callback_busy || s->result!=AC_WRITE)return AC_ARGUMENT;
    uint32_t required=s->tx_part?100:32;
    s->last_write_known=known!=0;s->last_write_actual=count;s->last_write_requested=required;
    if(s->command==0)s->ownership=1;
    if(s->command==2)s->job_possible=1;
    if(clock_set(s,now))return AC_FAILED;
    if(!known || count!=required)return failed(s,AC_ERROR_IO);
    if(expired(s))return AC_FAILED;
    if(s->command==7 && s->tx_part==0) {s->tx_part=1;return AC_WRITE;}
    s->tx_part=2;s->result=AC_READ;return AC_READ;
}
static int selected(const struct ac_state *s,const unsigned char *settings) {
    if(word(settings+12)!=s->config.dpi || word(settings+60)!=(s->config.layout==AC_GRAY8?6u:10u) ||
       word(settings+96)!=(s->config.layout==AC_GRAY8?0u:1u) || ((word(settings+56)>>8)&255))return 0;
    const uint32_t rect[4]={s->config.top,s->config.left,s->config.bottom,s->config.right};
    for(unsigned i=0;i<4;i++)if(word(settings+64+4*i)!=rect[i])return 0;
    return 1;
}
static int prepare_settings(struct ac_state *s,const unsigned char *p) {
    if(((word(p+56)>>8)&255) || word(p+80)>s->config.top || word(p+84)>s->config.left ||
       word(p+88)<s->config.bottom || word(p+92)<s->config.right)return failed(s,AC_ERROR_SETTINGS);
    copy(s->template_bytes,p,100);copy(s->settings,p,100);
    put(s->settings+12,s->config.dpi);put(s->settings+60,s->config.layout==AC_GRAY8?6:10);
    put(s->settings+64,s->config.top);put(s->settings+68,s->config.left);
    put(s->settings+72,s->config.bottom);put(s->settings+76,s->config.right);
    put(s->settings+96,s->config.layout==AC_GRAY8?0:1);return 0;
}
static int image(struct ac_state *s) {
    const unsigned char *p=s->storage.frame;uint32_t size=s->payload_size;
    if(size<24)return failed(s,AC_ERROR_IMAGE);
    uint32_t format=word(p),width=word(p+16),stride=word(p+20),components=s->config.layout==AC_GRAY8?1:3;
    if(format!=(s->config.layout==AC_GRAY8?6u:10u) || word(p+12)!=1 || !width || width>16384/components ||
       stride<width || stride>16384 || (s->config.expected_width && s->config.expected_width!=width))return failed(s,AC_ERROR_IMAGE);
    if(s->width && (s->width!=width || s->stride!=stride))return failed(s,AC_ERROR_IMAGE);
    s->width=width;s->stride=stride;
    uint32_t body=size-24,row_bytes=stride*components,pixel_row=width*components;
    if(body>s->storage.source_capacity-s->source_bytes)return failed(s,AC_ERROR_BUDGET);
    copy(s->storage.source+s->source_bytes,p+24,body);s->source_bytes+=body;
    while(s->source_bytes-s->source_used>=row_bytes) {
        if(s->rows>=10000 || (s->config.expected_rows && s->rows>=s->config.expected_rows))return failed(s,AC_ERROR_ROWS);
        if(pixel_row>s->storage.pixel_capacity-s->pixel_bytes)return failed(s,AC_ERROR_BUDGET);
        const unsigned char *src=s->storage.source+s->source_used;unsigned char *out=s->storage.pixels+s->pixel_bytes;
        if(components==1)copy(out,src,width);
        else for(uint32_t x=0;x<width;x++) {out[3*x]=src[stride+x];out[3*x+1]=src[2*stride+x];out[3*x+2]=src[x];}
        s->pixel_bytes+=pixel_row;s->source_used+=row_bytes;s->rows++;
    }
    return 0;
}
static int receive_frame(struct ac_state *s) {
    uint32_t op=word(s->header+4),status=word(s->header+16),size=s->payload_size;
    s->operation=op;s->status=status;
    int ack=s->command!=AC_NO_COMMAND && s->tx_part==2 && op==s->command;
    /* Late, settled acknowledgements establish facts before deadline checks. */
    if(ack && !status && !size) {
        if(op==0)s->ownership=2;
        if(op==1)s->ownership=0;
        if(op==3) {s->job_possible=0;s->more_pages=0;}
    }
    if(expired(s))return AC_FAILED;
    uint32_t frame_limit=s->receiver.page?s->receiver.max_frames:10000;
    uint64_t wire_limit=s->receiver.page?s->receiver.max_wire_bytes:64u*1024*1024;
    if(s->frames>=frame_limit || s->wire_bytes>wire_limit-32 || size>wire_limit-32-s->wire_bytes)return failed(s,AC_ERROR_BUDGET);
    s->frames++;s->wire_bytes+=32+size;
    if(status)return failed(s,AC_ERROR_STATUS);
    if(ack) {
        if((op==6 && size!=100) || (op!=6 && size))return failed(s,AC_ERROR_SEQUENCE);
        s->command=AC_NO_COMMAND;
        if(op==6) {
            if(prepare_settings(s,s->storage.frame))return AC_FAILED;
            if(s->cancel) {s->result=AC_CANCELLED;return AC_CANCELLED;}
            return offer(s,0);
        }
        if(op==0 || op==7) return s->cancel?release_scan(s):offer(s,op==0?7:2);
        if(op==2) {
            if(s->event==8 || s->aborted)return release_scan(s);
            if(s->cancel)return offer(s,3);
            s->idle_at=s->now+s->config.idle_ms;s->result=AC_READ;return AC_READ;
        }
        if(op==3)return release_scan(s);
        if(op==1) {
            if(s->delivery_error)return failed(s,s->delivery_error);
            if(s->cancel) {s->result=AC_CANCELLED;return AC_CANCELLED;}
            if(s->aborted) {s->result=AC_ABORTED;s->error=AC_ERROR_ABORT;return AC_ABORTED;}
            if((!s->receiver.page && !s->page_complete) || s->event!=8 || s->job_possible)return failed(s,AC_ERROR_SEQUENCE);
            s->result=AC_DONE;return AC_DONE;
        }
        return failed(s,AC_ERROR_SEQUENCE);
    }
    if(s->command!=AC_NO_COMMAND && s->command!=2 && s->command!=3)return failed(s,AC_ERROR_SEQUENCE);
    if(s->command==AC_NO_COMMAND && s->result!=AC_READ)return failed(s,AC_ERROR_SEQUENCE);
    if(s->aborted)return failed(s,AC_ERROR_SEQUENCE);
    if(op==4) {
        if(size)return failed(s,AC_ERROR_SEQUENCE);
        s->job_possible=0;s->aborted=1;s->more_pages=0;
        /* The recorded native cancel loop accepts operation 3 OR 4 as its
         * terminal reply. ABORT settles CANCEL, but not a START reply. */
        if(s->command==3) {s->command=AC_NO_COMMAND;return release_scan(s);}
        if(s->command==AC_NO_COMMAND)return release_scan(s);
        return AC_READ;
    }
    if(op!=5 && op!=9 && op!=10 && op!=11 && op!=12 && op!=13 && op!=14 && op!=24)return failed(s,AC_ERROR_SEQUENCE);
    if((op==9 && size!=100) || (op==5 && size<24) || (op!=9 && op!=5 && size))return failed(s,AC_ERROR_SEQUENCE);
    if(s->cancel) {
        if(s->drain_frames>=64 || size>8u*1024*1024-s->drain_bytes)return failed(s,AC_ERROR_BUDGET);
        s->drain_frames++;s->drain_bytes+=size;
        if(op==12) {s->event=8;s->job_possible=0;s->more_pages=0;}
        return AC_READ;
    }
    switch(op) {
    case 9:
        if(s->event!=0)return failed(s,AC_ERROR_SEQUENCE);
        if(!selected(s,s->storage.frame))return failed(s,AC_ERROR_SETTINGS);
        copy(s->reported,s->storage.frame,100);s->event=1;s->more_pages=0;notify(s,9);break;
    case 10:
        if(s->event!=1 && s->event!=6)return failed(s,AC_ERROR_SEQUENCE);
        s->sheets++;s->sheet_pages=0;s->event=2;notify(s,10);break;
    case 11:
        if(s->event!=2 && s->event!=5)return failed(s,AC_ERROR_SEQUENCE);
        if(s->completed_pages>=(s->receiver.page?s->receiver.max_pages:1))return decline_page(s,AC_ERROR_BUDGET);
        s->source_bytes=s->source_used=s->pixel_bytes=s->width=s->stride=s->rows=s->page_complete=0;
        s->event=3;notify(s,11);break;
    case 5:
        if(s->event!=3 && s->event!=4)return failed(s,AC_ERROR_SEQUENCE);
        if(image(s))return AC_FAILED;
        s->event=4;break;
    case 14: {
        if(s->event!=3 && s->event!=4)return failed(s,AC_ERROR_SEQUENCE);
        if((!s->receiver.page && !s->rows) || s->source_bytes!=s->source_used ||
           (s->config.expected_width && s->width!=s->config.expected_width) ||
           (s->config.expected_rows && s->rows!=s->config.expected_rows))return failed(s,AC_ERROR_ROWS);
        s->page_complete=1;s->event=5;s->completed_pages++;s->sheet_pages++;notify(s,14);
        if(s->receiver.page) {
            struct ac_page page;page.source=s->storage.source;page.pixels=s->storage.pixels;
            page.source_bytes=s->source_bytes;page.pixel_bytes=s->pixel_bytes;page.width=s->width;page.rows=s->rows;
            page.stride=s->stride;page.layout=s->config.layout;page.dpi=s->config.dpi;
            page.index=s->completed_pages-1;page.sheet=s->sheets-1;page.sheet_page=s->sheet_pages-1;
            s->callback_busy=1;int result=s->receiver.page(s->receiver.context,&page);s->callback_busy=0;
            if(result)return decline_page(s,result==AC_PAGE_CANCEL?0:AC_ERROR_RECEIVER);
        }
        s->delivered_pages++;break;
    }
    case 13:
        if(s->event!=2 && s->event!=5)return failed(s,AC_ERROR_SEQUENCE);
        s->event=6;notify(s,13);if(new_page(s)==AC_FAILED)return AC_FAILED;break;
    case 24:if(new_page(s)==AC_FAILED)return AC_FAILED;break;
    case 12:
        if(s->event!=1 && s->event!=6)return failed(s,AC_ERROR_SEQUENCE);
        s->event=8;s->more_pages=0;s->job_possible=0;notify(s,12);break;
    }
    if(op==12) {
        s->job_possible=0;
        if(s->command==AC_NO_COMMAND)return release_scan(s);
    } else if(s->command==AC_NO_COMMAND)s->idle_at=s->now+s->config.idle_ms;
    return AC_READ;
}
int ac_feed(struct ac_state *s,const unsigned char *data,uint32_t size,uint32_t *consumed,uint64_t now) {
    if(!s || s->callback_busy || !consumed || (!data && size) || size>65536 || s->result!=AC_READ)return AC_ARGUMENT;
    *consumed=0;if(clock_set(s,now))return AC_FAILED;
    while(*consumed<size) {
        if(s->header_bytes<32) {
            uint32_t n=32-s->header_bytes;if(n>size-*consumed)n=size-*consumed;
            copy(s->header+s->header_bytes,data+*consumed,n);s->header_bytes+=n;*consumed+=n;
            if(s->header_bytes<32)break;
            if(word(s->header)!=AC_MAGIC)return failed(s,AC_ERROR_HEADER);
            s->payload_size=word(s->header+20);
            if(s->payload_size>s->storage.frame_capacity)return failed(s,AC_ERROR_BUDGET);
        }
        uint32_t n=s->payload_size-s->payload_bytes;if(n>size-*consumed)n=size-*consumed;
        copy(s->storage.frame+s->payload_bytes,data+*consumed,n);s->payload_bytes+=n;*consumed+=n;
        if(s->payload_bytes<s->payload_size)break;
        int result=receive_frame(s);s->header_bytes=s->payload_bytes=s->payload_size=0;
        if(result==AC_FAILED || s->result!=AC_READ)return (int)s->result;
    }
    if(expired(s))return AC_FAILED;
    return (int)s->result;
}
int ac_tick(struct ac_state *s,uint64_t now) {
    if(!s || s->callback_busy || (s->result!=AC_WRITE && s->result!=AC_READ))return AC_ARGUMENT;
    if(clock_set(s,now) || expired(s))return AC_FAILED;
    return (int)s->result;
}
int ac_transport_failed(struct ac_state *s,uint64_t now) {
    if(!s || s->callback_busy || (s->result!=AC_WRITE && s->result!=AC_READ))return AC_ARGUMENT;
    if(clock_set(s,now))return AC_FAILED;
    return failed(s,AC_ERROR_IO);
}
int ac_cancel(struct ac_state *s,uint64_t now) {
    if(!s || s->callback_busy || (s->result!=AC_WRITE && s->result!=AC_READ))return AC_ARGUMENT;
    if(clock_set(s,now) || expired(s))return AC_FAILED;
    if(s->cancel || s->command==1 || s->event==8 || s->aborted)return (int)s->result;
    s->cancel=1;
    if(s->result==AC_WRITE && s->tx_part==0) {
        s->command=AC_NO_COMMAND;
        if(!s->ownership) {s->result=AC_CANCELLED;return AC_CANCELLED;}
        return release_scan(s);
    }
    if(s->command==AC_NO_COMMAND)return offer(s,3);
    return (int)s->result;
}
