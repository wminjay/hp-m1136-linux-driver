/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_publication.h"
#include "twain_palette.h"
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static void copy(void *a,const void *b,size_t n) {unsigned char *x=a;const unsigned char *y=b;for(size_t i=0;i<n;i++)x[i]=y[i];}
static int overlaps(const void *a,size_t n,const void *b,size_t k) {
    uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;return n>UINTPTR_MAX-x || k>UINTPTR_MAX-y || (x<y+k && y<x+n);
}
static uint16_t enter(struct tp_channel *c) {
    if(!c || !c->guard.enter || !c->guard.leave)return TWC_CC_BADVALUE;
    if(c->guard.enter(c->guard.context))return TWC_ASYNC_UNCERTAIN;
    if(c->uncertain) {c->guard.leave(c->guard.context);return TWC_ASYNC_UNCERTAIN;}
    return 0;
}
uint16_t tp_initialize(struct tp_channel *c,struct tp_slot *slots,uint32_t capacity,const struct tp_guard *guard,
    uint32_t owner,uint32_t session,uint32_t generation,int (*release)(void *,const struct tw_page *),void *ctx) {
    if(!c || !slots || !capacity || capacity>65535 || !guard || !guard->enter || !guard->leave || !release || !owner ||
       overlaps(c,sizeof(*c),slots,(size_t)capacity*sizeof(*slots)))return TWC_CC_BADVALUE;
    struct tp_guard g;copy(&g,guard,sizeof(g));zero(c,sizeof(*c));zero(slots,(size_t)capacity*sizeof(*slots));
    c->slots=slots;c->capacity=capacity;copy(&c->guard,&g,sizeof(g));c->owner=owner;c->session=session;c->generation=generation;
    c->revision=1;c->release=release;c->release_context=ctx;return 0;
}
uint16_t tp_publish(struct tp_channel *c,const struct tw_page *p,const struct tw_palette *palette) {
    if(!p || !p->data || !p->lease || !p->bytes || p->bytes>TWC_MAX_PAGE || p->pixel_type>3 ||
       !tw_palette_valid(p,palette))return TWC_CC_BADVALUE;
    uint16_t cc=enter(c);if(cc)return cc;
    if(c->ended || c->sequence==65535 || c->revision==UINT32_MAX)cc=TWC_CC_SEQERROR;
    else if(c->count==c->capacity || p->bytes>TWC_MAX_PAGE-c->bytes)cc=TWC_CC_LOWMEMORY;
    else if(overlaps(p->data,p->bytes,c,sizeof(*c)) || overlaps(p->data,p->bytes,c->slots,(size_t)c->capacity*sizeof(*c->slots)) ||
        overlaps(p,sizeof(*p),c,sizeof(*c)) || overlaps(p,sizeof(*p),c->slots,(size_t)c->capacity*sizeof(*c->slots)) ||
        (palette && (overlaps(palette,sizeof(*palette),c,sizeof(*c)) || overlaps(palette,sizeof(*palette),c->slots,(size_t)c->capacity*sizeof(*c->slots)))))cc=TWC_CC_BADVALUE;
    for(uint32_t i=0;!cc && i<c->count;i++) {
        const struct tw_page *q=&c->slots[(c->head+i)%c->capacity].image.page;
        if(q->lease==p->lease || overlaps(q->data,q->bytes,p->data,p->bytes))cc=TWC_CC_BADVALUE;
    }
    if(!cc) {
        struct tp_slot *slot=&c->slots[(c->head+c->count)%c->capacity];copy(&slot->image.page,p,sizeof(*p));zero(&slot->image.palette,sizeof(slot->image.palette));
        if(palette)copy(&slot->image.palette,palette,sizeof(*palette));
        slot->sequence=++c->sequence;c->count++;c->bytes+=p->bytes;c->revision++;
    }
    c->guard.leave(c->guard.context);return cc;
}
uint16_t tp_state(struct tp_channel *c,uint16_t more,uint16_t ended) {
    if(more>1 || ended>1 || (ended && more))return TWC_CC_BADVALUE;
    uint16_t cc=enter(c);if(cc)return cc;
    if(c->ended && !ended)cc=TWC_CC_SEQERROR;
    else if(c->more!=more || c->ended!=ended) {
        if(c->revision==UINT32_MAX)cc=TWC_CC_SEQERROR;
        else {c->more=more;c->ended=ended;c->revision++;}
    }
    c->guard.leave(c->guard.context);return cc;
}
uint16_t tp_receive(struct tp_channel *c,uint32_t room,struct tw_stream_update *out) {
    if(!out)return TWC_CC_BADVALUE;
    uint16_t cc=enter(c);if(cc)return cc;
    if(overlaps(out,sizeof(*out),c,sizeof(*c)) || overlaps(out,sizeof(*out),c->slots,(size_t)c->capacity*sizeof(*c->slots)))cc=TWC_CC_BADVALUE;
    for(uint32_t i=0;!cc && i<c->count;i++) {
        const struct tw_page *p=&c->slots[(c->head+i)%c->capacity].image.page;
        if(overlaps(out,sizeof(*out),p->data,p->bytes))cc=TWC_CC_BADVALUE;
    }
    if(cc) {c->guard.leave(c->guard.context);return cc;}
    zero(out,sizeof(*out));out->owner=c->owner;out->session=c->session;out->generation=c->generation;out->revision=c->revision;
    out->more_pages=c->more;out->ended=c->ended;
    if(c->count) {
        struct tp_slot *slot=&c->slots[c->head];uint32_t bytes=slot->image.page.bytes;
        if(bytes<=room) {
            copy(&out->image,&slot->image,sizeof(out->image));out->image_sequence=slot->sequence;out->has_page=1;
            zero(slot,sizeof(*slot));c->head=(c->head+1)%c->capacity;c->count--;c->bytes-=bytes;
        } else out->blocked_bytes=bytes;
    }
    out->waiting=c->count;c->guard.leave(c->guard.context);return 0;
}
uint16_t tp_discard(struct tp_channel *c) {
    uint16_t cc=enter(c);if(cc)return cc;
    while(c->count) {
        struct tp_slot *slot=&c->slots[c->head];uint32_t bytes=slot->image.page.bytes;
        if(c->release(c->release_context,&slot->image.page)) {c->uncertain=1;cc=TWC_ASYNC_UNCERTAIN;break;}
        zero(slot,sizeof(*slot));c->head=(c->head+1)%c->capacity;c->count--;c->bytes-=bytes;
    }
    if(!cc && (c->more || !c->ended)) {
        if(c->revision==UINT32_MAX) {c->uncertain=1;cc=TWC_ASYNC_UNCERTAIN;}
        else {c->more=0;c->ended=1;c->revision++;}
    }
    c->guard.leave(c->guard.context);return cc;
}
uint16_t tp_idle(struct tp_channel *c,int *out) {
    if(!out)return TWC_CC_BADVALUE;
    uint16_t cc=enter(c);if(cc)return cc;*out=c->count==0;c->guard.leave(c->guard.context);return 0;
}
