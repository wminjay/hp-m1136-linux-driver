/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic allocation/WIA only. */
#include "wia_formats.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct {
    unsigned allocations,releases,items,live,fail_alloc,fail_alloc2,fail_release;
    uint32_t sizes[16];int32_t type,hr,category_hr;struct wa_guid category;void *active[16];unsigned events[64],nevents;
} wf_fixture;
static void *wf_allocate(void *context,uint32_t n) {
    assert(context==&wf_fixture && wf_fixture.allocations<16);unsigned at=++wf_fixture.allocations;
    wf_fixture.sizes[at-1]=n;wf_fixture.events[wf_fixture.nevents++]=n?1:2;
    if(at==wf_fixture.fail_alloc || at==wf_fixture.fail_alloc2)return NULL;
    void *p=malloc(n?n:1);assert(p);memset(p,0xa5,n?n:1);wf_fixture.active[at-1]=p;wf_fixture.live++;return p;
}
static int wf_release(void *context,void *p) {
    assert(context==&wf_fixture && p && wf_fixture.live);wf_fixture.events[wf_fixture.nevents++]=3;
    if(++wf_fixture.releases==wf_fixture.fail_release)return 1;
    for(unsigned i=0;i<wf_fixture.allocations;i++)if(wf_fixture.active[i]==p) {wf_fixture.active[i]=NULL;free(p);wf_fixture.live--;return 0;}
    assert(0);return 1;
}
static int32_t wf_item(void *context,void *p,int32_t *out) {
    assert(context==&wf_fixture && p==(void *)10);wf_fixture.items++;wf_fixture.events[wf_fixture.nevents++]=4;
    *out=wf_fixture.type;return wf_fixture.hr;
}
static int32_t wf_category(void *context,void *p,struct wa_guid *out) {
    assert(context==&wf_fixture && p==(void *)10);*out=wf_fixture.category;return wf_fixture.category_hr;
}
static struct wf_state wf_fresh(void) {
    assert(!wf_fixture.live);memset(&wf_fixture,0,sizeof(wf_fixture));
    struct wf_state s={0};s.services=(struct wf_services){&wf_fixture,wf_allocate,wf_release,wf_item,wf_category};return s;
}
static void wf_value(struct wf_state *s,void *item,int32_t flags,const struct wa_guid *guid) {
    int32_t count=99,error=123;void *out=(void *)1;
    assert(wf_get(s,item,flags,&count,&out,&error)==0 && count==1 && out==s->formats && !error);
    struct wf_info *info=out;assert(!memcmp(&info->format,guid,16) && info->tymed==2 && wf_fixture.live==1);
}
static void wf_empty(struct wf_state *s,void *item) {
    int32_t count=99,error=123;void *out=(void *)1;
    assert(wf_get(s,item,0,&count,&out,&error)==0 && !count && out && out==s->formats && !error && wf_fixture.live==1);
}
static void wf_known_fixture_cleanup(struct wf_state *s) {
    /* Only the fake allocator can establish that its failed release did not
     * free storage. Production intentionally keeps this unresolved state. */
    for(unsigned i=0;i<wf_fixture.allocations;i++)if(wf_fixture.active[i])free(wf_fixture.active[i]);
    memset(&wf_fixture,0,sizeof(wf_fixture));memset(s,0,sizeof(*s));
}
int main(void) {
    unsigned groups=0;struct wf_state s=wf_fresh();int32_t count=99,error=123;void *out=(void *)1;
    assert(wf_get(NULL,NULL,0,&count,&out,&error)==WA_INVALIDARG);
    assert(wf_get(&s,NULL,0,NULL,&out,&error)==WA_INVALIDARG && wf_get(&s,NULL,0,&count,NULL,&error)==WA_INVALIDARG && wf_get(&s,NULL,0,&count,&out,NULL)==WA_INVALIDARG);
    assert(count==99 && error==123 && out==(void *)1 && !wf_fixture.allocations);groups++;
    wf_value(&s,NULL,(int32_t)0x80000000u,&wa_format_bmp);assert(!wf_fixture.items && wf_fixture.sizes[0]==160 && wf_fixture.sizes[1]==20);
    assert(!wf_close(&s) && !wf_close(&s) && !wf_fixture.live);groups++;
    const int32_t types[]={0,1,2,3,8,INT32_MIN,INT32_MAX};
    for(unsigned i=0;i<sizeof(types)/sizeof(types[0]);i++) {
        s=wf_fresh();wf_fixture.type=types[i];wf_value(&s,(void *)10,-1,(types[i]&1)?&wa_format_bmp:&wf_format_undefined);assert(wf_fixture.items==1 && !wf_close(&s));
    }groups++;
    s=wf_fresh();wf_fixture.type=0x82007;wf_fixture.category=wa_category_flatbed;
    assert(wf_get(&s,(void *)10,0,&count,&out,&error)==0 && count==2 && !error && wf_fixture.sizes[1]==40);
    struct wf_info *image_formats=out;
    assert(wa_guid_equal(&image_formats[0].format,&wa_format_bmp) && image_formats[0].tymed==2);
    assert(wa_guid_equal(&image_formats[1].format,&wa_format_raw) && image_formats[1].tymed==2);
    wf_fixture.category_hr=WA_INVALIDARG;
    wf_value(&s,(void *)10,0,&wa_format_bmp);assert(!wf_close(&s));
    groups++;
    s=wf_fresh();wf_fixture.type=1;wf_fixture.hr=1;wf_value(&s,(void *)10,7,&wa_format_bmp);assert(!wf_close(&s));groups++;
    s=wf_fresh();wf_fixture.type=1;wf_fixture.hr=(int32_t)0x80004005u;wf_empty(&s,(void *)10);
    assert(wf_fixture.allocations==1 && wf_fixture.sizes[0]==0 && !wf_close(&s));groups++;
    s=wf_fresh();wf_fixture.fail_alloc=1;wf_empty(&s,NULL);assert(wf_fixture.sizes[1]==0 && !wf_close(&s));groups++;
    s=wf_fresh();wf_fixture.fail_alloc=2;count=99;out=(void *)1;error=123;
    assert(wf_get(&s,NULL,0,&count,&out,&error)==WA_OUTOFMEMORY && !count && !out && !error && !wf_fixture.live && !s.temporary && !wf_close(&s));groups++;
    s=wf_fresh();wf_fixture.fail_alloc=1;wf_fixture.fail_alloc2=2;
    assert(wf_get(&s,NULL,0,&count,&out,&error)==WA_OUTOFMEMORY && wf_fixture.sizes[1]==0 && !wf_fixture.live && !wf_close(&s));groups++;
    s=wf_fresh();wf_value(&s,NULL,0,&wa_format_bmp);unsigned events=wf_fixture.nevents;wf_fixture.type=0;
    wf_value(&s,(void *)10,0,&wf_format_undefined);assert(wf_fixture.events[events]==3 && wf_fixture.events[events+1]==4 && wf_fixture.items==1);
    struct wf_info *borrowed=s.formats;count=99;out=(void *)1;
    assert(wf_get(&s,NULL,0,NULL,&out,&error)==WA_INVALIDARG && s.formats==borrowed && out==(void *)1 && count==99 && !wf_close(&s));groups++;
    s=wf_fresh();wf_value(&s,NULL,0,&wa_format_bmp);wf_fixture.fail_release=2;
    assert(wf_get(&s,NULL,0,&count,&out,&error)==WA_UNEXPECTED && !count && !out && !error && s.blocked && wf_fixture.live==1 && wf_fixture.allocations==2);
    unsigned releases=wf_fixture.releases;assert(wf_get(&s,NULL,0,&count,&out,&error)==WA_UNEXPECTED && wf_close(&s)==1 && releases==wf_fixture.releases);
    wf_known_fixture_cleanup(&s);groups++;
    s=wf_fresh();wf_fixture.fail_release=1;
    assert(wf_get(&s,NULL,0,&count,&out,&error)==WA_UNEXPECTED && !count && !out && !error && s.blocked && s.formats && s.temporary && wf_fixture.live==2);
    releases=wf_fixture.releases;assert(wf_close(&s)==1 && wf_get(&s,NULL,0,&count,&out,&error)==WA_UNEXPECTED && releases==wf_fixture.releases);
    wf_known_fixture_cleanup(&s);groups++;
    s=wf_fresh();wf_value(&s,NULL,0,&wa_format_bmp);wf_fixture.fail_release=2;
    assert(wf_close(&s)==1 && s.blocked && s.formats && wf_fixture.live==1);releases=wf_fixture.releases;
    assert(wf_close(&s)==1 && releases==wf_fixture.releases);wf_known_fixture_cleanup(&s);groups++;
    assert(groups==13);printf("13 WIA format groups passed; synthetic services only\n");return 0;
}
