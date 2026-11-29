/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_tree.h"
#include "wia_capabilities.h"
#define WT_NOTIMPL ((int32_t)0x80004001u)
static int valid(const struct wt_state *s) {
    return s && s->services.duplicate && s->services.string && s->services.free_string && s->services.create && s->services.full_name && s->services.add && s->services.unlink && s->services.release && s->services.notify && s->services.lock && s->services.unlock;
}
void wt_configure(struct wt_state *s,const struct wt_services *services) {s->services=*services;atomic_init(&s->clients,0);}
static void free_temporary(struct wt_state *s) {
    for(unsigned i=0;i<4;i++)if(s->temporary[i]) {s->services.free_string(s->services.context,s->temporary[i]);s->temporary[i]=NULL;}
}
static void clear_session(struct wt_state *s) {
    free_temporary(s);
    if(s->device_id)s->services.free_string(s->services.context,s->device_id);
    if(s->root_name)s->services.free_string(s->services.context,s->root_name);
    s->device_id=s->root_name=NULL;
    s->sti=NULL;
    atomic_store_explicit(&s->clients,0,memory_order_seq_cst);
}
static int release(struct wt_state *s,void *item) {
    if(item && s->services.release(s->services.context,item)) {s->blocked=1;return 1;}
    return 0;
}
static int32_t discard_root(struct wt_state *s) {
    if(!s->root)return 0;
    int32_t hr=s->services.unlink(s->services.context,s->root,0x100);
    /* Original releases even after failed unlink. Keep an unresolved tree
     * reachable and block instead of asserting that its links were removed. */
    if(hr<0) {s->blocked=1;return hr;}
    if(release(s,s->root))return WA_UNEXPECTED;
    s->root=NULL;return hr;
}
static int32_t child(struct wt_state *s,void *driver,const uint16_t *name,uint32_t flags,const struct wa_guid *category) {
    int32_t hr=WA_OUTOFMEMORY;void *c=s->services.context;
    s->temporary[0]=s->services.duplicate(c,name);if(!s->temporary[0])return hr;
    hr=s->services.full_name(c,s->root,&s->temporary[1]);if(hr<0)goto done;
    if(!s->temporary[1]) {hr=WA_UNEXPECTED;goto done;}
    uint32_t parent=0,n=0;
    while(s->temporary[1][parent]) {if(parent==0x7fffffffu) {hr=WA_OUTOFMEMORY;goto done;}parent++;}
    while(name[n])n++;
    if(parent>0x7fffffffu-n-1) {hr=WA_OUTOFMEMORY;goto done;}
    s->temporary[2]=s->services.string(c,parent+1+n);if(!s->temporary[2]) {hr=WA_OUTOFMEMORY;goto done;}
    for(uint32_t i=0;i<parent;i++)s->temporary[2][i]=s->temporary[1][i];
    s->temporary[2][parent]='\\';
    for(uint32_t i=0;i<=n;i++)s->temporary[2][parent+1+i]=name[i];
    hr=s->services.create(c,flags,s->temporary[0],s->temporary[2],driver,sizeof(struct wt_item_context),&s->pending_context,&s->child);
    if(hr<0) {if(s->child || s->pending_context)s->blocked=1;goto done;}
    if(!s->child || !s->pending_context) {s->blocked=1;hr=WA_UNEXPECTED;goto done;}
    /* WIASERVC owns/frees the context. Initialize all storage, including the
     * original category and initialized fields, before publishing the child. */
    unsigned char *bytes=(void *)s->pending_context;for(size_t i=0;i<sizeof(*s->pending_context);i++)bytes[i]=0;
    s->pending_context->category=*category;
    hr=s->services.add(c,s->child,s->root);
    if(release(s,s->child)) {hr=WA_UNEXPECTED;goto done;}
    s->child=NULL;s->pending_context=NULL;
done:
    free_temporary(s);return hr;
}
static int32_t build(struct wt_state *s,void *driver) {
    if(s->root)return 0;
    const uint16_t root[]={'R','o','o','t',0},flatbed[]={'F','l','a','t','b','e','d',0},feeder[]={'F','e','e','d','e','r',0};
    s->temporary[3]=s->services.duplicate(s->services.context,root);if(!s->temporary[3])return WA_OUTOFMEMORY;
    int32_t hr=s->services.create(s->services.context,0x4c,s->temporary[3],s->root_name,driver,0,NULL,&s->root);
    s->services.free_string(s->services.context,s->temporary[3]);s->temporary[3]=NULL;
    if(hr<0) {if(s->root)s->blocked=1;return hr;}
    if(!s->root)return WA_UNEXPECTED;
    hr=child(s,driver,flatbed,0x82007,&wa_category_flatbed);
    if(hr>=0 && s->feeder)hr=child(s,driver,feeder,0x82003,&wa_category_feeder);
    if(hr<0 && !s->blocked)(void)discard_root(s);
    return hr;
}
int32_t wt_initialize(struct wt_state *s,void *driver,void *item,const uint16_t *id,const uint16_t *name,void *sti,void **root,void **inner,int32_t *error) {
    (void)inner;
    if(!valid(s) || !driver || !item || !root || !error)return WA_INVALIDARG;
    if(s->blocked)return WA_UNEXPECTED;
    *root=NULL;*error=0;
    uint32_t clients=atomic_load_explicit(&s->clients,memory_order_seq_cst);
    if(clients==UINT32_MAX)return WA_UNEXPECTED;
    if(!s->device_id)s->device_id=s->services.duplicate(s->services.context,id);
    if(s->device_id && !s->root_name)s->root_name=s->services.duplicate(s->services.context,name);
    if(!s->sti)s->sti=sti;
    int32_t hr=s->root_name && s->device_id?build(s,driver):WA_OUTOFMEMORY;
    if(hr<0) {
        if(!clients && !s->blocked)clear_session(s);
        return hr;
    }
    *root=s->root;
    atomic_store_explicit(&s->clients,clients+1,memory_order_seq_cst);
    return hr;
}
int32_t wt_command(struct wt_state *s,void *driver,void *item,const struct wa_guid *command) {
    if(!valid(s) || !driver)return WA_INVALIDARG;
    if(s->blocked)return WA_UNEXPECTED;
    if(!command)return WT_NOTIMPL;
    const unsigned char *a=(const void *)command,*b=(const void *)&wcap_synchronize;
    for(unsigned i=0;i<16;i++)if(a[i]!=b[i])return WT_NOTIMPL;
    if(!item || !atomic_load_explicit(&s->clients,memory_order_seq_cst))return WA_INVALIDARG;
    int32_t hr=discard_root(s);if(hr<0)return hr;
    hr=build(s,driver);
    if(!s->blocked)(void)s->services.notify(s->services.context,item,&wcap_tree_updated);
    return hr;
}
int32_t wt_uninitialize(struct wt_state *s,void *item) {
    if(!valid(s) || !item)return WA_INVALIDARG;
    if(s->blocked)return WA_UNEXPECTED;
    uint32_t clients=atomic_load_explicit(&s->clients,memory_order_seq_cst);
    if(!clients)return WA_INVALIDARG;
    if(clients>1) {
        atomic_store_explicit(&s->clients,clients-1,memory_order_seq_cst);
        return 0;
    }
    int32_t hr=discard_root(s);
    if(hr<0)return hr;
    clear_session(s);
    return 0;
}
int32_t wt_lock(struct wt_state *s,void *item,int32_t *error,int lock) {
    if(!valid(s) || !item || !error)return WA_INVALIDARG;
    if(s->blocked)return WA_UNEXPECTED;
    if(!s->sti)return 0;
    return lock?s->services.lock(s->services.context,s->sti,1000):s->services.unlock(s->services.context,s->sti);
}
int32_t wt_free_context(struct wt_state *s,struct wt_item_context *context) {
    if(!valid(s))return WA_INVALIDARG;
    if(s->blocked)return WA_UNEXPECTED;
    if(context && context->filename) {s->services.free_string(s->services.context,context->filename);context->filename=NULL;}
    return 0;
}
int wt_close(struct wt_state *s) {
    if(!valid(s) || s->blocked)return 1;
    if(discard_root(s)<0)return 1;
    clear_session(s);
    return 0;
}
