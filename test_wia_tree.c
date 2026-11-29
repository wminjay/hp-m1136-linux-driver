/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic items/BSTRs only. */
#include "wia_tree_win32.h"
#include "wia_capabilities.h"
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#define TX_BAD ((int32_t)0x80004005u)
enum {TX_CREATE,TX_NAME,TX_ADD,TX_UNLINK,TX_RELEASE,TX_NOTIFY,TX_LOCK,TX_UNLOCK};
struct tx_item {struct wt_item iface;uint32_t refs,flags;struct wt_item_context *context;uint16_t *full;struct tx_item *children[2];unsigned children_count;};
static struct {
    void *driver;unsigned strings,attempts,fail_string,items,counts[8],fail_kind,fail_n,dirty;
    uint16_t *texts[256];struct tx_item *objects[64];unsigned objects_count,notify_steps,notify_fail,queued;
} tx;
static const uint16_t tx_id[]={'d','e','v',0},tx_root[]={'d','e','v','\\','R','o','o','t',0};
static int tx_same(const uint16_t *a,const char *b) {unsigned i=0;if(!a)return 0;for(;b[i];i++)if(a[i]!=(unsigned char)b[i])return 0;return !a[i];}
static uint16_t *tx_string(void *c,uint32_t n) {
    assert(c==&tx);if(++tx.attempts==tx.fail_string)return NULL;
    uint16_t *p=calloc((size_t)n+1,2);assert(p);unsigned i=0;while(i<256 && tx.texts[i])i++;assert(i<256);tx.texts[i]=p;tx.strings++;return p;
}
static uint16_t *tx_duplicate(void *c,const uint16_t *s) {if(!s)return NULL;uint32_t n=0;while(s[n])n++;uint16_t *p=tx_string(c,n);if(p)memcpy(p,s,(n+1)*2);return p;}
static int tx_string_owned(const uint16_t *p) {for(unsigned i=0;i<256;i++)if(tx.texts[i]==p && p)return 1;return 0;}
static void tx_free_string(void *c,uint16_t *p) {
    assert(c==&tx && p && tx.strings);for(unsigned i=0;i<256;i++)if(tx.texts[i]==p) {tx.texts[i]=NULL;tx.strings--;free(p);return;}assert(0);
}
static int tx_fail(unsigned kind) {return ++tx.counts[kind]==tx.fail_n && tx.fail_kind==kind;}
static void tx_drop_object(struct tx_item *p) {
    assert(p->refs);if(--p->refs)return;
    assert(!p->children_count);if(p->context && p->context->filename)tx_free_string(&tx,p->context->filename);
    free(p->context);free(p->full);for(unsigned i=0;i<tx.objects_count;i++)if(tx.objects[i]==p)tx.objects[i]=NULL;free(p);tx.items--;
}
static const struct wt_item_vtable tx_vt;
static int32_t tx_create(void *c,uint32_t flags,const uint16_t *name,const uint16_t *full,void *driver,uint32_t n,struct wt_item_context **context,void **out) {
    assert(c==&tx && driver==tx.driver && out && !*out);int failed=tx_fail(TX_CREATE);if(failed && !tx.dirty)return TX_BAD;
    assert(tx.objects_count<64 && name && full);struct tx_item *p=calloc(1,sizeof(*p));assert(p);p->iface.vt=&tx_vt;p->refs=1;p->flags=flags;
    unsigned length=0;while(full[length])length++;p->full=malloc((length+1)*2);assert(p->full);memcpy(p->full,full,(length+1)*2);
    if(flags==0x4c)assert(!n && !context && tx_same(name,"Root"));
    else {assert(n==sizeof(struct wt_item_context) && context && !*context && (flags==0x82007 || flags==0x82003));p->context=malloc(n);assert(p->context);memset(p->context,0xa5,n);*context=p->context;}
    tx.objects[tx.objects_count++]=p;tx.items++;*out=p;return failed?TX_BAD:0;
}
static int32_t tx_name(void *c,void *item,uint16_t **out) {assert(c==&tx && out && !*out);if(tx_fail(TX_NAME))return TX_BAD;*out=tx_duplicate(c,((struct tx_item *)item)->full);return *out?0:WA_OUTOFMEMORY;}
static int32_t tx_add(void *c,void *item,void *parent) {
    assert(c==&tx && item && parent);if(tx_fail(TX_ADD))return TX_BAD;
    struct tx_item *child=item,*root=parent;assert(root->children_count<2 && child->context && !child->context->reserved && !child->context->filename && !child->context->initialized);
    assert(!memcmp(&child->context->category,child->flags==0x82007?&wa_category_flatbed:&wa_category_feeder,16));
    root->children[root->children_count++]=child;child->refs++;return 0;
}
static int32_t tx_unlink(void *c,void *item,uint32_t flags) {
    assert(c==&tx && flags==0x100);if(tx_fail(TX_UNLINK))return TX_BAD;struct tx_item *p=item;
    while(p->children_count)tx_drop_object(p->children[--p->children_count]);
    return 0;
}
static int tx_release(void *c,void *item) {assert(c==&tx && item);if(tx_fail(TX_RELEASE))return 1;tx_drop_object(item);return 0;}
static int32_t tx_notify(void *c,void *item,const struct wa_guid *event) {assert(c==&tx && item==(void *)10 && !memcmp(event,&wcap_tree_updated,16));return tx_fail(TX_NOTIFY)?TX_BAD:0;}
static int32_t tx_lock(void *c,void *device,uint32_t n) {assert(c==&tx && device==(void *)55 && n==1000);return tx_fail(TX_LOCK)?TX_BAD:0;}
static int32_t tx_unlock(void *c,void *device) {assert(c==&tx && device==(void *)55);return tx_fail(TX_UNLOCK)?TX_BAD:0;}
static int32_t WA_CALL tx_vname(void *p,uint16_t **s) {return tx_name(&tx,p,s);}
static int32_t WA_CALL tx_vadd(void *p,struct wt_item *root) {return tx_add(&tx,p,root);}
static int32_t WA_CALL tx_vunlink(void *p,int32_t flags) {return tx_unlink(&tx,p,(uint32_t)flags);}
static uint32_t WA_CALL tx_vrelease(void *p) {uint32_t n=((struct tx_item *)p)->refs-1;tx_drop_object(p);return n;}
static const struct wt_item_vtable tx_vt={.release=tx_vrelease,.full_name=tx_vname,.add=tx_vadd,.unlink=tx_vunlink};
static const struct wt_services tx_services={&tx,tx_duplicate,tx_string,tx_free_string,tx_create,tx_name,tx_add,tx_unlink,tx_release,tx_notify,tx_lock,tx_unlock};
static struct wt_state tx_fresh(void) {
    assert(!tx.items && !tx.strings);memset(&tx,0,sizeof(tx));tx.driver=(void *)20;tx.fail_kind=99;struct wt_state s={0};wt_configure(&s,&tx_services);return s;
}
static int32_t tx_initialize(struct wt_state *s,void **out) {void *inner=(void *)9;int32_t error=123;int32_t hr=wt_initialize(s,tx.driver,(void *)10,tx_id,tx_root,(void *)55,out,&inner,&error);assert(inner==(void *)9 && !error);return hr;}
static void tx_known_cleanup(struct wt_state *s) {
    /* Only this fake knows the unconsumed references/allocations are intact. */
    for(unsigned i=0;i<tx.objects_count;i++)if(tx.objects[i]) {free(tx.objects[i]->context);free(tx.objects[i]->full);free(tx.objects[i]);}
    for(unsigned i=0;i<256;i++)if(tx.texts[i])free(tx.texts[i]);
    memset(&tx,0,sizeof(tx));memset(s,0,sizeof(*s));
}
int main(void) {
    unsigned groups=0;struct wt_state s=tx_fresh();void *out=(void *)1,*inner=(void *)9;int32_t error=123;
    assert(wt_initialize(&s,tx.driver,NULL,tx_id,tx_root,NULL,&out,&inner,&error)==WA_INVALIDARG && out==(void *)1 && error==123);
    assert(wt_initialize(&s,tx.driver,(void *)10,tx_id,tx_root,NULL,NULL,&inner,&error)==WA_INVALIDARG);
    assert(wt_command(&s,tx.driver,(void *)10,NULL)==WC_NOTIMPL && !tx.attempts);groups++;
    assert(tx_initialize(&s,&out)==0 && out==s.root && tx.items==2 && tx.strings==2 && tx.attempts==6 && atomic_load(&s.clients)==1);
    struct tx_item *root=out;assert(root->refs==1 && root->children_count==1 && tx_same(root->children[0]->full,"dev\\Root\\Flatbed"));
    assert(tx_initialize(&s,&out)==0 && out==root && tx.attempts==6 && atomic_load(&s.clients)==2);
    assert(wt_uninitialize(&s,NULL)==WA_INVALIDARG && atomic_load(&s.clients)==2);
    assert(wt_uninitialize(&s,(void *)10)==0 && s.root==root && s.sti==(void *)55 && atomic_load(&s.clients)==1);
    assert(wt_uninitialize(&s,(void *)10)==0 && !s.root && !tx.items && !tx.strings && !s.sti && !atomic_load(&s.clients));
    assert(wt_command(&s,tx.driver,(void *)10,&wcap_synchronize)==WA_INVALIDARG && !tx.items);
    const uint16_t reopened_id[]={'n','e','w',0},reopened_root[]={'n','e','w','\\','R','o','o','t',0};
    assert(wt_initialize(&s,tx.driver,(void *)10,reopened_id,reopened_root,(void *)56,&out,&inner,&error)==0 && out==s.root && s.sti==(void *)56);
    root=out;
    assert(tx_same(s.device_id,"new") && tx_same(root->children[0]->full,"new\\Root\\Flatbed"));
    assert(wt_uninitialize(&s,(void *)10)==0 && !tx.items && !tx.strings && !wt_close(&s));groups++;
    s=tx_fresh();s.feeder=1;assert(tx_initialize(&s,&out)==0 && tx.items==3 && tx.attempts==9);root=out;
    assert(root->children_count==2 && tx_same(root->children[1]->full,"dev\\Root\\Feeder") && !wt_close(&s) && !tx.items && !tx.strings);groups++;
    s=tx_fresh();assert(tx_initialize(&s,&out)==0);assert(wt_command(&s,tx.driver,(void *)10,&wcap_connected)==WC_NOTIMPL);
    assert(wt_command(&s,tx.driver,NULL,&wcap_synchronize)==WA_INVALIDARG && tx.counts[TX_CREATE]==2 && tx.items==2);
    assert(wt_command(&s,tx.driver,(void *)10,&wcap_synchronize)==0 && tx.counts[TX_CREATE]==4 && tx.counts[TX_NOTIFY]==1 && tx.items==2);
    tx.fail_kind=TX_NOTIFY;tx.fail_n=2;assert(wt_command(&s,tx.driver,(void *)10,&wcap_synchronize)==0 && tx.counts[TX_NOTIFY]==2 && !wt_close(&s));groups++;
    for(unsigned fail=1;fail<=9;fail++) {
        s=tx_fresh();s.feeder=1;tx.fail_string=fail;out=(void *)1;assert(tx_initialize(&s,&out)==WA_OUTOFMEMORY && !out && !s.blocked);
        assert(!s.root && !s.sti && !tx.items && !tx.strings && !atomic_load(&s.clients));
        tx.fail_string=0;assert(tx_initialize(&s,&out)==0 && tx.items==3 && ((struct tx_item *)out)->children_count==2);assert(!wt_close(&s) && !tx.items && !tx.strings);
    }groups++;
    for(unsigned kind=TX_CREATE;kind<=TX_ADD;kind++) {
        for(unsigned fail=1;fail<=(kind==TX_CREATE?3u:2u);fail++) {
            s=tx_fresh();s.feeder=1;tx.fail_kind=kind;tx.fail_n=fail;assert(tx_initialize(&s,&out)==TX_BAD && !out && !s.blocked && !s.root && !tx.items && !tx.strings);
            tx.fail_kind=99;assert(tx_initialize(&s,&out)==0 && ((struct tx_item *)out)->children_count==2);
            assert(!wt_close(&s) && !tx.items && !tx.strings);
        }
    }
    groups++;
    for(unsigned fail=1;fail<=2;fail++) {
        s=tx_fresh();tx.fail_kind=TX_CREATE;tx.fail_n=fail;tx.dirty=1;assert(tx_initialize(&s,&out)==TX_BAD && s.blocked);
        unsigned calls=tx.counts[TX_CREATE];assert(wt_command(&s,tx.driver,(void *)10,&wcap_synchronize)==WA_UNEXPECTED && wt_close(&s)==1 && calls==tx.counts[TX_CREATE]);tx_known_cleanup(&s);
    }
    s=tx_fresh();tx.fail_string=4;tx.fail_kind=TX_UNLINK;tx.fail_n=1;
    assert(tx_initialize(&s,&out)==WA_OUTOFMEMORY && !out && s.blocked && s.root && s.sti==(void *)55);
    assert(tx.items==1 && tx.strings==2 && tx.counts[TX_RELEASE]==0 && wt_close(&s)==1);
    tx_known_cleanup(&s);groups++;
    for(unsigned fail=1;fail<=3;fail++) {
        s=tx_fresh();s.feeder=1;tx.fail_kind=TX_RELEASE;tx.fail_n=fail;int32_t hr=tx_initialize(&s,&out);
        if(fail<=2)assert(hr==WA_UNEXPECTED && s.blocked);else assert(hr==0 && wt_uninitialize(&s,(void *)10)==WA_UNEXPECTED && s.blocked && atomic_load(&s.clients)==1);
        unsigned calls=tx.counts[TX_RELEASE];assert(wt_close(&s)==1 && wt_uninitialize(&s,(void *)10)==WA_UNEXPECTED && calls==tx.counts[TX_RELEASE]);tx_known_cleanup(&s);
    }groups++;
    for(unsigned action=0;action<3;action++) {
        s=tx_fresh();assert(tx_initialize(&s,&out)==0);tx.fail_kind=TX_UNLINK;tx.fail_n=1;
        if(action==0)assert(wt_command(&s,tx.driver,(void *)10,&wcap_synchronize)==TX_BAD);
        else if(action==1)assert(wt_uninitialize(&s,(void *)10)==TX_BAD && atomic_load(&s.clients)==1);else assert(wt_close(&s)==1);
        assert(s.blocked && s.root && tx.items==2 && wt_close(&s)==1);tx_known_cleanup(&s);
    }groups++;
    s=tx_fresh();assert(tx_initialize(&s,&out)==0);tx.fail_kind=TX_CREATE;tx.fail_n=4;
    assert(wt_command(&s,tx.driver,(void *)10,&wcap_synchronize)==TX_BAD && tx.counts[TX_NOTIFY]==1 && !tx.items && !s.root && atomic_load(&s.clients)==1 && s.sti==(void *)55);
    assert(wt_command(&s,tx.driver,(void *)10,&wcap_synchronize)==0 && tx.counts[TX_NOTIFY]==2 && tx.items==2 && ((struct tx_item *)s.root)->children_count==1);
    assert(wt_uninitialize(&s,(void *)10)==0 && !tx.items && !tx.strings);groups++;
    s=tx_fresh();error=123;struct wt_item_context context={0};context.filename=tx_duplicate(&tx,tx_id);assert(wt_free_context(&s,&context)==0 && !context.filename && wt_free_context(&s,NULL)==0);
    assert(wt_lock(&s,(void *)10,&error,1)==0 && !tx.counts[TX_LOCK]);s.sti=(void *)55;assert(wt_lock(&s,(void *)10,&error,1)==0 && wt_lock(&s,(void *)10,&error,0)==0 && error==123);
    tx.fail_kind=TX_LOCK;tx.fail_n=2;assert(wt_lock(&s,(void *)10,&error,1)==TX_BAD && error==123 && wt_lock(&s,NULL,&error,1)==WA_INVALIDARG && !wt_close(&s));groups++;
    s=tx_fresh();assert(tx_initialize(&s,&out)==0);atomic_store(&s.clients,UINT32_MAX);
    assert(tx_initialize(&s,&out)==WA_UNEXPECTED && !out && atomic_load(&s.clients)==UINT32_MAX);
    assert(wt_uninitialize(&s,(void *)10)==0 && atomic_load(&s.clients)==UINT32_MAX-1 && tx.items==2);
    atomic_store(&s.clients,1);assert(wt_uninitialize(&s,(void *)10)==0);
    assert(wt_uninitialize(&s,(void *)10)==WA_INVALIDARG && !atomic_load(&s.clients) && !s.root && !tx.strings && !tx.items);groups++;
    assert(groups==12);printf("12 WIA tree groups passed; 9 string faults; synthetic services only\n");return 0;
}
