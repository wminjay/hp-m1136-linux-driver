/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic contexts and filenames. */
#include "wia_item_actions_win32.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#define MX_BAD ((int32_t)0x80004005u)
static struct {
    struct wt_item_context private;struct wa_guid category;
    int32_t get_hr,context_hr,guid_hr,notify_hr;
    unsigned refs,adds,get_calls,context_calls,releases,deletes,notices,dirty_get,null_item,null_context,release_fail,delete_result,reentry,event_steps,event_fail,string_count;
    char trace[64];unsigned used;uint16_t *strings[4];struct wm_state *state;
} mx;
void mx_trace(char c) {assert(mx.used+1<sizeof(mx.trace));mx.trace[mx.used++]=c;mx.trace[mx.used]=0;}
int mx_owned(const uint16_t *p) {for(unsigned i=0;i<4;i++)if(p && p==mx.strings[i])return 1;return 0;}
void mx_free(uint16_t *p) {for(unsigned i=0;i<4;i++)if(p && p==mx.strings[i]) {free(p);mx.strings[i]=NULL;mx.string_count--;return;}assert(0);}
void mx_fresh(void) {
    assert(!mx.refs && !mx.string_count);memset(&mx,0,sizeof(mx));mx.category=wa_category_file;mx.private.category=wa_category_file;
    mx.private.reserved=0xaabbccdd;mx.private.filename=(uint16_t *)u"synthetic-file-only.bmp";mx.private.initialized=123;mx.delete_result=1;
}
int32_t mx_context(void *c,void *item,struct wt_item_context **out) {
    (void)c;assert(item && out && !*out);mx.context_calls++;mx_trace('C');
    if(mx.reentry) {int32_t error=77;assert(mx.state && wm_write(mx.state,(void *)10,0,(void *)20,&error)==WA_UNEXPECTED && error==77);}
    if(mx.context_hr>=0 && !mx.null_context)*out=&mx.private;
    return mx.context_hr;
}
int mx_release(void *c,void *item) {(void)c;assert(item && mx.refs);mx.releases++;mx_trace('R');if(mx.release_fail)return 1;mx.refs--;return 0;}
static int32_t mx_vcontext(void *self,void **out) {struct wt_item_context *p=NULL;int32_t hr=mx_context(NULL,self,&p);*out=p;return hr;}
static uint32_t mx_vadd(void *self) {assert(self);mx.adds++;mx_trace('A');return ++mx.refs;}
static uint32_t mx_vrelease(void *self) {assert(!mx.release_fail);assert(!mx_release(NULL,self));return mx.refs;}
static const struct wt_item_vtable mx_vtable={.add_ref=mx_vadd,.release=mx_vrelease,.context=mx_vcontext};
static struct wt_item mx_item={&mx_vtable};
int32_t mx_get(void *c,void *item,void **out) {
    (void)c;assert(item==(void *)10 && out && !*out);mx.get_calls++;mx_trace('I');
    if(!mx.null_item && (mx.get_hr>=0 || mx.dirty_get)) {mx.refs++;*out=&mx_item;}
    return mx.get_hr;
}
int32_t mx_guid(void *c,void *item,struct wa_guid *out) {(void)c;assert(item==(void *)10 && out);mx_trace('G');if(mx.guid_hr>=0)*out=mx.category;return mx.guid_hr;}
int mx_delete(void *c,const uint16_t *name) {(void)c;assert(name==mx.private.filename);mx.deletes++;mx_trace('D');return (int)mx.delete_result;}
int32_t mx_notify(void *c,void *item,const struct wa_guid *event) {
    (void)c;assert(item==(void *)10 && event && !memcmp(event,&wm_item_deleted,16));mx.notices++;mx_trace('N');
    if(mx.reentry) {int32_t error=55;assert(wm_delete(mx.state,item,0,&error)==WA_UNEXPECTED && error==55);}
    return mx.notify_hr;
}
struct wm_state mx_state(void) {
    struct wm_state s={0};s.services=(struct wm_services){NULL,mx_guid,mx_get,mx_context,mx_release,mx_delete,mx_notify};return s;
}
int32_t mx_event_step(void) {return ++mx.event_steps==mx.event_fail?MX_BAD:0;}
int32_t mx_event_string(void *item,uint32_t id,uint16_t **out) {
    assert(out && !*out && ((item==(void *)10 && id==0x1003) || (item==(void *)30 && id==2)));int32_t hr=mx_event_step();if(hr<0)return hr;
    const uint16_t *value=id==2?u"dev":u"dev\\Root\\stored";size_t n=0;while(value[n])n++;
    uint16_t *p=malloc(2*(n+1));assert(p);memcpy(p,value,2*(n+1));unsigned i=0;while(i<4 && mx.strings[i])i++;assert(i<4);mx.strings[i]=p;mx.string_count++;*out=p;return 0;
}
int32_t mx_event_root(void *item,void **out) {assert(item==(void *)10 && out && !*out);int32_t hr=mx_event_step();if(hr>=0)*out=(void *)30;return hr;}
int32_t mx_event_queue(const uint16_t *id,const struct wa_guid *event,const uint16_t *full) {
    assert(mx_owned(id) && mx_owned(full) && !memcmp(event,&wm_item_deleted,16));mx.notices++;mx_trace('N');return mx_event_step();
}
