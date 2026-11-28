/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_scan_settings.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

uint16_t roi_layout(const int32_t rect[4],uint16_t unit,uint16_t dpi,uint16_t state,struct tw_image_layout *out) {
    struct tw_source s;const struct tw_profile p={1,150,150};tw_source_initialize(&s,NULL,p);
    assert(tw_source_enable_scan_settings(&s));s.state=state;s.units=unit;s.profile.x_dpi=s.profile.y_dpi=dpi;
    memcpy(&s.scan_roi,rect,16);return tw_scan_layout(&s,TWC_GET,out);
}
uint16_t roi_request(const int32_t rect[4],uint16_t dpi,int32_t out[4]) {
    struct tw_source s;const struct tw_profile p={1,150,150};tw_source_initialize(&s,NULL,p);
    assert(tw_source_enable_scan_settings(&s));s.state=5;s.profile.x_dpi=s.profile.y_dpi=dpi;
    memcpy(&s.scan_roi,rect,16);struct tw_scan_request r;uint16_t cc=tw_source_scan_request(&s,&r);
    if(!cc) {out[0]=(int32_t)r.top;out[1]=(int32_t)r.left;out[2]=(int32_t)r.bottom;out[3]=(int32_t)r.right;}
    return cc;
}
static void setter(void) {
    struct tw_source s;const struct tw_profile p={1,150,150};tw_source_initialize(&s,NULL,p);
    const int32_t raw[4]={-9,-1,8510,11700};
    assert(tw_source_set_scan_size_region(NULL,raw)==10);
    assert(tw_source_set_scan_size_region(&s,NULL)==10);
    assert(tw_source_set_scan_size_region(&s,raw)==TWC_CC_CAPUNSUPPORTED);
    assert(tw_source_enable_scan_settings(&s));s.state=5;
    assert(!tw_source_set_scan_size_region(&s,raw) && !memcmp(&s.scan_roi,raw,16));
    struct tw_rect_mils saved=s.scan_roi;
    const int32_t bad[][4]={{0,0,0,10},{0,0,10,0},{0,0,15001,10},{0,0,10,15001},{-1000001,0,0,10},{0,0,1000001,10},{0,-1000001,10,0},{0,0,10,1000001}};
    for(unsigned i=0;i<sizeof(bad)/sizeof(*bad);i++)assert(tw_source_set_scan_size_region(&s,bad[i])==10 && !memcmp(&s.scan_roi,&saved,16));
    const uint16_t states[]={0,3,6,7};for(unsigned i=0;i<4;i++) {s.state=states[i];assert(tw_source_set_scan_size_region(&s,raw)==11 && !memcmp(&s.scan_roi,&saved,16));}
    s.state=5;s.acquiring=1;assert(tw_source_set_scan_size_region(&s,raw)==11);s.acquiring=0;
    s.async_pending=1;assert(tw_source_set_scan_size_region(&s,raw)==11);s.async_pending=0;
    s.held=1;assert(tw_source_set_scan_size_region(&s,raw)==11);s.held=0;
    s.uncertain=1;assert(tw_source_set_scan_size_region(&s,raw)==11);s.uncertain=0;
    assert(!memcmp(&s.scan_roi,&saved,16));
    struct tw_rect_mils strict={0,0,8501,11690};assert(tw_source_set_scan_region(&s,&strict)==10 && !memcmp(&s.scan_roi,&saved,16));
    strict=(struct tw_rect_mils){0,0,8500,11690};assert(!tw_source_set_scan_region(&s,&strict));
    int32_t out[4]={1,2,3,4};assert(!tw_scan_endpoints(raw,850,0,out) && out[0]==0 && out[1]==0 && out[2]==1169 && out[3]==850);
    assert(!tw_scan_endpoints(out,850,0,out) && out[0]==0 && out[1]==0 && out[2]==85 && out[3]==116);
    int32_t before[4];memcpy(before,out,16);
    assert(tw_scan_endpoints(NULL,850,0,out)==10 && !memcmp(before,out,16));
    assert(tw_scan_endpoints(raw,-1,0,out)==10 && !memcmp(before,out,16));
    assert(tw_scan_endpoints(raw,850,2,out)==10 && !memcmp(before,out,16));
    assert(tw_scan_endpoints(raw,850,0,NULL)==10);
    const int32_t large_negative[4]={-10,0,8500,11690};memcpy(out,before,16);
    assert(roi_request(large_negative,150,out)==10 && !memcmp(before,out,16));
    assert(!roi_request(raw,150,out) && out[0]==0 && out[1]==0 && out[2]==1169 && out[3]==850);
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--layout")) {
        int32_t input[8];while(fread(input,1,sizeof(input),stdin)==sizeof(input)) {
            struct {unsigned char before[16];struct tw_image_layout value;unsigned char after[16];} guarded;
            memset(&guarded,0xa5,sizeof(guarded));
            assert(!roi_layout(input,(uint16_t)input[4],(uint16_t)input[5],(uint16_t)input[6],&guarded.value));
            for(unsigned i=0;i<16;i++)assert(guarded.before[i]==0xa5 && guarded.after[i]==0xa5);
            assert(fwrite(&guarded.value,1,28,stdout)==28);
        }
        assert(feof(stdin) && !ferror(stdin));return 0;
    }
    if(argc==2 && (!strcmp(argv[1],"--wire") || !strcmp(argv[1],"--request"))) {
        int32_t input[6];while(fread(input,1,sizeof(input),stdin)==sizeof(input)) {
            int32_t out[4];memset(out,0xa5,16);
            if(!strcmp(argv[1],"--wire"))assert(!tw_scan_endpoints(input,input[4],(uint16_t)input[5],out));
            else {uint32_t cc=roi_request(input,150,out);assert(fwrite(&cc,4,1,stdout)==1);}
            assert(fwrite(out,1,16,stdout)==16);
        }
        assert(feof(stdin) && !ferror(stdin));return 0;
    }
    assert(argc==1);setter();puts("raw Size source publication, Layout and scan endpoint boundaries passed; no device I/O");return 0;
}
