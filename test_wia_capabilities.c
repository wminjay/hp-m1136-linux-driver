/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic allocators/resources. */
#include "wia_capabilities.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static const char *cx_texts[]={"Device connected","Device disconnected","This event is sent when the device is initially connected to the computer","This event is sent when the device is disconnected from the computer","WIA item tree updated","This event is sent when the WIA item tree is updated by other clients","WIA Synchronize command","This command instrcuts the driver to rebuild its driver item tree"};
static struct {
    unsigned allocations,releases,live,loads,fail_alloc,fail_release,table_fail,scratch_fail,missing_id,long_id,long_length,max_capacity;
    void *active[128];uint32_t sizes[128];
} cx;
static int cx_equal(const uint16_t *p,const char *s) {unsigned i=0;for(;s[i];i++)if(p[i]!=(unsigned char)s[i])return 0;return !p[i];}
static int32_t cx_resource_text(uint32_t id,uint16_t *out,int32_t capacity) {
    assert(id>=200 && id<=207 && capacity>0);const char *s=cx_texts[id-200];int32_t i=0;
    for(;s[i] && i<capacity-1;i++)out[i]=(unsigned char)s[i];
    out[i]=0;return i;
}
static void *cx_allocate(void *context,uint32_t n) {
    assert(context==&cx && n && cx.allocations<128);unsigned at=++cx.allocations;cx.sizes[at-1]=n;
    if(at==cx.fail_alloc || (cx.table_fail && n==10*sizeof(struct wcap_info)) || (cx.scratch_fail && n==2082))return NULL;
    void *p=malloc(n);assert(p);memset(p,0xa5,n);cx.active[at-1]=p;cx.live++;return p;
}
static int cx_release(void *context,void *p) {
    assert(context==&cx && p && cx.live);if(++cx.releases==cx.fail_release)return 1;
    for(unsigned i=0;i<cx.allocations;i++)if(cx.active[i]==p) {free(p);cx.active[i]=NULL;cx.live--;return 0;}
    assert(0);return 1;
}
static int32_t cx_load(void *context,uint32_t id,uint16_t *out,int32_t capacity) {
    assert(context==&cx);cx.loads++;if((unsigned)capacity>cx.max_capacity)cx.max_capacity=(unsigned)capacity;
    if(id==cx.missing_id) {out[0]=0;return 0;}
    if(id==cx.long_id) {
        unsigned n=cx.long_length<(unsigned)capacity?cx.long_length:(unsigned)capacity-1;
        for(unsigned i=0;i<n;i++)out[i]='Z';
        out[n]=0;return (int32_t)n;
    }
    return cx_resource_text(id,out,capacity);
}
static struct wcap_state cx_fresh(void) {
    assert(!cx.live);memset(&cx,0,sizeof(cx));struct wcap_state s={0};s.services=(struct wcap_services){&cx,cx_allocate,cx_release,cx_load};return s;
}
static int32_t cx_get(struct wcap_state *s,int32_t flags,int32_t *count,void **out,int32_t *error) {return wcap_get(s,(void *)0x123,flags,count,out,error);}
static void cx_check(struct wcap_info *a,unsigned n) {
    const struct wa_guid *ids[]={&wcap_disconnected,&wcap_tree_updated,&wcap_connected,&wcap_synchronize};const unsigned names[]={201,204,200,206},descriptions[]={203,205,202,207};
    assert(n==4);
    for(unsigned i=0;i<4;i++) {
        assert(a[i].guid && !memcmp(a[i].guid,ids[i],16) && a[i].flags==(i<3?1u:0u));
        assert(cx_equal(a[i].name,cx_texts[names[i]-200]) && cx_equal(a[i].description,cx_texts[descriptions[i]-200]) && cx_equal(a[i].icon,i<3?"sti.dll,-1001":"sti.dll,-2000"));
    }
}
static void cx_known_cleanup(struct wcap_state *s) {
    /* The fake knows failed release kept storage. Production does not recover. */
    for(unsigned i=0;i<cx.allocations;i++)if(cx.active[i])free(cx.active[i]);
    memset(&cx,0,sizeof(cx));memset(s,0,sizeof(*s));
}
int main(void) {
    unsigned groups=0;struct wcap_state s=cx_fresh();int32_t count=99,error=123;void *out=(void *)1;
    assert(wcap_get(NULL,NULL,0,&count,&out,&error)==WA_INVALIDARG);
    assert(cx_get(&s,3,NULL,&out,&error)==WA_INVALIDARG && cx_get(&s,3,&count,NULL,&error)==WA_INVALIDARG && cx_get(&s,3,&count,&out,NULL)==WA_INVALIDARG);
    assert(count==99 && error==123 && out==(void *)1 && !cx.allocations);groups++;
    assert(wcap_get(&s,NULL,3,&count,&out,&error)==0 && count==4 && error==123 && cx.allocations==25 && cx.loads==8 && cx.live==17);cx_check(out,4);
    unsigned allocations=cx.allocations,loads=cx.loads;
    assert(cx_get(&s,2,&count,&out,&error)==0 && count==3 && out==s.entries);
    assert(cx_get(&s,1,&count,&out,&error)==0 && count==1 && out==s.entries+3 && error==123 && cx.allocations==allocations && cx.loads==loads);
    assert(!wcap_close(&s) && !wcap_close(&s) && !cx.live && cx.releases==25);groups++;
    s=cx_fresh();out=(void *)1;count=99;assert(cx_get(&s,0,&count,&out,&error)==0 && count==99 && out==(void *)1 && error==123 && s.count==4);
    assert(cx_get(&s,(int32_t)0x80000003u,&count,&out,&error)==0 && count==4 && cx.allocations==25);cx_check(out,4);assert(!wcap_close(&s));groups++;
    for(unsigned fail=1;fail<=25;fail++) {
        s=cx_fresh();cx.fail_alloc=fail;out=(void *)1;count=99;
        int32_t hr=cx_get(&s,3,&count,&out,&error);assert(hr==0 || hr==WA_OUTOFMEMORY);assert(!s.blocked && error==123);
        if(hr<0)assert(count==99 && out==(void *)1);
        unsigned cached=s.count;cx.fail_alloc=0;
        assert(cx_get(&s,3,&count,&out,&error)==0 && count==(int32_t)(cached?cached:4) && error==123);
        assert(!wcap_close(&s) && !cx.live);
    }groups++;
    s=cx_fresh();cx.fail_alloc=8;out=(void *)1;count=99;
    assert(cx_get(&s,3,&count,&out,&error)==WA_OUTOFMEMORY && s.count==1 && count==99 && out==(void *)1);
    cx.fail_alloc=0;allocations=cx.allocations;assert(cx_get(&s,3,&count,&out,&error)==0 && count==1 && cx.allocations==allocations && !memcmp(s.entries[0].guid,&wcap_connected,16));assert(!wcap_close(&s));groups++;
    s=cx_fresh();cx.fail_alloc=7;assert(cx_get(&s,3,&count,&out,&error)==0 && count==3 && !memcmp(s.entries[0].guid,&wcap_disconnected,16) && !memcmp(s.entries[2].guid,&wcap_synchronize,16));assert(!wcap_close(&s) && !cx.live);groups++;
    s=cx_fresh();cx.table_fail=1;assert(cx_get(&s,3,&count,&out,&error)==0 && !count && !out && !s.count && !cx.live);
    cx.table_fail=0;assert(cx_get(&s,3,&count,&out,&error)==0 && count==4);cx_check(out,4);assert(!wcap_close(&s));groups++;
    s=cx_fresh();cx.missing_id=200;assert(cx_get(&s,3,&count,&out,&error)==0 && count==4 && !s.entries[2].name[0] && cx_equal(s.entries[2].description,cx_texts[2]));assert(!wcap_close(&s));groups++;
    s=cx_fresh();cx.long_id=200;cx.long_length=4000;assert(cx_get(&s,3,&count,&out,&error)==0 && cx.max_capacity==4096);
    for(unsigned i=0;i<259;i++)assert(s.entries[2].name[i]=='Z');
    for(unsigned i=259;i<262;i++)assert(!s.entries[2].name[i]);
    assert(!wcap_close(&s));
    s=cx_fresh();cx.long_id=200;cx.long_length=70000;assert(cx_get(&s,3,&count,&out,&error)==0 && !s.entries[2].name[0] && cx.max_capacity==32768 && !wcap_close(&s));groups++;
    s=cx_fresh();cx.scratch_fail=1;assert(cx_get(&s,3,&count,&out,&error)==0 && count==4 && !cx.loads);
    for(unsigned i=0;i<4;i++)assert(!s.entries[i].name[0] && !s.entries[i].description[0] && s.entries[i].icon[0]);
    assert(!wcap_close(&s));groups++;
    for(unsigned fail=1;fail<=25;fail++) {
        s=cx_fresh();cx.fail_release=fail;out=(void *)1;count=99;int32_t hr=cx_get(&s,3,&count,&out,&error);
        if(fail<=8)assert(hr==WA_UNEXPECTED && s.blocked && count==99 && out==(void *)1);
        else assert(hr==0 && wcap_close(&s)==1 && s.blocked);
        unsigned releases=cx.releases;assert(cx_get(&s,3,&count,&out,&error)==WA_UNEXPECTED && wcap_close(&s)==1 && releases==cx.releases && error==123);
        cx_known_cleanup(&s);
    }groups++;
    s=cx_fresh();cx.long_id=200;cx.long_length=4000;cx.fail_release=1;out=(void *)1;count=99;
    assert(cx_get(&s,3,&count,&out,&error)==WA_UNEXPECTED && s.blocked && s.pending && s.scratch && s.replacement && s.scratch!=s.replacement && !s.count && cx.live==7);
    unsigned releases=cx.releases;assert(wcap_close(&s)==1 && releases==cx.releases);cx_known_cleanup(&s);groups++;
    assert(groups==12);printf("12 WIA capability groups passed; 25 allocation and 25 release faults; synthetic services only\n");return 0;
}
