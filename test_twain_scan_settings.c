/* SPDX-License-Identifier: GPL-2.0-or-later. No device or vendor code. */
#include "twain_core.h"
#include "twain_scan_settings.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct {unsigned allocated,freed,live,fail_alloc,fail_lock,last_bytes;} memory;
static void *allocate(void *c,uint32_t n) {(void)c;if(memory.fail_alloc)return NULL;void *p=malloc(n);assert(p);memory.allocated++;memory.live++;memory.last_bytes=n;return p;}
static void *lock(void *c,void *p) {(void)c;return memory.fail_lock?NULL:p;}
static void unlock(void *c,void *p) {(void)c;(void)p;}
static void release(void *c,void *p) {(void)c;assert(memory.live);memory.live--;memory.freed++;free(p);}
static struct tw_identity app={.id=42},identity={.id=77};
static uint16_t call(struct tw_source *s,uint32_t dg,uint16_t dat,uint16_t msg,void *p) {return tw_source_entry(s,&app,dg,dat,msg,p);}
static void open_source(struct tw_source *s) {
    const struct tw_backend b={NULL,NULL,NULL,NULL,allocate,lock,unlock,release};const struct tw_profile p={2,150,150};
    tw_source_initialize(s,&b,p);assert(tw_source_enable_scan_settings(s));assert(call(s,1,3,TWC_OPENDS,&identity)==0);
}
static uint16_t condition(struct tw_source *s) {struct tw_status status;assert(call(s,1,8,1,&status)==0 && !status.reserved);return status.condition;}
static uint32_t value(struct tw_source *s,uint16_t cap,uint16_t msg,uint16_t expected_type) {
    struct tw_capability c={cap,0,NULL};assert(call(s,1,1,msg,&c)==0 && c.handle);
    unsigned char *p=c.handle;uint16_t type;memcpy(&type,p,2);assert(type==expected_type);
    uint32_t result=0;if(c.container==5)memcpy(&result,p+2,4);
    else {assert(c.container==4);uint32_t count,current;memcpy(&count,p+2,4);memcpy(&current,p+6,4);assert(current<count);
        unsigned size=type==7?4:2;memcpy(&result,p+14+size*current,size);}
    release(NULL,c.handle);return result;
}
static uint16_t set(struct tw_source *s,uint16_t cap,uint16_t type,uint32_t item) {
    struct tw_onevalue v={type,item};struct tw_capability c={cap,5,&v};unsigned freed=memory.freed;
    uint16_t result=call(s,1,1,TWC_SET,&c);assert(memory.freed==freed);return result;
}
static uint32_t read32(const void *p) {uint32_t v;memcpy(&v,p,4);return v;}
static uint16_t read16(const void *p) {uint16_t v;memcpy(&v,p,2);return v;}
static struct tw_fix fix(uint32_t mils) {uint32_t raw=(mils*65536+500)/1000;struct tw_fix f={(int16_t)(raw>>16),(uint16_t)raw};return f;}
static struct tw_image_layout region(uint32_t left,uint32_t top,uint32_t right,uint32_t bottom) {
    struct tw_image_layout l={{fix(left),fix(top),fix(right),fix(bottom)},77,88,99};return l;
}
int main(void) {
    unsigned groups=0;struct tw_source s;open_source(&s);
    assert(sizeof(struct tw_frame)==16 && sizeof(struct tw_image_layout)==28);
    assert(value(&s,0x101,TWC_GETCURRENT,1)==2 && value(&s,0x1118,TWC_GETCURRENT,7)==150 && value(&s,0x112b,TWC_GETCURRENT,1)==24);
    assert(!tw_source_enable_scan_settings(&s));groups++;
    struct tw_capability cap={0x1118,0,NULL};assert(call(&s,1,1,TWC_GET,&cap)==0 && cap.container==4);
    unsigned char *items=cap.handle;assert(memory.last_bytes==58 && read16(items)==7 && read32(items+2)==11 && read32(items+6)==2 && read32(items+10)==2);
    const uint32_t dpi[]={75,100,150,200,300,600,1200,2400,4800,9600,19200};for(unsigned i=0;i<11;i++)assert(read32(items+14+4*i)==dpi[i]);release(NULL,cap.handle);
    cap.cap=0x101;cap.handle=NULL;assert(call(&s,1,1,TWC_GET,&cap)==0 && cap.container==4);
    items=cap.handle;assert(memory.last_bytes==22 && read16(items)==1 && read32(items+2)==4 && read32(items+6)==2 && read32(items+10)==2 && read16(items+14)==0 && read16(items+16)==1 && read16(items+18)==2 && read16(items+20)==3);release(NULL,cap.handle);groups++;
    assert(set(&s,0x1118,7,300)==0 && value(&s,0x1119,TWC_GETCURRENT,7)==300 && value(&s,0x1118,TWC_GETDEFAULT,7)==300);
    assert(set(&s,0x1119,7,600)==0 && value(&s,0x1118,TWC_GETCURRENT,7)==600);
    assert(value(&s,0x1118,TWC_RESET,7)==150 && s.profile.x_dpi==150 && s.profile.y_dpi==600);
    assert(value(&s,0x1119,TWC_RESET,7)==150 && s.profile.y_dpi==150);groups++;
    assert(set(&s,0x101,4,1)==0 && value(&s,0x112b,TWC_GETCURRENT,1)==24 && value(&s,0x101,TWC_GETDEFAULT,1)==1);
    assert(value(&s,0x101,TWC_RESET,1)==2 && value(&s,0x112b,TWC_GETCURRENT,1)==24);
    assert(set(&s,0x101,4,1)==0 && set(&s,0x112b,4,24)==0 && s.profile.pixel_type==2);groups++;
    for(unsigned i=0;i<5;i++) {
        const uint32_t invalid[]={0,123,2401,0x00010096u,0xffff};
        assert(set(&s,0x1118,7,invalid[i])==1 && condition(&s)==10 && s.profile.x_dpi==150 && s.profile.y_dpi==150);
    }
    assert(set(&s,0x101,4,0)==0 && value(&s,0x112b,TWC_GETCURRENT,1)==24);
    assert(set(&s,0x101,4,2)==0);
    assert(!set(&s,0x101,4,3) && s.profile.pixel_type==3 && s.bit_depth==24);
    assert(set(&s,0x101,4,4)==1 && condition(&s)==10);assert(!set(&s,0x101,4,2));groups++;
    struct tw_image_layout l={0};assert(call(&s,2,TWC_IMAGE_LAYOUT,TWC_GET,&l)==0);
    assert(l.frame.left.whole==0 && l.frame.left.fraction==1 && l.frame.right.whole==8 && l.frame.right.fraction==32769);
    assert(l.document==1 && l.page==1 && l.number==1);
    l=region(500,250,2500,2250);assert(call(&s,2,TWC_IMAGE_LAYOUT,TWC_SET,&l)==0 && l.document==77);
    struct tw_scan_request request;assert(tw_source_scan_request(&s,&request)==0 && request.top==25 && request.left==50 && request.bottom==225 && request.right==250);
    assert(request.pixel_type==2 && request.dpi==150 && request.pixel_capacity==8u*1024*1024);groups++;
    /* Native selection metadata commits atomically in configurable states.
     * The original divides each mil coordinate by ten, truncating positive
     * values independently rather than rounding a selected width. */
    struct tw_rect_mils initial=s.scan_roi,chosen={1009,2009,3019,5029};
    assert(!tw_source_set_scan_region(&s,&chosen) && !tw_source_scan_request(&s,&request));
    assert(request.left==100 && request.top==200 && request.right==301 && request.bottom==502);
    for(unsigned flag=0;flag<8;flag++) {assert(!tw_source_set_scan_orientation(&s,(uint16_t)flag) && !tw_source_scan_request(&s,&request));assert(request.left==100 && request.top==200 && request.right==301 && request.bottom==502 && s.orientation==flag);}
    assert(tw_source_set_scan_orientation(&s,8)==10 && s.orientation==7);assert(!tw_source_set_scan_orientation(&s,0));
    struct tw_rect_mils bad=chosen;bad.right=8501;assert(tw_source_set_scan_region(&s,&bad)==10 && !memcmp(&s.scan_roi,&chosen,sizeof(chosen)));
    assert(tw_source_set_scan_region(&s,NULL)==10 && !memcmp(&s.scan_roi,&chosen,sizeof(chosen)));
    s.state=5;s.callback_busy=1;assert(!tw_source_set_scan_region(&s,&initial));s.callback_busy=0;
    const unsigned busy_states[]={3,6,7};for(unsigned i=0;i<3;i++) {s.state=(uint16_t)busy_states[i];assert(tw_source_set_scan_region(&s,&chosen)==11 && !memcmp(&s.scan_roi,&initial,sizeof(initial)));}
    s.state=5;s.acquiring=1;assert(tw_source_set_scan_region(&s,&chosen)==11);s.acquiring=0;s.async_pending=1;assert(tw_source_set_scan_region(&s,&chosen)==11);s.async_pending=0;s.held=1;assert(tw_source_set_scan_region(&s,&chosen)==11);s.held=0;s.uncertain=1;assert(tw_source_set_scan_region(&s,&chosen)==11);s.uncertain=0;s.state=4;
    for(unsigned mil=0;mil<11690;mil++) {chosen=(struct tw_rect_mils){0,mil,8500,11690};assert(!tw_source_set_scan_region(&s,&chosen));assert(!tw_source_scan_request(&s,&request) && request.top==mil/10);}
    chosen=(struct tw_rect_mils){101,101,109,109};assert(!tw_source_set_scan_region(&s,&chosen));struct tw_scan_request preserved=request;assert(tw_source_scan_request(&s,&request)==10 && !memcmp(&request,&preserved,sizeof(request)));assert(!tw_source_set_scan_region(&s,&initial));
    struct tw_rect_mils saved=s.scan_roi;assert(set(&s,0x1118,7,300)==0);
    assert(call(&s,2,TWC_IMAGE_LAYOUT,TWC_GETDEFAULT,&l)==0 && l.frame.right.whole==2550 && l.frame.right.fraction==1 && l.frame.bottom.whole==3507);
    assert(call(&s,2,TWC_IMAGE_LAYOUT,TWC_RESET,&l)==0 && !memcmp(&s.scan_roi,&saved,sizeof(saved)));
    assert(call(&s,2,TWC_IMAGE_LAYOUT,TWC_GET,&l)==0 && l.frame.left.whole==0 && l.frame.left.fraction==32769);groups++;
    l=region(0,0,8501,11690);assert(call(&s,2,TWC_IMAGE_LAYOUT,TWC_SET,&l)==1 && condition(&s)==10);
    assert(!memcmp(&s.scan_roi,&saved,sizeof(saved)) && l.frame.right.whole==8 && l.frame.right.fraction==32769);
    l=region(0,0,8500,11690);l.frame.left.whole=-1;
    assert(call(&s,2,TWC_IMAGE_LAYOUT,TWC_SET,&l)==1 && condition(&s)==10 && !memcmp(&s.scan_roi,&saved,sizeof(saved)));
    l=region(0,0,1000,1000);l.frame.left.whole=-1;l.frame.left.fraction=65535;
    assert(call(&s,2,TWC_IMAGE_LAYOUT,TWC_SET,&l)==0 && s.scan_roi.left==0);groups++;
    for(uint32_t top=0;top<11690;top++) {
        l=region(0,top,8500,11690);assert(call(&s,2,TWC_IMAGE_LAYOUT,TWC_SET,&l)==0);
        assert(s.scan_roi.top==top && call(&s,2,TWC_IMAGE_LAYOUT,TWC_GET,&l)==0);
        assert(call(&s,2,TWC_IMAGE_LAYOUT,TWC_SET,&l)==0 && s.scan_roi.top==top);
    }
    l=region(0,0,100,100);assert(call(&s,2,TWC_IMAGE_LAYOUT,TWC_SET,&l)==0);
    for(unsigned i=0;i<11;i++) {assert(set(&s,0x1118,7,dpi[i])==0);assert(tw_source_scan_request(&s,&request)==0 && request.dpi==(dpi[i]>1200?1200:dpi[i]) && request.output_dpi==dpi[i] && request.bottom==10 && request.right==10);}
    /* Reserve the physical Gray8/RGB intermediate separately from the enlarged
     * output. Reject impossible output rows before touching an allocation. */
    l=region(0,0,1000,1000);assert(!call(&s,2,TWC_IMAGE_LAYOUT,TWC_SET,&l));
    assert(!set(&s,0x1118,7,2400) && !tw_source_scan_request(&s,&request));
    assert(request.pixel_capacity==8u*1024*1024 && request.frame_capacity==8u*1024*1024 && request.source_capacity==24u*1024*1024);
    assert(!tw_source_set_scan_edit(&s,6,50) && !tw_source_scan_request(&s,&request));
    assert(request.dpi==1200 && request.output_dpi==2400 && request.source_capacity==8u*1024*1024);
    assert(!tw_source_set_scan_edit(&s,6,150) && !tw_source_scan_request(&s,&request) && request.source_capacity==40u*1024*1024);
    struct tw_scan_request scale_saved=request;assert(!tw_source_set_scan_edit(&s,6,600));
    assert(tw_source_scan_request(&s,&request)==2 && !memcmp(&request,&scale_saved,sizeof(request)));
    assert(tw_source_set_scan_edit(&s,6,0)==10 && tw_source_set_scan_edit(&s,6,-1)==10);
    const struct te_list duplicate_scale={3,{{6,100},{6,50},{6,600}}};
    assert(!tw_source_set_scan_edits(&s,&duplicate_scale) && !tw_source_scan_request(&s,&request) && request.source_capacity==8u*1024*1024);
    assert(!tw_source_set_scan_edit(&s,6,100));
    assert(!set(&s,0x101,4,0) && !set(&s,0x1118,7,19200) && !tw_source_scan_request(&s,&request));
    assert(request.dpi==1200 && request.output_dpi==19200 && request.pixel_capacity==8u*1024*1024 && request.source_capacity==48u*1024*1024);
    assert(!set(&s,0x101,4,1));struct tw_scan_request unchanged=request;
    assert(tw_source_scan_request(&s,&request)==2 && !memcmp(&request,&unchanged,sizeof(request)));
    assert(!set(&s,0x101,4,2));
    l=region(0,0,3414,3500);assert(!call(&s,2,TWC_IMAGE_LAYOUT,TWC_SET,&l));
    assert(!set(&s,0x102,4,3) && !call(&s,2,TWC_IMAGE_LAYOUT,TWC_GET,&l));
    assert(read32(&l.frame.right)==0xccce000c); /* Original low32 rounding wrap. */
    assert(!set(&s,0x102,4,0));
    l=region(0,0,8500,11690);assert(call(&s,2,TWC_IMAGE_LAYOUT,TWC_SET,&l)==0);
    assert(tw_source_scan_request(&s,&request)==2);assert(set(&s,0x1118,7,600)==0 && tw_source_scan_request(&s,&request)==2);
    assert(set(&s,0x101,4,1)==0 && tw_source_scan_request(&s,&request)==0 && request.pixel_capacity==40u*1024*1024 && request.frame_capacity==16u*1024*1024);groups++;
    s.state=5;assert(set(&s,0x1118,7,150)==1 && condition(&s)==11 && s.profile.x_dpi==600);
    l=region(0,0,1000,1000);assert(call(&s,2,TWC_IMAGE_LAYOUT,TWC_SET,&l)==1 && condition(&s)==11);
    assert(call(&s,2,TWC_IMAGE_LAYOUT,TWC_GET,&l)==0);s.state=7;
    assert(call(&s,2,TWC_IMAGE_LAYOUT,TWC_GET,&l)==1 && condition(&s)==11);s.state=4;groups++;
    cap.cap=0x1005;cap.handle=NULL;assert(call(&s,1,1,TWC_GET,&cap)==0 && read32((unsigned char *)cap.handle+2)==17);release(NULL,cap.handle);
    cap=(struct tw_capability){0x1111,0,NULL};assert(call(&s,1,1,TWC_QUERYSUPPORT,&cap)==1 && !cap.handle && condition(&s)==0);
    assert(set(&s,0x1111,7,8)==1 && condition(&s)==13);
    uint32_t width=value(&s,0x1111,TWC_GET,7);struct tw_fix physical;memcpy(&physical,&width,4);assert(physical.whole==8 && physical.fraction==32769);
    cap.cap=0x1118;cap.handle=NULL;memory.fail_alloc=1;assert(call(&s,1,1,TWC_GET,&cap)==1 && condition(&s)==2 && !cap.handle);memory.fail_alloc=0;
    memory.fail_lock=1;assert(call(&s,1,1,TWC_GET,&cap)==1 && condition(&s)==2 && !memory.live);memory.fail_lock=0;groups++;
    assert(call(&s,1,3,TWC_CLOSEDS,NULL)==0);assert(call(&s,1,3,TWC_OPENDS,&identity)==0);
    assert(s.profile.pixel_type==2 && s.profile.x_dpi==150 && s.profile.y_dpi==150 && s.scan_roi.left==0 && s.scan_roi.right==8500 && !s.orientation);
    assert(!memory.live && memory.allocated==memory.freed);groups++;
    assert(groups==12);puts("12 TWAIN scan settings groups passed; no device I/O");return 0;
}
