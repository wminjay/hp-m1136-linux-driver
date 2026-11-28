/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic data; no OS/device I/O. */
#include "twain_core.h"
#include "twain_scan_settings.h"
#include "twain_dib.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct {unsigned live,fail_alloc,fail_lock;} f;
static void *allocate(void *c,uint32_t n) {(void)c;if(f.fail_alloc)return NULL;void *p=malloc(n);assert(p);f.live++;return p;}
static void *lock(void *c,void *p) {(void)c;return f.fail_lock?NULL:p;}
static void unlock(void *c,void *p) {(void)c;(void)p;}
static void release(void *c,void *p) {(void)c;assert(f.live);f.live--;free(p);}
static struct tw_identity app={.id=42},identity={.id=77};
static uint16_t call(struct tw_source *s,unsigned msg,void *p) {return tw_source_entry(s,&app,1,1,(uint16_t)msg,p);}
static uint16_t set(struct tw_source *s,int32_t value) {struct tw_onevalue v={7,(uint32_t)value};struct tw_capability c={0x1101,5,&v};return call(s,TWC_SET,&c);}
static int32_t get(struct tw_source *s,unsigned msg) {
    struct tw_capability c={0x1101,0,NULL};assert(!call(s,msg,&c) && c.container==5);
    struct tw_onevalue *v=c.handle;assert(v->type==4);
    int32_t result;memcpy(&result,&v->item,4);release(NULL,c.handle);return result;
}
static uint16_t condition(struct tw_source *s) {struct tw_status status;assert(!tw_source_entry(s,&app,1,8,TWC_GET,&status));return status.condition;}
static void put(void *p,uint32_t value) {memcpy(p,&value,4);}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"vectors")) {
        unsigned char table[256];
        for(int b=-1000;b<=1000;b++) {
            const uint16_t modes[3][2]={{2,0},{1,2},{0,0}};
            for(unsigned i=0;i<3;i++) {
                assert(!tw_brightness_table(modes[i][0],modes[i][1],(int16_t)b,table));
                assert(fwrite(table,1,256,stdout)==256);
            }
        }
        return 0;
    }
    assert(argc==1);
    unsigned groups=0;struct tw_source s;const struct tw_backend backend={NULL,NULL,NULL,NULL,allocate,lock,unlock,release};
    tw_source_initialize(&s,&backend,(struct tw_profile){2,150,150});assert(tw_source_enable_scan_settings(&s));
    assert(!tw_source_entry(&s,&app,1,3,TWC_OPENDS,&identity));
    assert(!get(&s,TWC_GET) && !get(&s,TWC_GETCURRENT) && !get(&s,TWC_GETDEFAULT));
    struct tw_capability query={0x1101,0,NULL};assert(call(&s,TWC_QUERYSUPPORT,&query)==1 && !query.handle && !condition(&s));groups++;
    for(int32_t b=-1000;b<=1000;b++) {
        assert(!set(&s,b) && get(&s,TWC_GETCURRENT)==b && get(&s,TWC_GETDEFAULT)==b);
        struct tw_scan_request request;assert(!tw_source_scan_request(&s,&request) && request.brightness==b && !request.xfer_mech);
    }
    groups++;
    assert(!set(&s,-500));const int32_t invalid[]={-1001,1001,INT32_MIN,INT32_MAX,65535,0x0000fc18};
    for(unsigned i=0;i<sizeof(invalid)/sizeof(*invalid);i++)assert(set(&s,invalid[i])==1 && condition(&s)==10 && s.brightness==-500);
    groups++;
    unsigned char enumeration[54]={0};uint16_t type=4;memcpy(enumeration,&type,2);put(enumeration+2,2);put(enumeration+6,1);
    int16_t items[2]={100,-700};memcpy(enumeration+14,items,4);struct tw_capability cap={0x1101,4,enumeration};
    assert(!call(&s,TWC_SET,&cap) && s.brightness==-700);put(enumeration+6,2);
    assert(call(&s,TWC_SET,&cap)==1 && condition(&s)==10 && s.brightness==-700);
    put(enumeration+6,0);put(enumeration+2,21);assert(call(&s,TWC_SET,&cap)==1 && condition(&s)==10);groups++;
    type=3;memcpy(enumeration,&type,2);put(enumeration+2,1);enumeration[14]=128;
    assert(!call(&s,TWC_SET,&cap) && s.brightness==-128);
    type=5;memcpy(enumeration,&type,2);assert(call(&s,TWC_SET,&cap)==1 && condition(&s)==10 && s.brightness==-128);groups++;
    f.fail_lock=1;assert(set(&s,300)==1 && condition(&s)==2 && s.brightness==-128);f.fail_lock=0;
    cap=(struct tw_capability){0x1101,2,enumeration};assert(call(&s,TWC_SET,&cap)==1 && condition(&s)==10);groups++;
    f.fail_alloc=1;cap=(struct tw_capability){0x1101,0,NULL};assert(call(&s,TWC_RESET,&cap)==1 && condition(&s)==2 && !cap.handle && !s.brightness);
    f.fail_alloc=0;assert(!set(&s,350) && !get(&s,TWC_RESET) && !s.brightness);groups++;
    assert(!set(&s,-200));for(s.state=5;s.state<=7;s.state++) {
        assert(get(&s,TWC_GETCURRENT)==-200 && get(&s,TWC_GETDEFAULT)==-200);
        assert(set(&s,100)==1 && condition(&s)==11 && s.brightness==-200);
    }
    s.state=4;struct tw_scan_request first,second;assert(!tw_source_scan_request(&s,&first));
    assert(!set(&s,200) && !tw_source_scan_request(&s,&second) && first.brightness==-200 && second.brightness==200);
    assert(!tw_source_entry(&s,&app,1,3,TWC_CLOSEDS,NULL) && !tw_source_entry(&s,&app,1,3,TWC_OPENDS,&identity) && !s.brightness);groups++;
    unsigned char table[256];assert(!tw_brightness_table(1,2,500,table) && table[0]==64 && table[255]==255);
    assert(!tw_brightness_table(2,2,500,table) && table[0]==128);
    assert(!tw_brightness_table(1,2,-1000,table) && table[255]==127);
    assert(!tw_brightness_table(1,0,-1000,table) && table[255]==1);
    assert(!tw_brightness_table(2,2,-4,table) && table[0]==0 && table[255]==255);groups++;
    unsigned char source[16]={0,126,128,255,0xe7,0xe7,255,129,254,0,0xe7,0xe7},out[16];
    struct tw_page page={source,&f,12,4,2,6,150,150,1};memset(out,0xa5,sizeof(out));
    assert(!tw_brightness_apply(&page,out,12,500,2));
    const unsigned char expected[12]={64,190,192,255,0xe7,0xe7,255,193,255,64,0xe7,0xe7};
    assert(!memcmp(out,expected,12) && source[0]==0 && out[12]==0xa5);
    assert(!tw_brightness_apply(&page,source,12,500,2) && !memcmp(source,expected,12));groups++;
    memset(out,0xa5,sizeof(out));assert(tw_brightness_apply(&page,out,11,0,2)==10 && out[0]==0xa5);
    assert(tw_brightness_apply(&page,source+1,12,0,2)==10);
    assert(tw_brightness_apply(&page,out,12,-1001,2)==10 && out[0]==0xa5);
    assert(tw_brightness_table(0,3,0,out)==10 && out[0]==0xa5);groups++;
    uint16_t threshold=999;assert(!tw_brightness_threshold(-1000,&threshold) && threshold==255);
    assert(!tw_brightness_threshold(0,&threshold) && threshold==127);
    assert(!tw_brightness_threshold(1000,&threshold) && threshold==0);
    assert(tw_brightness_threshold(1001,&threshold)==10 && threshold==0);groups++;
    assert(!tw_source_entry(&s,&app,1,3,TWC_CLOSEDS,NULL) && !f.live && groups==12);
    puts("12 TWAIN brightness groups passed; synthetic pixels only");return 0;
}
