/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_size_edit.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static void edits(void) {
    uint32_t count;assert(fread(&count,4,1,stdin)==1 && count<1000000);
    for(uint32_t i=0;i<count;i++) {
        uint32_t mode;struct tz_input in;double physical[2];struct ts_rect bounds,tracker,out;struct tz_result result;
        assert(fread(&mode,4,1,stdin)==1 && mode<2 && fread(&in,64,1,stdin)==1 && fread(physical,8,2,stdin)==2 && fread(&bounds,16,1,stdin)==1 && fread(&tracker,16,1,stdin)==1);
        assert(!(mode?tz_edit_physical(&in,physical,&result):tz_edit(&in,&result)));out=tracker;
        if(result.accepted)assert(!ts_numeric_resize(&bounds,&tracker,result.tracker,&out));
        assert(fwrite(&result,64,1,stdout)==1 && fwrite(&out,16,1,stdout)==1);
    }
    assert(getchar()==EOF);
}
static void trackers(void) {
    uint32_t count;assert(fread(&count,4,1,stdin)==1 && count<1000000);
    for(uint32_t i=0;i<count;i++) {
        struct ts_rect b,t,out;double factor[2];uint32_t mins[2];
        assert(fread(&b,16,1,stdin)==1 && fread(&t,16,1,stdin)==1 && fread(factor,8,2,stdin)==2 && fread(mins,4,2,stdin)==2);
        assert(!ts_numeric_resize(&b,&t,factor,&out));if(!mins[0] || !mins[1])assert(!ts_minimum(&b,mins,mins+1));
        assert(fwrite(&out,16,1,stdout)==1 && fwrite(mins,4,2,stdout)==2);
    }
    assert(getchar()==EOF);
}
static void ratios(void) {
    uint32_t count;assert(fread(&count,4,1,stdin)==1 && count<1000000);
    for(uint32_t i=0;i<count;i++) {
        uint32_t in[4];double out;assert(fread(in,4,4,stdin)==4 && !tz_scaled_ratio(in[0],in[1],in[2],(uint16_t)in[3],&out));assert(fwrite(&out,8,1,stdout)==1);
    }
    assert(getchar()==EOF);
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--edits")) {edits();return 0;}
    if(argc==2 && !strcmp(argv[1],"--trackers")) {trackers();return 0;}
    if(argc==2 && !strcmp(argv[1],"--ratios")) {ratios();return 0;}
    assert(argc==1);struct ts_rect b={0,0,162,286},t={1,1,161,285},out;double factor[2]={.5,.5};
    assert(!ts_numeric_resize(&b,&t,factor,&out) && out.left==1 && out.top==1 && out.right==81 && out.bottom==143);
    factor[0]=factor[1]=0;assert(!ts_numeric_resize(&b,&t,factor,&out) && !out.right && !out.bottom);
    struct ts_rect prior=out;factor[0]=1000001;assert(ts_numeric_resize(&b,&t,factor,&out)==10 && !memcmp(&out,&prior,16));
    double ratio=0;assert(!tz_scaled_ratio(2001,3003,50,0,&ratio) && ratio==1001.0/1502.0);double saved=ratio;
    assert(tz_scaled_ratio(1,1,1,0,&ratio)==10 && ratio==saved);
    struct tz_input in={0,0,0,150,{0,0,8500,11690},0,0,0,0,2.0/3.0,8.51,11.69};double physical[]={8.5,11.0+0xb0a3/65536.0};struct tz_result result;
    assert(!tz_edit_physical(&in,physical,&result) && result.accepted && result.region.right==8510);
    struct tz_result old=result;physical[0]=0;assert(tz_edit_physical(&in,physical,&result)==10 && !memcmp(&result,&old,64));
    puts("original numeric tracker resize, no-preview physical bounds and retained mils ratio passed; synthetic only");return 0;
}
