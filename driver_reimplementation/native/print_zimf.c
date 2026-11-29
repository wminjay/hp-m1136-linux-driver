/* SPDX-License-Identifier: GPL-2.0-or-later. Independent ZIMF receiving core. */
#include "print_zimf.h"
struct pz_decoder {
    struct pz_allocator allocator;
    struct pz_callbacks callbacks;
    struct pz_limits limits;
    unsigned char prefix[4],header[32],*metadata;
    uint32_t prefix_have,header_have,metadata_have,metadata_need,payload_have;
    uint32_t error,busy,closed,finished,offset,previous;
    struct pz_record record;
};
static uint32_t get(const unsigned char *p,uint32_t n) {uint32_t v=0;for(uint32_t i=0;i<n;i++)v|=(uint32_t)p[i]<<(8*i);return v;}
static void zero(void *p,uint32_t n) {unsigned char *b=p;for(uint32_t i=0;i<n;i++)b[i]=0;}
static void copy(void *d,const void *s,uint32_t n) {unsigned char *a=d;const unsigned char *b=s;for(uint32_t i=0;i<n;i++)a[i]=b[i];}
static int range(const void *p,uint32_t n) {return !n||(p&&(uintptr_t)p<=UINTPTR_MAX-n);}
static int overlap(const void *a,uint32_t an,const void *b,uint32_t bn) {return an&&bn&&(uintptr_t)a<(uintptr_t)b+bn&&(uintptr_t)b<(uintptr_t)a+an;}
static uint32_t min(uint32_t a,uint32_t b) {return a<b?a:b;}
static void view(struct pz_record *r,const unsigned char *p,uint32_t n) {
    r->metadata=p;r->metadata_bytes=n;r->size=get(p+4,4);r->external=get(p+8,4);r->previous=get(p+12,4);
    r->kind=get(p+16,4);r->flags=get(p+20,4);r->vector_count=get(p+28,4);
}
static uint32_t validate(const struct pz_record *r) {
    if(!r||!range(r->metadata,r->metadata_bytes)||r->metadata_bytes<32)return PZ_ARGUMENT;
    const unsigned char *p=r->metadata;
    if(get(p,4)!=0xdca99acd||r->size<32||r->external>r->size-32||r->metadata_bytes!=r->size-r->external||
       r->size!=get(p+4,4)||r->external!=get(p+8,4)||r->previous!=get(p+12,4)||r->kind!=get(p+16,4)||r->flags!=get(p+20,4)||r->vector_count!=get(p+28,4))return PZ_FORMAT;
    if(!r->vector_count)return r->metadata_bytes==32?PZ_OK:PZ_FORMAT;
    uint64_t table=36+(uint64_t)r->vector_count*4;
    if(table>r->metadata_bytes||get(p+32+r->vector_count*4,4)!=r->metadata_bytes)return PZ_FORMAT;
    uint32_t previous=(uint32_t)table;
    for(uint32_t i=0;i<r->vector_count;i++) {
        uint32_t next=get(p+32+i*4,4);if(!next)continue;
        if(next<previous||next>r->metadata_bytes)return PZ_FORMAT;
        previous=next;
    }
    return PZ_OK;
}
uint32_t pz_vector(const struct pz_record *r,uint32_t index,const unsigned char **data,uint32_t *bytes) {
    if(!data||!bytes)return PZ_ARGUMENT;
    uint32_t error=validate(r);if(error)return error;
    if(index>=r->vector_count)return PZ_ARGUMENT;
    uint32_t start=get(r->metadata+32+index*4,4),end=r->metadata_bytes;
    if(!start) {*data=NULL;*bytes=0;return PZ_OK;}
    for(uint32_t i=index+1;i<r->vector_count;i++) {uint32_t next=get(r->metadata+32+i*4,4);if(next) {end=next;break;}}
    *data=r->metadata+start;*bytes=end-start;return PZ_OK;
}
struct pz_decoder *pz_create(const struct pz_allocator *a,const struct pz_callbacks *c,struct pz_limits limits) {
    if(!a||!a->allocate||!a->release||!c||!c->begin||!c->data||!c->end||limits.metadata<32)return NULL;
    struct pz_decoder *d=a->allocate(a->context,sizeof(*d));if(!d)return NULL;
    zero(d,sizeof(*d));d->allocator=*a;d->callbacks=*c;d->limits=limits;d->offset=4;return d;
}
void pz_destroy(struct pz_decoder *d) {
    if(!d||d->busy)return;
    struct pz_allocator a=d->allocator;if(d->metadata)a.release(a.context,d->metadata);a.release(a.context,d);
}
static uint32_t fail(struct pz_decoder *d,uint32_t error) {d->error=error;return error;}
uint32_t pz_status(const struct pz_decoder *d) {return d?d->error:PZ_ARGUMENT;}
uint32_t pz_abort(struct pz_decoder *d) {
    if(!d)return PZ_ARGUMENT;
    if(d->busy)return PZ_BUSY;
    if(d->finished)return PZ_STATE;
    return d->error?d->error:fail(d,PZ_ABORTED);
}
uint32_t pz_finish(struct pz_decoder *d) {
    if(!d)return PZ_ARGUMENT;
    if(d->busy)return PZ_BUSY;
    if(d->error)return d->error;
    if(!d->closed||d->metadata||d->header_have||d->prefix_have!=4)return fail(d,PZ_TRUNCATED);
    d->finished=1;return PZ_OK;
}
static uint32_t end_record(struct pz_decoder *d) {
    if(!d->callbacks.end(d->callbacks.context))return fail(d,PZ_CALLBACK);
    if(d->record.kind==0&&d->record.flags==UINT32_MAX)d->closed=1;
    d->previous=d->record.size;d->offset+=d->record.size;
    d->allocator.release(d->allocator.context,d->metadata);d->metadata=NULL;
    d->header_have=d->metadata_have=d->metadata_need=d->payload_have=0;return PZ_OK;
}
uint32_t pz_write(struct pz_decoder *d,const unsigned char *data,uint32_t bytes,uint32_t *consumed) {
    if(!d||!range(consumed,4)||!range(data,bytes)||overlap(consumed,4,data,bytes)||
       overlap(consumed,4,d,sizeof(*d))||overlap(consumed,4,d->metadata,d->metadata_need))return PZ_ARGUMENT;
    *consumed=0;
    if(d->busy)return PZ_BUSY;
    if(d->error)return d->error;
    if(d->finished)return PZ_STATE;
    d->busy=1;
    while(*consumed<bytes) {
        if(d->closed) {fail(d,PZ_FORMAT);break;}
        if(d->prefix_have<4) {
            uint32_t n=min(4-d->prefix_have,bytes-*consumed);copy(d->prefix+d->prefix_have,data+*consumed,n);d->prefix_have+=n;*consumed+=n;
            if(d->prefix_have==4&&get(d->prefix,4)!=0x464d495a) {fail(d,PZ_FORMAT);break;}
            continue;
        }
        if(d->header_have<32) {
            uint32_t n=min(32-d->header_have,bytes-*consumed);copy(d->header+d->header_have,data+*consumed,n);d->header_have+=n;*consumed+=n;
            if(d->header_have<32)continue;
            uint32_t size=get(d->header+4,4),external=get(d->header+8,4);
            if(get(d->header,4)!=0xdca99acd||size<32||external>size-32||get(d->header+12,4)!=d->previous) {fail(d,PZ_FORMAT);break;}
            if(external>d->limits.external||size-external>d->limits.metadata||size>UINT32_MAX-d->offset) {fail(d,PZ_LIMIT);break;}
            if(get(d->header+16,4)==0&&get(d->header+20,4)==UINT32_MAX&&(size!=32||get(d->header+28,4))) {fail(d,PZ_FORMAT);break;}
            d->metadata_need=size-external;d->metadata=d->allocator.allocate(d->allocator.context,d->metadata_need);
            if(!d->metadata) {fail(d,PZ_MEMORY);break;}
            copy(d->metadata,d->header,32);d->metadata_have=32;
        }
        if(d->metadata_have<d->metadata_need) {
            uint32_t n=min(d->metadata_need-d->metadata_have,bytes-*consumed);
            copy(d->metadata+d->metadata_have,data+*consumed,n);d->metadata_have+=n;*consumed+=n;
            if(d->metadata_have<d->metadata_need)continue;
        }
        if(!d->record.metadata||d->record.metadata!=d->metadata) {
            view(&d->record,d->metadata,d->metadata_need);
            uint32_t rc=validate(&d->record);if(rc) {fail(d,rc);break;}
            if(!d->callbacks.begin(d->callbacks.context,&d->record)) {fail(d,PZ_CALLBACK);break;}
            if(!d->record.external) {if(end_record(d))break;d->record.metadata=NULL;continue;}
        }
        uint32_t n=min(d->record.external-d->payload_have,bytes-*consumed);n=min(n,65536);
        if(!n)continue;
        uint32_t position=d->payload_have;d->payload_have+=n;*consumed+=n;
        if(!d->callbacks.data(d->callbacks.context,position,data+*consumed-n,n)) {fail(d,PZ_CALLBACK);break;}
        if(d->payload_have==d->record.external) {if(end_record(d))break;d->record.metadata=NULL;}
    }
    d->busy=0;return d->error;
}
uint32_t pz_tag_next(const unsigned char *data,uint32_t bytes,uint32_t *offset,struct pz_tag *out) {
    if(!offset||!out||!range(data,bytes)||*offset>bytes)return PZ_ARGUMENT;
    uint32_t position=*offset;if(position==bytes)return PZ_END;
    if(bytes-position<4)return PZ_FORMAT;
    const unsigned char *p=data+position;uint32_t word=get(p,4),total=4;struct pz_tag t;zero(&t,sizeof(t));
    if(word&0x80000000u) {
        t.id=(word>>16)&511;t.type=(word>>25)&3;t.unit=1u<<((word>>27)&3);
        if(word&0x40000000u) {t.inline_value=1;t.scalar=word&65535;t.bytes=t.unit;}
        else {t.bytes=word&65535;total+=t.bytes;t.data=p+4;}
    } else {
        uint32_t header=(word&15)*4;if(header<12||header>bytes-position)return PZ_FORMAT;
        t.id=get(p+8,4);t.type=p[2];t.unit=p[1];total=header;
        if(word&64) {t.bytes=t.unit;if(t.bytes>header-4)return PZ_FORMAT;t.data=p+4;}
        else {t.bytes=get(p+4,4);if(t.bytes>UINT32_MAX-total)return PZ_FORMAT;total+=t.bytes;t.data=p+header;}
    }
    if(total>bytes-position)return PZ_FORMAT;
    *out=t;*offset=position+total;return PZ_OK;
}
uint32_t pz_tag_find(const unsigned char *data,uint32_t bytes,uint32_t id,struct pz_tag *out) {
    if(!out)return PZ_ARGUMENT;
    uint32_t offset=0;struct pz_tag t;
    for(;;) {uint32_t rc=pz_tag_next(data,bytes,&offset,&t);if(rc)return rc;if(t.id==id) {*out=t;return PZ_OK;}}
}
static uint32_t scalar(const struct pz_tag *t,uint32_t *value) {
    if(!t||!value||(t->unit!=1&&t->unit!=2&&t->unit!=4)||t->bytes<t->unit||(!t->inline_value&&!range(t->data,t->unit)))return PZ_UNSUPPORTED;
    uint32_t v=t->inline_value?t->scalar:get(t->data,t->unit);
    if(t->unit<4)v&=(1u<<(8*t->unit))-1;
    *value=v;return PZ_OK;
}
uint32_t pz_tag_uint(const struct pz_tag *t,uint32_t *value) {
    if(!t||!value)return PZ_ARGUMENT;
    if(t->type!=1)return PZ_UNSUPPORTED;
    return scalar(t,value);
}
uint32_t pz_tag_int(const struct pz_tag *t,int32_t *value) {
    if(!t||!value)return PZ_ARGUMENT;
    if(t->type)return PZ_UNSUPPORTED;
    uint32_t v,rc=scalar(t,&v);if(rc)return rc;
    if(t->unit<4) {uint32_t sign=1u<<(t->unit*8-1);*value=(int32_t)(v^sign)-(int32_t)sign;}
    else *value=v<=INT32_MAX?(int32_t)v:(int32_t)((int64_t)v-INT64_C(4294967296));
    return PZ_OK;
}
uint32_t pz_raster24(const struct pz_record *r,struct pz_raster *out) {
    if(!out)return PZ_ARGUMENT;
    uint32_t rc=validate(r);if(rc)return rc;
    if(r->kind!=9||r->vector_count!=3)return PZ_UNSUPPORTED;
    const unsigned char *command,*points,*bitmap;uint32_t cn,pn,bn;
    if(pz_vector(r,0,&command,&cn)||pz_vector(r,1,&points,&pn)||pz_vector(r,2,&bitmap,&bn))return PZ_FORMAT;
    if(cn!=40||pn!=16||bn!=124||get(command,4)!=9||get(command+32,4)!=2||get(command+36,4)!=124)return PZ_UNSUPPORTED;
    if(get(bitmap,4)!=0x26007c||!(get(bitmap+8,4)&128)||get(bitmap+56,4)||get(bitmap+80,4)!=0x180001)return PZ_UNSUPPORTED;
    struct pz_raster b;zero(&b,sizeof(b));b.x=(int32_t)get(bitmap+12,4);b.y=(int32_t)get(bitmap+16,4);
    b.width=get(bitmap+20,4);b.height=get(bitmap+24,4);b.source_x=get(bitmap+28,4);b.source_y=get(bitmap+32,4);
    b.source_width=get(bitmap+36,4);b.source_height=get(bitmap+40,4);b.rop=get(bitmap+44,4);b.flags=get(bitmap+8,4);
    b.row_bytes=get(bitmap+48,4);b.pixel_bytes=get(bitmap+52,4);b.byte_offset=get(bitmap+64,4);
    b.bitmap_width=get(bitmap+68,4);b.bitmap_height=get(bitmap+72,4);b.stride=get(bitmap+76,4);
    if(!b.bitmap_width||!b.bitmap_height||(uint64_t)b.bitmap_width*3>b.stride||b.pixel_bytes!=r->external||
       (uint64_t)b.bitmap_height*b.stride!=b.pixel_bytes||b.byte_offset>b.stride||b.row_bytes>b.stride-b.byte_offset)return PZ_FORMAT;
    if(get(points,4)!=(uint32_t)b.x||get(points+4,4)!=(uint32_t)b.y||
       (uint32_t)((uint64_t)(uint32_t)b.x+b.width-1)!=get(points+8,4)||(uint32_t)((uint64_t)(uint32_t)b.y+b.height-1)!=get(points+12,4))return PZ_FORMAT;
    *out=b;return PZ_OK;
}
