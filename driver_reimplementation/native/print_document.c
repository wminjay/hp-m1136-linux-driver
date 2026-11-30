/* SPDX-License-Identifier: GPL-2.0-or-later
 * Independent SD ZIMF document/raster record implementation. No HP code linked.
 */
#include "print_ddi_internal.h"
struct pd_document {
    struct pd_services services;
    void *printer;
    const struct pd_surface *abort_surface;
    unsigned char *dm,*pending,*pairs;
    uint32_t dm_bytes,pending_bytes,dm_tag_offset,pair_capacity,completed;
    uint32_t offset,previous,headers[16],page_start,page,failed,monochrome;
};
static void zero(void *p,uint32_t n) {unsigned char *b=p;for(uint32_t i=0;i<n;i++)b[i]=0;}
static void copy(void *d,const void *s,uint32_t n) {unsigned char *a=d;const unsigned char *b=s;for(uint32_t i=0;i<n;i++)a[i]=b[i];}
static void put(unsigned char *p,uint32_t n) {for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(n>>(i*8));}
static uint32_t get(const unsigned char *p,uint32_t n) {uint32_t v=0;for(uint32_t i=0;i<n;i++)v|=(uint32_t)p[i]<<(i*8);return v;}
static uint32_t error(struct pd_document *d,uint32_t value) {
    if(d->services.set_error)d->services.set_error(d->services.context,value);
    return 0;
}
static void release(struct pd_document *d,void *p) {if(p)d->services.release(d->services.context,p);}
static void *allocate(struct pd_document *d,uint32_t n) {
    void *p=d->services.allocate(d->services.context,n);if(!p)error(d,8);return p;
}
/* All users of this internal serializer have IDs <512, types <4, units1/2/4.
   Large payloads use the original extended 12-byte header. */
static uint32_t tag_size(uint32_t unit,const void *data,uint32_t n) {
    return n==unit&&get(data,unit)<=65535?4:n<65536?4+n:12+n;
}
static uint32_t tag(unsigned char *p,uint32_t id,uint32_t type,uint32_t unit,const void *data,uint32_t n) {
    uint32_t size=tag_size(unit,data,n),value=n==unit?get(data,unit):0;
    if(n<65536) {
        uint32_t word=0x80000000u|id<<16|type<<25|(unit==4?2u:unit==2?1u:0u)<<27;
        if(size==4)put(p,word|0x40000000u|value);
        else {put(p,word|(n>unit?0x20000000u:0)|n);copy(p+4,data,n);}
    } else {
        zero(p,12);p[0]=3;p[1]=(unsigned char)unit;p[2]=(unsigned char)type;put(p+4,n);put(p+8,id);copy(p+12,data,n);
    }
    return size;
}
static uint32_t scalar(unsigned char *p,uint32_t id,uint32_t type,uint32_t value) {
    unsigned char bytes[4];put(bytes,value);return tag(p,id,type,4,bytes,4);
}
static uint32_t text_bytes(const uint16_t *p) {
    if(!p)return 0;
    for(uint32_t i=0;i<32767;i++)if(!p[i])return (i+1)*2;
    return UINT32_MAX;
}
static uint32_t write_bytes(struct pd_document *d,const unsigned char *p,uint32_t bytes) {
    while(bytes) {
        if(d->abort_surface&&d->services.check_abort&&d->services.check_abort(d->services.context,d->abort_surface)) {d->failed=1;return error(d,995);}
        uint32_t n=bytes<65536?bytes:65536,done=0;
        uint32_t ok=d->services.write(d->services.context,d->printer,p,n,&done);
        if(!ok||!done||done>n) {d->failed=1;return error(d,29);}
        p+=done;bytes-=done;
    }
    return 1;
}
static uint32_t emit(struct pd_document *d,uint32_t kind,uint32_t type,unsigned char *header,uint32_t n,
    const unsigned char *payload,uint32_t bytes,uint32_t vectors) {
    if(d->failed)return error(d,29);
    if(n>UINT32_MAX-bytes||d->offset>UINT32_MAX-n-bytes) {d->failed=1;return error(d,534);}
    put(header,0xdca99acd);put(header+4,n+bytes);put(header+8,bytes);put(header+12,d->previous);
    put(header+16,kind);put(header+20,type);put(header+24,0);put(header+28,vectors);
    if(!write_bytes(d,header,n)||!write_bytes(d,payload,bytes))return 0;
    if(kind<16)d->headers[kind]=d->offset;
    d->offset+=n+bytes;d->previous=n+bytes;return 1;
}
static uint32_t marker(struct pd_document *d,uint32_t kind,uint32_t type) {
    unsigned char header[32];return emit(d,kind,type,header,32,NULL,0,0);
}
static uint32_t packet(struct pd_document *d,uint32_t kind,uint32_t type,unsigned char *p,uint32_t n) {
    put(p+32,40);put(p+36,n);return emit(d,kind,type,p,n,NULL,0,1);
}
static uint32_t flush(struct pd_document *d) {
    if(!d->pending)return 1;
    if(!marker(d,0,0)||!packet(d,1,0,d->pending,d->pending_bytes))return 0;
    release(d,d->pending);d->pending=NULL;return 1;
}
static unsigned char *mode_copy(struct pd_document *d,const unsigned char *dm,uint32_t prefix) {
    if(!dm||prefix<72||prefix>131070) {error(d,87);return NULL;}
    uint32_t size=get(dm+68,2);if(size>prefix||prefix-size>65535) {error(d,87);return NULL;}
    unsigned char *p=allocate(d,prefix);if(!p)return NULL;copy(p,dm,prefix);
    p[70]=(unsigned char)(prefix-size);p[71]=(unsigned char)((prefix-size)>>8);return p;
}
void pd_doc_delete(struct pd_document *d) {
    if(!d)return;
    struct pd_services s=d->services;
    release(d,d->dm);release(d,d->pending);release(d,d->pairs);s.release(s.context,d);
}
struct pd_document *pd_doc_start(const struct pd_services *s,void *printer,const unsigned char *dm,uint32_t prefix,
    const uint16_t *address,const uint16_t *title,const struct pd_surface *surface) {
    if(!s->write)return NULL;
    uint32_t ab=text_bytes(address),tb=text_bytes(title);
    if(ab==UINT32_MAX||tb==UINT32_MAX) {if(s->set_error)s->set_error(s->context,87);return NULL;}
    struct pd_document *d=s->allocate(s->context,sizeof(*d));
    if(!d) {if(s->set_error)s->set_error(s->context,8);return NULL;}
    zero(d,sizeof(*d));d->services=*s;d->printer=printer;d->offset=4;d->monochrome=1;d->abort_surface=surface;
    d->dm=mode_copy(d,dm,prefix);d->dm_bytes=prefix;if(!d->dm) {pd_doc_delete(d);return NULL;}
    uint32_t need=40+4+tag_size(2,d->dm,prefix)+(ab?tag_size(2,address,ab):0)+(tb?tag_size(2,title,tb):0);
    d->pending=allocate(d,need);if(!d->pending) {pd_doc_delete(d);return NULL;}
    uint32_t n=40;n+=scalar(d->pending+n,0,1,1);
    if(tb)n+=tag(d->pending+n,1,3,2,title,tb);
    if(ab)n+=tag(d->pending+n,2,3,2,address,ab);
    d->dm_tag_offset=n;n+=tag(d->pending+n,3,1,2,d->dm,prefix);d->pending_bytes=n;
    (void)write_bytes(d,(const unsigned char *)"ZIMF",4);return d;
}
uint32_t pd_doc_ready(struct pd_document *d) {return d&&!d->failed;}
uint32_t pd_doc_reset(struct pd_document *d,const unsigned char *dm,uint32_t prefix) {
    if(d->failed||d->page)return error(d,5023);
    unsigned char *next=mode_copy(d,dm,prefix);if(!next)return 0;
    uint32_t n=(d->pending?d->dm_tag_offset:44)+tag_size(2,next,prefix);
    unsigned char *p=allocate(d,n);if(!p) {release(d,next);return 0;}
    if(d->pending)copy(p,d->pending,d->dm_tag_offset);
    else {scalar(p+40,0,1,4);}
    tag(p+(d->pending?d->dm_tag_offset:44),3,1,2,next,prefix);
    d->abort_surface=NULL; /* ResetPDEV has no live SURFOBJ argument. */
    if(!d->pending&&!packet(d,5,0,p,n)) {release(d,p);release(d,next);return 0;}
    release(d,d->dm);d->dm=next;d->dm_bytes=prefix;
    if(d->pending) {release(d,d->pending);d->pending=p;d->pending_bytes=n;}
    else release(d,p);
    return 1;
}
static uint32_t bitmap_range(const struct pd_surface *,const unsigned char **,uint32_t *,uint32_t *);
uint32_t pd_doc_page_start(struct pd_document *d,struct pd_surface *surface) {
    if(d->failed||d->page)return error(d,5023);
    d->abort_surface=surface;
    const unsigned char *base;uint32_t bytes,stride;
    if(!bitmap_range(surface,&base,&bytes,&stride))return error(d,87);
    if(d->completed==d->pair_capacity) {
        uint32_t capacity=d->pair_capacity?d->pair_capacity*2:16;
        if(capacity<d->pair_capacity||capacity>UINT32_MAX/8-128)return error(d,534);
        unsigned char *p=allocate(d,capacity*8);if(!p)return 0;
        copy(p,d->pairs,d->completed*8);release(d,d->pairs);d->pairs=p;d->pair_capacity=capacity;
    }
    unsigned char *p=(unsigned char *)base;
    for(uint32_t offset=0;offset<bytes;) {
        if(d->services.check_abort&&d->services.check_abort(d->services.context,surface)) {d->failed=1;return error(d,995);}
        uint32_t n=bytes-offset<65536?bytes-offset:65536;
        for(uint32_t i=0;i<n;i++)p[offset+i]=255;
        offset+=n;
    }
    if(!flush(d))return 0;
    d->page_start=d->offset;if(!marker(d,2,0))return 0;d->page=1;return 1;
}
static uint32_t bitmap_range(const struct pd_surface *s,const unsigned char **base,uint32_t *bytes,uint32_t *stride) {
    if(!s||s->iType||s->iBitmapFormat!=5||s->sizlBitmap.cx<=0||s->sizlBitmap.cy<=0||!s->pvScan0||!s->pvBits||!s->lDelta)return 0;
    int64_t delta=s->lDelta;uint64_t row=delta<0?(uint64_t)-delta:(uint64_t)delta;
    uint64_t n=row*(uint32_t)s->sizlBitmap.cy;
    if(row<(uint64_t)(uint32_t)s->sizlBitmap.cx*3||row>INT32_MAX||n>UINT32_MAX-228)return 0;
    uintptr_t p=(uintptr_t)s->pvScan0,b=(uintptr_t)s->pvBits;
    if(delta<0) {uint64_t back=row*((uint32_t)s->sizlBitmap.cy-1);if(back>p)return 0;p-=(uintptr_t)back;}
    if(b>UINTPTR_MAX-s->cjBits||p<b||p>UINTPTR_MAX-n||p+n>b+s->cjBits)return 0;
    *base=(const unsigned char *)p;*bytes=(uint32_t)n;*stride=(uint32_t)row;return 1;
}
uint32_t pd_doc_send(struct pd_document *d,const struct pd_surface *s) {
    if(d->failed||!d->page)return error(d,5023);
    d->abort_surface=s;
    const unsigned char *bits;uint32_t bytes,stride;
    if(!bitmap_range(s,&bits,&bytes,&stride))return error(d,87);
    uint32_t n=48+tag_size(2,d->dm,d->dm_bytes);
    unsigned char *meta=allocate(d,n);if(!meta)return 0;
    uint32_t used=40;used+=scalar(meta+used,0,1,3);used+=tag(meta+used,3,1,2,d->dm,d->dm_bytes);used+=scalar(meta+used,4,0,0);
    unsigned char h[228];zero(h,sizeof(h));put(h+32,48);put(h+36,88);put(h+40,104);put(h+44,228);
    put(h+48,9);put(h+80,2);put(h+84,124);
    uint32_t width=(uint32_t)s->sizlBitmap.cx,height=(uint32_t)s->sizlBitmap.cy;
    put(h+96,width-1);put(h+100,height-1);
    unsigned char *r=h+104;put(r,0x26007c);put(r+8,s->lDelta<0?0x90:0x80);
    put(r+20,width);put(r+24,height);put(r+36,width);put(r+40,height);put(r+44,0xcc0000);
    put(r+48,width*3);put(r+52,bytes);put(r+68,width);put(r+72,height);put(r+76,stride);put(r+80,0x180001);
    uint32_t ok=emit(d,9,0,h,sizeof(h),bits,bytes,3);
    if(ok) {d->monochrome=0;ok=marker(d,3,0);}
    if(ok) {
        put(d->pairs+d->completed*8,d->page_start);put(d->pairs+d->completed*8+4,d->headers[3]);d->completed++;
        ok=packet(d,13,0,meta,used);
    }
    release(d,meta);if(ok)d->page=0;return ok;
}
uint32_t pd_doc_finish(struct pd_document *d,uint32_t abort,const struct pd_surface *surface) {
    if(abort)return 1;
    if(d->failed||d->page)return error(d,5023);
    d->abort_surface=surface;
    unsigned char *index=NULL;uint32_t n=0;
    if(d->completed) {
        uint32_t pairs=d->completed*8;
        if(pairs>UINT32_MAX-160)return error(d,534);
        index=allocate(d,pairs+160);if(!index)return 0;n=40;
    }
    uint32_t ok=flush(d)&&marker(d,4,0);
    if(ok&&index) {
        unsigned char offsets[64];for(unsigned i=0;i<16;i++)put(offsets+4*i,d->headers[i]);
        n+=scalar(index+n,0,1,2);n+=scalar(index+n,1,1,d->completed);
        n+=tag(index+n,2,1,4,offsets,64);n+=tag(index+n,3,1,4,d->pairs,d->completed*8);n+=scalar(index+n,4,0,d->monochrome);
        ok=packet(d,12,d->completed,index,n);
    }
    if(ok)ok=marker(d,0,UINT32_MAX);
    release(d,index);return ok;
}
