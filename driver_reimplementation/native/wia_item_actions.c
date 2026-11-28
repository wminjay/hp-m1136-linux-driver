/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_item_actions.h"
const struct wa_guid wm_item_deleted={0x1d22a559,0xe14f,0x11d2,{0xb3,0x26,0,0xc0,0x4f,0x68,0xce,0x61}};
static int valid(const struct wm_state *s) {
    return s && s->services.read_category && s->services.get_item && s->services.private_context && s->services.release_item && s->services.delete_file && s->services.notify;
}
static int block(struct wm_state *s) {s->blocked=1;return 1;}
int wm_close(struct wm_state *s) {
    if(!valid(s) || s->blocked)return 1;
    if(s->busy)return block(s);
    if(s->held) {
        if(!s->owned || s->services.release_item(s->services.context,s->held))return block(s);
        s->held=NULL;s->owned=0;
    }
    return 0;
}
static int32_t finish(struct wm_state *s,int32_t hr) {
    s->busy=0;
    return wm_close(s)?WA_UNEXPECTED:hr;
}
static int32_t context(struct wm_state *s,void *item,struct wt_item_context **out) {
    int32_t hr=s->services.get_item(s->services.context,item,&s->held);
    if(hr<0) {if(s->held) {block(s);return WA_UNEXPECTED;}return hr;}
    if(!s->held)return WA_UNEXPECTED;
    s->owned=1;hr=s->services.private_context(s->services.context,s->held,out);
    return hr>=0 && !*out?WA_UNEXPECTED:hr;
}
int32_t wm_write(struct wm_state *s,void *item,int32_t flags,void *transfer,int32_t *error) {
    (void)flags;
    if(!valid(s) || !item || !transfer || !error)return WA_INVALIDARG;
    if(s->blocked || s->busy || s->held)return WA_UNEXPECTED;
    s->busy=1;struct wt_item_context *p=NULL;int32_t hr=context(s,item,&p);
    if(hr>=0)p->initialized=0;
    return finish(s,hr);
}
int32_t wm_delete(struct wm_state *s,void *item,int32_t flags,int32_t *error) {
    (void)flags;
    if(!valid(s) || !item || !error)return WA_INVALIDARG;
    if(s->blocked || s->busy || s->held)return WA_UNEXPECTED;
    s->busy=1;struct wa_guid category={0};int32_t hr=s->services.read_category(s->services.context,item,&category);
    if(hr<0)return finish(s,hr);
    const unsigned char *a=(const void *)&category,*b=(const void *)&wa_category_file;unsigned i=0;for(;i<16;i++)if(a[i]!=b[i])break;
    hr=0;
    if(i==16) {
        struct wt_item_context *p=NULL;hr=context(s,item,&p);
        if(s->blocked)return finish(s,WA_UNEXPECTED);
        /* Preserve the original's observable HRESULT policy: lookup failure
           is suppressed, DeleteFile's BOOL and notification status ignored.
           S_OK here is not proof that a backing file was actually removed. */
        if(hr<0)hr=0;
        else (void)s->services.delete_file(s->services.context,p->filename);
    }
    hr=finish(s,hr);if(s->blocked)return hr;
    /* Keep reentry blocked while the shared event helper calls WIASERVC. */
    s->busy=1;(void)s->services.notify(s->services.context,item,&wm_item_deleted);s->busy=0;
    return s->blocked?WA_UNEXPECTED:hr;
}
