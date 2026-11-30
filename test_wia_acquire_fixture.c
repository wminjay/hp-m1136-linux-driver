/* SPDX-License-Identifier: GPL-2.0-or-later. Shared synthetic WIA/stream data. */
#include "wia_acquire_win32.h"
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#define QF_FAIL ((int32_t)0x80004005u)
static struct {
    int32_t values[9],rotation,threshold,item_depth,depth_hr,read_hr,query_hr,next_hr,message_hr,write_hr;
    unsigned calls,fail_at,clears,clear_fail,string_count,callback_refs,stream_refs,messages,writes,short_at,write_fail_at,cancel_at,cancel_on_write,depth_written,dirty_query,dirty_stream,variant_type,variant_index;
    uint32_t bytes,last_percent;unsigned char output[65536];uint16_t *strings[4];struct wa_guid category;
} qf;
static int32_t qf_step(void) {return ++qf.calls==qf.fail_at?QF_FAIL:0;}
void qf_fresh(void) {
    assert(!qf.string_count && !qf.callback_refs && !qf.stream_refs);memset(&qf,0,sizeof(qf));
    const int32_t defaults[]={150,150,0,0,3,2,2,0,0};memcpy(qf.values,defaults,sizeof(defaults));qf.category=wa_category_flatbed;qf.threshold=128;qf.item_depth=8;qf.variant_index=3;
}
int qf_owned(const uint16_t *p) {for(unsigned i=0;i<4;i++)if(p && qf.strings[i]==p)return 1;return 0;}
int32_t qf_guid(void *item,uint32_t id,struct wa_guid *out) {assert(item==(void *)10 && id==0x101d);int32_t hr=qf_step();if(!hr)*out=qf.category;return hr;}
int32_t qf_multiple(void *item,uint32_t n,const struct wa_propspec *p,struct wa_variant *v) {
    assert(item==(void *)10 && n==9);const uint32_t ids[]={0x1803,0x1804,0x1805,0x1806,0x1807,0x1808,0x1007,0x180a,0x180b};
    int32_t hr=qf_step();if(hr)return hr;
    for(unsigned i=0;i<9;i++) {assert(p[i].kind==1 && p[i].value.id==ids[i] && v[i].type==3);v[i].value.integer=qf.values[i];}
    if(qf.variant_type) {assert(qf.variant_index<9);v[qf.variant_index].type=(uint16_t)qf.variant_type;}
    return qf.read_hr;
}
int32_t qf_clear(struct wa_variant *v) {if(++qf.clears==qf.clear_fail)return QF_FAIL;memset(v,0,sizeof(*v));return 0;}
int32_t qf_long(void *item,uint32_t id,int32_t *out) {
    assert(item==(void *)10 && (id==0x180d || id==0x180f || id==0x1008));
    int32_t hr=qf_step();if(hr)return hr;
    if(id==0x1008) {
        if(qf.depth_hr)return qf.depth_hr;
        *out=qf.item_depth;
    } else *out=id==0x180d?qf.rotation:qf.threshold;
    return 0;
}
int32_t qf_write_long(void *item,uint32_t id,int32_t value) {assert(item==(void *)10 && id==0x1008 && (value==1 || value==8 || value==24));qf.depth_written=(unsigned)value;return qf_step();}
int32_t qf_string(void *item,uint32_t id,uint16_t **out) {
    assert(item==(void *)10 && (id==0x1002 || id==0x1003) && !*out);int32_t hr=qf_step();if(hr)return hr;
    const uint16_t *s=id==0x1002?u"Flatbed":u"dev\\Root\\Flatbed";unsigned n=0;while(s[n])n++;
    uint16_t *p=malloc((n+1)*2);assert(p);memcpy(p,s,(n+1)*2);unsigned i=0;while(i<4 && qf.strings[i])i++;assert(i<4);qf.strings[i]=p;qf.string_count++;*out=p;return 0;
}
void qf_free_string(uint16_t *p) {assert(qf.string_count);for(unsigned i=0;i<4;i++)if(qf.strings[i]==p) {qf.strings[i]=NULL;qf.string_count--;free(p);return;}assert(0);}
static struct wq_callback qf_callback;static struct wq_stream qf_stream;
static int32_t qf_query(void *self,const struct wa_guid *id,void **out) {
    assert(self==&qf_callback && !memcmp(id,&wq_callback_iid,16) && !*out);int32_t hr=qf_step();if(hr)return hr;
    if(qf.query_hr && !qf.dirty_query)return qf.query_hr;
    qf.callback_refs++;*out=&qf_callback;return qf.query_hr;
}
static uint32_t qf_callback_release(void *self) {assert(self==&qf_callback && qf.callback_refs);return --qf.callback_refs;}
static uint32_t qf_stream_release(void *self) {assert(self==&qf_stream && qf.stream_refs);return --qf.stream_refs;}
static int32_t qf_next(void *self,int32_t flags,const uint16_t *name,const uint16_t *full,void **out) {
    assert(self==&qf_callback && qf.callback_refs && !flags && name && full && !*out);int32_t hr=qf_step();if(hr)return hr;
    if(qf.next_hr && !qf.dirty_stream)return qf.next_hr;
    qf.stream_refs++;*out=&qf_stream;return qf.next_hr;
}
static int32_t qf_message(void *self,int32_t flags,const struct wq_params *p) {
    assert(self==&qf_callback && qf.callback_refs && !flags && p->message==1 && p->percent>=0 && p->percent<=100 && !p->error && p->transferred==qf.bytes);
    assert((uint32_t)p->percent>=qf.last_percent);qf.last_percent=(uint32_t)p->percent;qf.messages++;
    if(qf.messages==qf.cancel_at || (qf.cancel_on_write && qf.writes))return qf.message_hr?qf.message_hr:1;
    return 0;
}
static int32_t qf_write(void *self,const void *data,uint32_t n,uint32_t *actual) {
    assert(self==&qf_stream && qf.stream_refs && data && n && n<=sizeof(qf.output)-qf.bytes);qf.writes++;
    if(qf.writes==qf.write_fail_at)return qf.write_hr?qf.write_hr:QF_FAIL;
    uint32_t written=qf.writes==qf.short_at?n-1:n;memcpy(qf.output+qf.bytes,data,written);qf.bytes+=written;*actual=written;return 0;
}
static const struct wq_callback_vtable qf_callback_vt={{qf_query,NULL,qf_callback_release},qf_next,qf_message};
static const struct wq_stream_vtable qf_stream_vt={{NULL,NULL,qf_stream_release},NULL,qf_write};
static struct wq_callback qf_callback={&qf_callback_vt};static struct wq_stream qf_stream={&qf_stream_vt};
struct wq_transfer qf_transfer(void) {struct wq_transfer t={0};t.size=sizeof(t);t.depth=8;t.format=wa_format_bmp;t.tymed=2;t.callback=&qf_callback;return t;}
