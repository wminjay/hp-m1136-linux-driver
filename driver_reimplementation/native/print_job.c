/* SPDX-License-Identifier: GPL-2.0-or-later
 * Native C translation of this project's bounded Python JBIG/job profiles.
 * QM, TP and immediate AT logic adapted from Markus Kuhn's JBIG-KIT2.2
 * jbig_ar.c/jbig.c. Modified 2026-11-28; not upstream, not clean-room.
 * No warranty; see ../licenses/JBIG-GPL-2.0.txt. No HP binary is used.
 */
#include "print_job.h"
#include "print_job_tables.h"
#include "print_jbig_internal.h"
static void zero(void *p,uint32_t n) {unsigned char *b=p;for(uint32_t i=0;i<n;i++)b[i]=0;}
static void copy(void *d,const void *s,uint32_t n) {unsigned char *a=d;const unsigned char *b=s;for(uint32_t i=0;i<n;i++)a[i]=b[i];}
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlap(const void *a,uint32_t an,const void *b,uint32_t bn) {
    return an && bn && (uintptr_t)a<(uintptr_t)b+bn && (uintptr_t)b<(uintptr_t)a+an;
}
static void put(unsigned char *p,uint32_t n) {p[0]=(unsigned char)(n>>24);p[1]=(unsigned char)(n>>16);p[2]=(unsigned char)(n>>8);p[3]=(unsigned char)n;}
struct writer {unsigned char *p;uint32_t n,cap;int bad;};
static void byte(struct writer *w,unsigned value) {if(w->n>=w->cap)w->bad=1;else w->p[w->n++]=(unsigned char)value;}
static void bytes(struct writer *w,const unsigned char *p,uint32_t n) {
    if(n>w->cap-w->n) {w->bad=1;return;}copy(w->p+w->n,p,n);w->n+=n;
}
static void repeat(struct writer *w,unsigned v,uint32_t n) {
    if(n>w->cap-w->n) {w->bad=1;return;}while(n--)byte(w,v);
}
static void escaped(struct writer *w,unsigned v) {byte(w,v);if(v==255)byte(w,0);}
struct qm {
    struct writer out;
    unsigned char *states;
    uint32_t a,ct,ff;
    uint64_t c;
    int pending;
};
static void symbol(struct qm *q,unsigned context,unsigned bit) {
    unsigned state=q->states[context],index=state&127;
    uint32_t size=pj_lsz[index];q->a-=size;
    if(((bit<<7)^state)&128) {
        if(q->a>=size) {q->c+=q->a;q->a=size;}
        q->states[context]=(unsigned char)((state&128)^pj_nlps[index]);
    } else {
        if(q->a>=0x8000)return;
        if(q->a<size) {q->c+=q->a;q->a=size;}
        q->states[context]=(unsigned char)((state&128)|pj_nmps[index]);
    }
    do {
        q->a<<=1;q->c<<=1;q->ct--;
        if(!q->ct) {
            uint32_t value=(uint32_t)(q->c>>19);
            if(value>255) {
                if(q->pending>=0)escaped(&q->out,(unsigned)q->pending+1);
                repeat(&q->out,0,q->ff);q->ff=0;q->pending=(int)(value&255);
            } else if(value==255)q->ff++;
            else {
                if(q->pending>=0)byte(&q->out,(unsigned)q->pending);
                while(q->ff) {escaped(&q->out,255);q->ff--;}
                q->pending=(int)value;
            }
            q->c&=0x7ffff;q->ct=8;
        }
    }while(q->a<0x8000);
}
static void finish(struct qm *q) {
    uint64_t rounded=(q->a-1+q->c)&UINT64_C(0xffff0000);
    q->c=(rounded<q->c?rounded+0x8000:rounded)<<q->ct;
    if(q->c&0xf8000000) {
        if(q->pending>=0)escaped(&q->out,(unsigned)q->pending+1);
        if(q->c&0x7fff800)repeat(&q->out,0,q->ff);
    } else {
        if(q->pending>=0)byte(&q->out,(unsigned)q->pending);
        while(q->ff) {escaped(&q->out,255);q->ff--;}
    }
    if(q->c&0x7fff800) {
        escaped(&q->out,(unsigned)(q->c>>19)&255);
        if(q->c&0x7f800)escaped(&q->out,(unsigned)(q->c>>11)&255);
    }
    while(q->out.n && !q->out.p[q->out.n-1])q->out.n--;
    if(q->out.n && q->out.p[q->out.n-1]==255)byte(&q->out,0);
    byte(&q->out,255);byte(&q->out,2);
}
static int choose(const uint32_t *counts,uint32_t total,unsigned current) {
    unsigned best=0;uint32_t high=0,low=total;
    for(unsigned t=5;t<=16;t++) {
        if(counts[t]>high)high=counts[t];
        if(counts[t]<low)low=counts[t];
        if(counts[t]>counts[best])best=t;
    }
    /* Signed comparisons preserve Python's negative-gain rejection. */
    int64_t missed=total-high,gain=(int64_t)high-counts[current];
    int64_t opposite=(int64_t)high-(total-counts[current]);
    uint32_t max=counts[0]>high?counts[0]:high,min=counts[0]<low?counts[0]:low;
    return missed<(total>>3) && gain>missed && gain>(total>>4) && opposite>missed &&
        opposite>(total>>4) && high-low>(total>>2) && (current || max-min>(total>>3))?(int)best:-1;
}
static uint32_t bitmap_valid(const struct pj_bitmap *b) {
    if(!b || !b->width || b->width>65535 || !b->height || b->height>65535 ||
       !b->stripe_height || b->stripe_height>65535 || b->codec>PJ_TWO_LINE_AT16)return PJ_ARGUMENT;
    uint32_t stride=(b->width+7)/8;
    if((uint64_t)b->width*b->height>PJ_MAX_PIXELS || b->bytes>8u*1024*1024)return PJ_LIMIT;
    if(b->bytes!=stride*b->height || !range(b->data,b->bytes))return PJ_ARGUMENT;
    if(b->width&7)for(uint32_t y=0;y<b->height;y++)
        if(b->data[(y+1)*stride-1]&((1u<<(8-b->width%8))-1))return PJ_ARGUMENT;
    return 0;
}
uint32_t pj_encode_stripe(const struct pj_bitmap *b,const unsigned char *data,uint32_t first,uint32_t rows,
    struct pj_codec_state *s,uint32_t adaptive,unsigned char *output,uint32_t cap,uint32_t *size) {
    uint32_t stride=(b->width+7)/8;unsigned ltp_old=s->ltp,tx=s->tx;
    struct qm q={{output,0,cap,0},s->states,0x10000,11,0,0,-1};
    uint32_t end=first+rows;
    uint32_t counts[17]={0},total=0,marker_row=0;unsigned decided=0,marker=0;
    for(uint32_t y=first;y<end;y++) {
        if(adaptive && !decided && total>2048) {
            int next=choose(counts,total,tx);decided=1;
            if(next>=0) {
                tx=(unsigned)next;marker=1;marker_row=y-first;
                if(q.out.cap<8)return PJ_LIMIT;
                q.out.cap-=8;if(q.out.n>q.out.cap)return PJ_LIMIT;
            }
        }
        const unsigned char *row=data+(y-first)*stride,*previous=y?row-stride:NULL;
        unsigned typical=s->typical;
        if(typical)for(uint32_t i=0;i<stride;i++)if(row[i]!=(previous?previous[i]:0)) {typical=0;break;}
        if(s->typical) {symbol(&q,s->two_line?0x195:0xe5,typical==ltp_old);ltp_old=typical;}
        if(!typical) {
            uint32_t left=0,above=previous?(uint32_t)previous[0]<<8:0;
            uint32_t older=y>1?(uint32_t)row[-2*(ptrdiff_t)stride]<<8:0;
            for(uint32_t bx=0;bx<stride;bx++) {
                left|=row[bx];
                if(bx+1<stride) {
                    if(previous)above|=previous[bx+1];
                    if(y>1)older|=row[(ptrdiff_t)bx-2*(ptrdiff_t)stride+1];
                }
                unsigned bits=b->width-bx*8;if(bits>8)bits=8;
                for(unsigned bit=0;bit<bits;bit++) {
                    uint32_t x=bx*8+bit;unsigned context;
                    left<<=1;
                    above=(above<<1)&(s->two_line?0xfffff:0x7ffff);older=(older<<1)&0x3ffff;
                    if(!s->two_line)context=((older>>8)&0x380)|
                        (tx?((above>>12)&0x78)|((left>>(6+tx))&4):(above>>12)&0x7c)|((left>>9)&3);
                    else context=(tx?((above>>10)&0x3e0)|((left>>(4+tx))&0x10):(above>>10)&0x3f0)|((left>>9)&15);
                    unsigned value=(left>>8)&1;symbol(&q,context,value);
                    if(adaptive && !decided && y+1<end && x>=16 && x<b->width-2) {
                        counts[0]+=((above>>14)&1)==value;
                        for(unsigned t=5;t<=16;t++)counts[t]+=((left>>(8+t))&1)==value;
                        total++;
                    }
                }
                if(q.out.bad)return PJ_LIMIT;
            }
        }
        if(q.out.bad)return PJ_LIMIT;
    }
    finish(&q);if(q.out.bad)return PJ_LIMIT;
    if(marker) {
        for(uint32_t i=q.out.n;i;i--)output[i-1+8]=output[i-1];
        output[0]=255;output[1]=6;put(output+2,marker_row);output[6]=(unsigned char)tx;output[7]=0;
    }
    s->ltp=ltp_old;s->tx=tx;*size=q.out.n+(marker?8:0);return 0;
}
static uint32_t encode(const struct pj_bitmap *b,unsigned char *output,uint32_t cap,uint32_t *size) {
    if(cap<22)return PJ_LIMIT;
    zero(output,20);output[2]=1;put(output+4,b->width);put(output+8,b->height);put(output+12,b->stripe_height);
    if(b->codec) {output[16]=(unsigned char)(b->codec==2?16:0);output[18]=3;output[19]=0x5c;}
    uint32_t used=20,stride=(b->width+7)/8;struct pj_codec_state state;zero(&state,sizeof(state));
    state.two_line=state.typical=b->codec!=0;
    for(uint32_t first=0;first<b->height;first+=b->stripe_height) {
        uint32_t rows=b->height-first;if(rows>b->stripe_height)rows=b->stripe_height;
        uint32_t n=0,rc=pj_encode_stripe(b,b->data+first*stride,first,rows,&state,b->codec==2,output+used,cap-used,&n);
        if(rc)return rc;
        used+=n;
    }
    *size=used;return 0;
}
uint32_t pj_workspace(uint32_t capacity,uint32_t job,uint32_t *needed) {
    if(!needed || !capacity || capacity>PJ_MAX_OUTPUT || job>1)return PJ_ARGUMENT;
    *needed=capacity*(job?2:1);return 0;
}
static uint32_t storage(const void *descriptor,uint32_t descriptor_bytes,unsigned char *out,uint32_t cap,
    uint32_t *used,void *work,uint32_t wn,uint32_t needed) {
    if(!range(used,4) || !range(descriptor,descriptor_bytes) || !range(out,cap) || !range(work,needed) ||
        overlap(used,4,descriptor,descriptor_bytes) || overlap(used,4,out,cap) || overlap(used,4,work,needed) ||
        overlap(out,cap,descriptor,descriptor_bytes) || overlap(work,needed,descriptor,descriptor_bytes) ||
        overlap(out,cap,work,needed))return PJ_ARGUMENT;
    return wn<needed?PJ_WORKSPACE:0;
}
uint32_t pj_jbig_encode(const struct pj_bitmap *b,unsigned char *out,uint32_t cap,uint32_t *used,void *work,uint32_t wn) {
    uint32_t needed,cc=pj_workspace(cap,0,&needed);if(cc)return cc;
    cc=storage(b,sizeof(*b),out,cap,used,work,wn,needed);if(cc==PJ_ARGUMENT)return cc;
    if(!range(b->data,b->bytes))return PJ_ARGUMENT;
    if(overlap(b->data,b->bytes,out,cap) || overlap(b->data,b->bytes,work,needed) || overlap(b->data,b->bytes,used,4))return PJ_ARGUMENT;
    *used=0;if(cc)return cc;
    cc=bitmap_valid(b);if(cc)return cc;
    uint32_t n=0;cc=encode(b,work,cap,&n);if(cc)return cc;
    copy(out,work,n);*used=n;return 0;
}
static void chunk(struct writer *w,uint32_t kind,const uint32_t *pairs,uint32_t count,const unsigned char *data,uint32_t n) {
    unsigned char header[16];put(header,16+12*count+n);put(header+4,kind);put(header+8,count);
    header[12]=(unsigned char)((12*count)>>8);header[13]=(unsigned char)(12*count);header[14]=header[15]=0x5a;bytes(w,header,16);
    for(uint32_t i=0;i<count;i++) {unsigned char item[12];put(item,12);item[4]=(unsigned char)(pairs[2*i]>>8);item[5]=(unsigned char)pairs[2*i];item[6]=1;item[7]=0;put(item+8,pairs[2*i+1]);bytes(w,item,12);}
    bytes(w,data,n);
}
static uint32_t page_valid(const struct pj_page *p) {
    uint32_t rc=bitmap_valid(&p->bitmap);if(rc)return rc;
    if(!p->width || p->width>65535 || ((p->width+31)/32)*32!=p->bitmap.width ||
        !p->resolution_x || p->resolution_x>65535 || !p->resolution_y || p->resolution_y>65535 || p->toner_save>1)
        return PJ_ARGUMENT;
    return PJ_OK;
}

uint32_t pj_stage_begin(unsigned char *work,uint32_t cap,uint32_t *position) {
    static const unsigned char prologue[]="\033E\033%-12345X@PJL ENTER LANGUAGE=ZJS\nJZJZ";
    struct writer w={work,0,cap,0};
    bytes(&w,prologue,sizeof(prologue)-1);
    const uint32_t start[]={1,0,0,0,2,1};
    chunk(&w,0,start,3,NULL,0);
    if(w.bad)return PJ_LIMIT;
    *position=w.n;
    return PJ_OK;
}

uint32_t pj_stage_page(unsigned char *work,uint32_t cap,uint32_t *position,const struct pj_page *p,uint32_t copies,
                       uint32_t ret_enabled) {
    uint32_t rc=page_valid(p);if(rc)return rc;
    const uint32_t attrs[]={4,copies,6,p->media,3,p->paper,5,p->source,7,1,8,p->resolution_x,9,p->resolution_y,
        12,p->bitmap.width,13,p->bitmap.height,16,1,17,p->bitmap.width,18,p->bitmap.height,
        ret_enabled?22:23,ret_enabled?1:p->toner_save,23,p->toner_save};
    uint32_t attr_count=ret_enabled?14:13;
    /* Start page, BIH, final HID header, end plane and end page. */
    uint32_t fixed=16+12*attr_count+36+16+16+16;
    if(cap-*position<fixed+32)return PJ_LIMIT;
    uint32_t remaining=cap-*position-16;
    uint32_t budget=remaining-(fixed-20);if(budget>PJ_MAX_OUTPUT-4096)budget=PJ_MAX_OUTPUT-4096;
    unsigned char *encoded=work+cap;
    uint32_t n=0;rc=encode(&p->bitmap,encoded,budget,&n);if(rc)return rc;
    uint32_t body=n-20,full=body/65536,padding=(16-body%16)%16;
    if(fixed+full*16+body+padding>remaining)return PJ_LIMIT;
    struct writer w={work,*position,cap,0};
    chunk(&w,2,attrs,attr_count,NULL,0);chunk(&w,4,NULL,0,encoded,20);
    for(uint32_t j=0;j<full;j++)chunk(&w,5,NULL,0,encoded+20+j*65536,65536);
    uint32_t last=body-full*65536;unsigned char pad[16]={0};
    /* Final HID exists even when the compressed body is an exact64KiB multiple. */
    unsigned char header[16];put(header,16+last+padding);put(header+4,5);put(header+8,0);header[12]=header[13]=0;header[14]=header[15]=0x5a;
    bytes(&w,header,16);bytes(&w,encoded+20+full*65536,last);bytes(&w,pad,padding);
    chunk(&w,6,NULL,0,NULL,0);chunk(&w,3,NULL,0,NULL,0);
    if(w.bad)return PJ_LIMIT;
    *position=w.n;
    return PJ_OK;
}

uint32_t pj_stage_end(unsigned char *work,uint32_t cap,uint32_t *position,
                      uint32_t pages_start,uint32_t sets) {
    struct writer w={work,*position,cap,0};
    if(sets>1) {
        if(pages_start>=*position||*position>cap||cap-*position<16)return PJ_LIMIT;
        uint32_t span=*position-pages_start;
        if(sets-1>(cap-*position-16)/span)return PJ_LIMIT;
        for(uint32_t i=1;i<sets;i++)bytes(&w,work+pages_start,span);
    }
    chunk(&w,1,NULL,0,NULL,0);
    if(w.bad)return PJ_LIMIT;
    *position=w.n;
    return PJ_OK;
}

uint32_t pj_build_job(const struct pj_page *pages,uint32_t count,uint32_t copies,unsigned char *out,uint32_t cap,
    uint32_t *used,void *work,uint32_t wn) {
    uint32_t needed,cc=pj_workspace(cap,1,&needed);if(cc)return cc;
    if(!count || count>PJ_MAX_PAGES || !copies || copies>0x7fffffff)return PJ_ARGUMENT;
    cc=storage(pages,count*sizeof(*pages),out,cap,used,work,wn,needed);if(cc==PJ_ARGUMENT)return cc;
    uint32_t storage_result=cc;
    uint64_t pixels=0,raw=0;
    for(uint32_t i=0;i<count;i++) {
        const struct pj_page *p=&pages[i];if(!range(p->bitmap.data,p->bitmap.bytes))return PJ_ARGUMENT;
        if(overlap(p->bitmap.data,p->bitmap.bytes,out,cap) || overlap(p->bitmap.data,p->bitmap.bytes,work,needed) ||
            overlap(p->bitmap.data,p->bitmap.bytes,used,4))return PJ_ARGUMENT;
    }
    *used=0;if(storage_result)return storage_result;
    for(uint32_t i=0;i<count;i++) {
        const struct pj_page *p=&pages[i];cc=page_valid(p);if(cc)return cc;
        pixels+=(uint64_t)p->bitmap.width*p->bitmap.height;raw+=p->bitmap.bytes;
    }
    if(pixels>PJ_MAX_PIXELS || raw>8u*1024*1024)return PJ_LIMIT;
    uint32_t position=0;
    cc=pj_stage_begin(work,cap,&position);if(cc)return cc;
    if(cap-position<284*count+16)return PJ_LIMIT;
    for(uint32_t i=0;i<count;i++) {
        cc=pj_stage_page(work,cap,&position,&pages[i],copies,1);if(cc)return cc;
    }
    cc=pj_stage_end(work,cap,&position,0,1);if(cc)return cc;
    copy(out,work,position);*used=position;return PJ_OK;
}
