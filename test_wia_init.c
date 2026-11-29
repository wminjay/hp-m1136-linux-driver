/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic WIA property services. */
#include "wia_init_win32.h"
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#define II_BAD ((int32_t)0x80004005u)
static struct {
    int32_t flags,fail_hr;struct wt_item_context private;struct wa_guid derived_category;
    const uint16_t *frame;unsigned steps,fail_at,heap_live,heap_fail,free_fail,strings,string_attempts,string_fail,phase,count;
    void *heap;uint16_t *texts[32];uint32_t ids[64];uint16_t names[64][64],values[64][64];
    struct wa_variant variants[64];struct wi_info info[64];struct wa_guid guids[64];int32_t lists[64][7];unsigned item_refs;
} ii;
static int ii_owned(const uint16_t *p) {for(unsigned i=0;i<32;i++)if(p && ii.texts[i]==p)return 1;return 0;}
static uint16_t *ii_duplicate(void *c,const uint16_t *p) {
    assert(c==&ii && p);if(++ii.string_attempts==ii.string_fail)return NULL;
    unsigned n=0;while(p[n])n++;uint16_t *out=malloc((n+1)*2);assert(out);memcpy(out,p,(n+1)*2);unsigned i=0;while(i<32 && ii.texts[i])i++;assert(i<32);ii.texts[i]=out;ii.strings++;return out;
}
static void ii_free_string(void *c,uint16_t *p) {assert(c==&ii && p && ii.strings);for(unsigned i=0;i<32;i++)if(ii.texts[i]==p) {ii.texts[i]=NULL;ii.strings--;free(p);return;}assert(0);}
static int32_t ii_step(void) {return ++ii.steps==ii.fail_at?ii.fail_hr:0;}
static void *ii_allocate(void *c,uint32_t n) {assert(c==&ii && !ii.heap_live && n);if(ii.heap_fail)return NULL;ii.heap=malloc(n);assert(ii.heap);memset(ii.heap,0xa5,n);ii.heap_live=1;return ii.heap;}
static int ii_release(void *c,void *p) {assert(c==&ii && ii.heap_live && p==ii.heap);if(ii.free_fail)return 1;free(p);ii.heap=NULL;ii.heap_live=0;return 0;}
static int32_t ii_long(void *c,void *item,uint32_t id,int32_t *out) {assert(c==&ii && item==(void *)10 && id==0x1005);int32_t hr=ii_step();if(!hr)*out=ii.flags;return hr;}
static int32_t ii_type(void *c,void *item,int32_t *out) {assert(c==&ii && item==(void *)10);int32_t hr=ii_step();if(!hr)*out=ii.flags;return hr;}
static int32_t ii_private(void *c,void *item,struct wt_item_context **out) {assert(c==&ii && item==(void *)10);int32_t hr=ii_step();if(!hr)*out=&ii.private;return hr;}
static int32_t ii_derived(void *c,void *item,void **out) {assert(c==&ii && item==(void *)10);int32_t hr=ii_step();if(!hr)*out=(void *)30;return hr;}
static int32_t ii_guid(void *c,void *item,uint32_t id,struct wa_guid *out) {assert(c==&ii && item==(void *)30 && id==0x101d);int32_t hr=ii_step();if(!hr)*out=ii.derived_category;return hr;}
static int32_t ii_string(void *c,void *item,uint32_t id,uint16_t **out) {assert(c==&ii && item==(void *)10 && id==0x1002 && out && !*out);int32_t hr=ii_step();if(hr)return hr;*out=ii_duplicate(c,ii.frame);return *out?0:WA_OUTOFMEMORY;}
static void ii_upper(void *c,uint16_t *p,uint32_t n) {assert(c==&ii);for(uint32_t i=0;i<n;i++)if(p[i]>='a' && p[i]<='z')p[i]=(uint16_t)(p[i]-'a'+'A');}
static void ii_copy(uint16_t *to,const uint16_t *from) {unsigned n=0;while(from[n]) {assert(n<63);to[n]=from[n];n++;}to[n]=0;}
static int32_t ii_names(void *c,void *item,uint32_t n,uint32_t *ids,const uint16_t **names) {
    assert(c==&ii && item==(void *)10 && !ii.phase && n && n<64);ii.phase=1;ii.count=n;
    for(unsigned i=0;i<n;i++) {ii.ids[i]=ids[i];ii_copy(ii.names[i],names[i]);for(unsigned j=0;j<i;j++)assert(ids[i]!=ids[j]);}
    return ii_step();
}
static int32_t ii_values(void *c,void *item,uint32_t n,const struct wa_propspec *spec,const struct wa_variant *v) {
    assert(c==&ii && item==(void *)10 && ii.phase==1 && n==ii.count);ii.phase=2;
    for(unsigned i=0;i<n;i++) {
        assert(spec[i].kind==1 && spec[i].value.id==ii.ids[i] && !v[i].reserved[0] && !v[i].reserved[1] && !v[i].reserved[2]);ii.variants[i]=v[i];
        if(v[i].type==8)ii_copy(ii.values[i],v[i].value.string);
        else if(v[i].type==72)ii.guids[i]=*v[i].value.guid;
        else if(v[i].type==0x1011) {assert(v[i].value.array.count==3);for(unsigned j=0;j<3;j++)assert(((unsigned char *)v[i].value.array.data)[j]==8);}
        else assert(v[i].type==3);
    }
    return ii_step();
}
static int32_t ii_attributes(void *c,void *item,uint32_t n,const struct wa_propspec *spec,const struct wi_info *info) {
    assert(c==&ii && item==(void *)10 && ii.phase==2 && n==ii.count);ii.phase=3;
    for(unsigned i=0;i<n;i++) {
        assert(spec[i].value.id==ii.ids[i] && info[i].type==ii.variants[i].type && !info[i].reserved);ii.info[i]=info[i];
        if(info[i].type==3 && ((info[i].flags&0x20) || ii.ids[i]==0x100d || ii.ids[i]==0x100e)) {
            assert(info[i].valid.list.count>0 && info[i].valid.list.count<=7);
            memcpy(ii.lists[i],info[i].valid.list.values,(size_t)info[i].valid.list.count*4);
        }
        if(info[i].type==72 && (info[i].flags&0x20)) {
            int flatbed=wa_guid_equal(&ii.private.category,&wa_category_flatbed);
            assert(info[i].valid.guids.count==(flatbed?2:1) && !memcmp(&info[i].valid.guids.nominal,&ii.guids[i],16) && !memcmp(info[i].valid.guids.values,&ii.guids[i],16));
            if(flatbed)assert(wa_guid_equal(&info[i].valid.guids.values[1],&wa_format_raw));
        }
    }
    return ii_step();
}
static const struct wi_services ii_services={&ii,ii_allocate,ii_release,ii_duplicate,ii_free_string,ii_long,ii_type,ii_private,ii_derived,ii_guid,ii_string,ii_upper,ii_names,ii_values,ii_attributes};
static struct wi_state ii_fresh(int32_t flags,const struct wa_guid *category) {
    assert(!ii.strings && !ii.heap_live && !ii.item_refs);memset(&ii,0,sizeof(ii));ii.flags=flags;ii.fail_hr=II_BAD;ii.frame=u"Frame1";if(category)ii.private.category=ii.derived_category=*category;ii.private.initialized=99;struct wi_state s={0};s.services=ii_services;return s;
}
static int32_t ii_run(struct wi_state *s,int32_t *error,int ready) {return wi_initialize(s,(void *)10,(int32_t)0xf0000001u,error,ready);}
static unsigned ii_at(uint32_t id) {for(unsigned i=0;i<ii.count;i++)if(ii.ids[i]==id)return i;assert(0);return 0;}
static int ii_text(const uint16_t *a,const uint16_t *b) {while(*a && *a==*b) {a++;b++;}return *a==*b;}
static void ii_basic_scan(void) {
    assert(ii.count==39 && ii.phase==3 && ii.variants[ii_at(0x1803)].value.integer==75 && ii.info[ii_at(0x1803)].valid.list.count==7);
    assert(ii.variants[ii_at(0x1011)].value.integer==1912 && ii.info[ii_at(0x1011)].flags==9);
    const int32_t dpi[]={75,100,150,200,300,600,1200};assert(!memcmp(ii.lists[ii_at(0x1803)],dpi,sizeof(dpi)));
    assert(ii.variants[ii_at(0x1807)].value.integer==637 && ii.variants[ii_at(0x1808)].value.integer==876 && ii.variants[ii_at(0x1007)].value.integer==3 && ii.variants[ii_at(0x1008)].value.integer==24);
    assert(ii.variants[ii_at(0x1815)].value.integer==8500 && ii.variants[ii_at(0x1816)].value.integer==11690 && ii.variants[ii_at(0x100d)].value.integer==3 && ii.variants[ii_at(0x100e)].value.integer==8);
    assert(ii.info[ii_at(0x1805)].valid.range.max==636 && ii.info[ii_at(0x1807)].valid.range.min==1 && ii.info[ii_at(0x180a)].valid.range.min==-1000 && ii.info[ii_at(0x180a)].valid.range.max==1000);
    assert(!memcmp(&ii.guids[ii_at(0x1009)],&wa_format_bmp,16) && ii.info[ii_at(0x100a)].flags==0x23 && ii_text(ii.values[ii_at(0x101b)],u"BMP"));
}
int main(void) {
    unsigned groups=0;int32_t error=123;struct wi_state s=ii_fresh(8,NULL);
    assert(wi_initialize(&s,NULL,0,&error,1)==WA_INVALIDARG && error==(int32_t)0x8021000bu && !ii.steps);
    assert(wi_initialize(&s,(void *)10,0,NULL,1)==WA_INVALIDARG && !ii.steps);groups++;
    error=123;assert(ii_run(&s,&error,1)==0 && error==123 && ii.count==4 && ii.phase==3 && !ii.heap_live && !ii.strings);
    assert(ii.ids[0]==0x101d && ii.ids[1]==0xc0e && ii.variants[1].value.integer==2 && ii.variants[ii_at(0xc0f)].value.integer==3 && ii_text(ii.values[ii_at(0x402)],u"N/A"));groups++;
    s=ii_fresh(0x82007,&wa_category_flatbed);assert(ii_run(&s,&error,1)==0 && !ii.private.initialized && !ii.heap_live && !ii.strings);ii_basic_scan();assert(ii.variants[ii_at(0xc24)].value.integer==1);groups++;
    s=ii_fresh(0x82003,&wa_category_feeder);assert(ii_run(&s,&error,1)==0 && ii.count==44 && ii.variants[ii_at(0x1803)].value.integer==300 && ii.info[ii_at(0x1803)].valid.list.count==1 && ii.variants[ii_at(0x1807)].value.integer==2550 && ii.variants[ii_at(0x1808)].value.integer==4200 && ii.variants[ii_at(0x1816)].value.integer==14000 && ii.variants[ii_at(0xc10)].value.integer==32 && ii.variants[ii_at(0xc19)].value.integer==100);groups++;
    const uint16_t *frames[]={u"Frame1",u"Frame2",u"Frame3",u"Frame4"};const int32_t x[]={36,36,37,37},y[]={27,221,418,614},height[]={167,167,167,172};
    for(unsigned i=0;i<4;i++) {s=ii_fresh(0x82003,&wi_category_film);ii.frame=frames[i];assert(ii_run(&s,&error,1)==0 && ii.count==38 && ii.variants[ii_at(0x1805)].value.integer==x[i] && ii.variants[ii_at(0x1806)].value.integer==y[i] && ii.variants[ii_at(0x1808)].value.integer==height[i] && ii.info[ii_at(0x1808)].valid.range.max==876-y[i] && ii.info[ii_at(0x1813)].valid.range.max==height[i]);}
    s=ii_fresh(0x82003,&wi_category_film);ii.frame=u"Other";assert(ii_run(&s,&error,1)==0 && ii.count==39 && ii.variants[ii_at(0xc20)].value.integer==0);groups++;
    s=ii_fresh(2,&wa_category_file);assert(ii_run(&s,&error,1)==0 && ii.count==10 && ii_text(ii.values[ii_at(0x101b)],u"UNDEFINED"));
    const uint16_t *files[]={u"a.bmp",u"path.a/name.tif",u"nodot",u".hidden",u"a.",u"dir.ext/name"},*extensions[]={u"BMP",u"TIF",u"",u"",u"",u"EXT/NAME"};
    for(unsigned i=0;i<6;i++) {s=ii_fresh(2,&wa_category_file);ii.private.filename=(uint16_t *)files[i];assert(ii_run(&s,&error,1)==0 && ii.count==10 && ii_text(ii.values[ii_at(0x101b)],extensions[i]));}groups++;
    s=ii_fresh(4,&wa_category_folder);assert(ii_run(&s,&error,1)==0 && ii.count==9 && ii.variants[ii_at(0xc24)].value.integer==1);
    s=ii_fresh(0x1004,&wa_category_folder);ii.private.reserved=39;assert(ii_run(&s,&error,1)==0 && ii.count==4 && ii.variants[ii_at(0x101f)].value.integer==39);groups++;
    s=ii_fresh(0x4002,&wa_category_file);assert(ii_run(&s,&error,1)==0 && ii.count==1);
    s=ii_fresh(0x4004,&wa_category_folder);assert(ii_run(&s,&error,1)==0 && ii.count==2);
    s=ii_fresh(0x4004,&wa_category_flatbed);assert(ii_run(&s,&error,1)==WA_INVALIDARG && error==(int32_t)0x8021000bu && !ii.heap_live);groups++;
    for(unsigned failure=1;failure<=9;failure++) {
        s=ii_fresh(0x82007,&wa_category_flatbed);ii.fail_at=failure;error=123;int32_t hr=ii_run(&s,&error,1);
        if(failure==2 || failure==5 || failure==6)assert(hr==0 && error==123);else assert(hr==II_BAD && error==(int32_t)0x80210001u);
        assert(!ii.heap_live && !ii.strings && !s.blocked);
    }groups++;
    s=ii_fresh(8,NULL);ii.heap_fail=1;assert(ii_run(&s,&error,1)==WA_OUTOFMEMORY && !ii.phase);
    s=ii_fresh(8,NULL);ii.string_fail=1;assert(ii_run(&s,&error,1)==WA_OUTOFMEMORY && !ii.heap_live && !ii.strings && !ii.phase);
    s=ii_fresh(0x82007,&wa_category_flatbed);assert(ii_run(&s,&error,0)==WA_INVALIDARG && !ii.heap_live && !ii.phase);groups++;
    assert(!memcmp(&wa_category_auto,&wi_category_film,16));
    s=ii_fresh(0,NULL);error=123;assert(ii_run(&s,&error,1)==0 && error==123 && !ii.phase && !ii.heap_live);
    s=ii_fresh(0x4002,&wa_category_file);ii.fail_at=3;error=123;assert(ii_run(&s,&error,1)==0 && error==123 && !ii.phase);groups++;
    s=ii_fresh(8,NULL);ii.free_fail=1;assert(ii_run(&s,&error,1)==WA_UNEXPECTED && s.blocked && ii.heap_live && !ii.strings && ii.phase==3);
    unsigned steps=ii.steps;assert(ii_run(&s,&error,1)==WA_UNEXPECTED && wi_close(&s)==1 && steps==ii.steps);free(ii.heap);ii.heap_live=0;ii.heap=NULL;memset(&s,0,sizeof(s));groups++;
    assert(groups==12);printf("12 WIA initialization groups passed; root, flatbed, feeder, film, file and folder; synthetic services only\n");return 0;
}
