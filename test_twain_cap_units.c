/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic containers and paths. */
#include "twain_core.h"
#include "twain_scan_settings.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct {unsigned live,allocations,fail_alloc,fail_lock;} f;
static void *allocate(void *c,uint32_t n) {(void)c;if(f.fail_alloc)return NULL;void *p=malloc(n);assert(p);f.live++;f.allocations++;return p;}
static void *lock(void *c,void *p) {(void)c;return f.fail_lock?NULL:p;}
static void unlock(void *c,void *p) {(void)c;(void)p;}
static void release(void *c,void *p) {(void)c;assert(f.live);free(p);f.live--;}
static struct tw_identity app={.id=42},identity={.id=77};
static void initialize(struct tw_source *s) {
    struct tw_backend b={NULL,NULL,NULL,NULL,allocate,lock,unlock,release};
    tw_source_initialize(s,&b,(struct tw_profile){2,150,150});assert(tw_source_enable_scan_settings(s));
    assert(!tw_source_entry(s,&app,1,3,TWC_OPENDS,&identity));
}
static uint16_t call(struct tw_source *s,uint16_t msg,struct tw_capability *c) {return tw_source_entry(s,&app,1,1,msg,c);}
static uint32_t u32(const void *p) {uint32_t v;memcpy(&v,p,4);return v;}
static uint16_t path(const char *name) {
    uint16_t value[260];size_t n=strlen(name);assert(n<260);
    for(size_t i=0;i<n;i++)value[i]=(unsigned char)name[i];
    return tw_scan_units_application_container(value,(uint32_t)n);
}
uint32_t cap_units_get(uint16_t unit,uint16_t preferred,uint16_t application,uint16_t msg,void *out) {
    struct tw_source s;initialize(&s);s.units=unit;s.units_default_container=application;
    struct tw_capability c={0x102,preferred,NULL};uint16_t result=call(&s,msg,&c);
    if(result)return UINT32_C(0xffff0000)|s.condition;
    uint32_t size=c.container==4?26:6;memcpy(out,c.handle,size);release(NULL,c.handle);
    return (uint32_t)c.container<<16|size;
}
int main(void) {
    unsigned groups=0;const char *names[]={"winword","excel","infopath","MSACCESS","mspub","outlook","powerpnt"};
    for(unsigned i=0;i<7;i++) {char name[80];snprintf(name,sizeof(name),"C:\\Apps\\%s-preview.ExE",names[i]);assert(path(name)==4);}
    assert(path("C:\\winword\\normal.exe")==5 && path("C:Excel.exe")==4 && path("C:/Apps/POWERPNT.exe")==4);
    assert(path("notexcel.exe")==5 && path(".excel")==5 && path("OUTLOOK.")==4);groups++;
    assert(tw_scan_units_application_container(NULL,0)==5 && tw_scan_units_application_container(NULL,259)==5);
    uint16_t long_path[260];for(unsigned i=0;i<260;i++)long_path[i]='x';
    assert(tw_scan_units_application_container(long_path,260)==5);
    for(unsigned i=0;i<7;i++)long_path[i]=(unsigned char)"winword"[i];
    assert(tw_scan_units_application_container(long_path,259)==5);groups++;
    unsigned char buffer[26];
    for(uint16_t unit=0;unit<6;unit++)for(uint16_t msg=1;msg<=3;msg++) {
        uint32_t r=cap_units_get(unit,5,4,msg,buffer);assert(r==(5u<<16|6u) && buffer[0]==4 && u32(buffer+2)==unit);
        r=cap_units_get(unit,4,5,msg,buffer);assert(r==(4u<<16|26u) && buffer[0]==1 && u32(buffer+2)==6 && u32(buffer+6)==unit && !u32(buffer+10));
        for(unsigned i=0;i<6;i++)assert(buffer[14+2*i]==i && !buffer[15+2*i]);
    }
    groups++;
    for(uint16_t app_container=4;app_container<=5;app_container++)for(uint16_t preferred=0;preferred<7;preferred++) {
        uint16_t expected=preferred==4 || preferred==5?preferred:app_container;
        assert(cap_units_get(3,preferred,app_container,TWC_GETDEFAULT,buffer)>>16==expected);
    }
    groups++;
    for(uint16_t preferred=4;preferred<=5;preferred++) {
        uint32_t r=cap_units_get(5,preferred,5,TWC_RESET,buffer);
        assert(r>>16==preferred && !u32(buffer+(preferred==4?6:2)));
    }
    groups++;
    struct tw_source s;initialize(&s);s.units=5;f.fail_alloc=1;
    struct tw_capability c={0x102,4,NULL};assert(call(&s,TWC_RESET,&c)==1 && !s.units && s.condition==2 && !c.handle);
    f.fail_alloc=0;s.units=4;f.fail_lock=1;c=(struct tw_capability){0x102,5,NULL};assert(call(&s,TWC_GETDEFAULT,&c)==1 && s.units==4 && s.condition==2 && !f.live);
    f.fail_lock=0;groups++;
    for(s.state=5;s.state<=7;s.state++) {
        c=(struct tw_capability){0x102,4,NULL};assert(!call(&s,TWC_GETCURRENT,&c) && u32((unsigned char *)c.handle+6)==4);release(NULL,c.handle);
        unsigned before=f.allocations;c=(struct tw_capability){0x102,4,NULL};assert(call(&s,TWC_RESET,&c)==1 && s.condition==11 && s.units==4 && f.allocations==before);
    }
    s.state=4;groups++;
    for(uint16_t unit=0;unit<6;unit++)for(uint16_t cap=0x1111;cap<=0x1112;cap++) {
        s.units=unit;c=(struct tw_capability){cap,0,NULL};assert(!call(&s,TWC_GETCURRENT,&c));uint32_t expected=u32((unsigned char *)c.handle+2);release(NULL,c.handle);
        c=(struct tw_capability){cap,4,NULL};assert(!call(&s,TWC_RESET,&c) && c.container==5 && u32((unsigned char *)c.handle+2)==expected && s.units==unit);release(NULL,c.handle);
    }
    groups++;
    struct tw_identity foreign={.id=99};s.condition=9;c=(struct tw_capability){0x102,4,NULL};unsigned before=f.allocations;
    assert(tw_source_entry(&s,&foreign,1,1,TWC_GET,&c)==1 && s.condition==9 && f.allocations==before);
    assert(!tw_source_entry(&s,&app,1,3,TWC_CLOSEDS,NULL));assert(!tw_source_entry(&s,&app,1,3,TWC_OPENDS,&identity) && !s.units);groups++;
    struct tw_source fixed;struct tw_backend b={NULL,NULL,NULL,NULL,allocate,lock,unlock,release};tw_source_initialize(&fixed,&b,(struct tw_profile){1,150,150});
    assert(!tw_source_entry(&fixed,&app,1,3,TWC_OPENDS,&identity));c=(struct tw_capability){0x102,4,NULL};assert(!call(&fixed,TWC_GET,&c) && c.container==5 && ((struct tw_onevalue *)c.handle)->type==4);release(NULL,c.handle);groups++;
    assert(!f.live && groups==10);puts("10 TWAIN unit compatibility groups passed; synthetic inputs only");return 0;
}
