/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_crop.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
_Static_assert(sizeof(struct sc_crop_plan)==52,"crop plan ABI");
static void guards(const unsigned char *p,uint32_t n) {for(unsigned i=0;i<16;i++)assert(p[i]==0xa5 && p[n+16+i]==0xa5);}
static void vectors(void) {
    uint32_t input[11];
    while(fread(input,1,sizeof(input),stdin)==sizeof(input)) {
        uint32_t width=input[0],height=input[1],pixel=input[2],dpi=input[3],mode=input[4],stride=input[10],bytes=stride*height;
        assert(pixel<=3 && width && height && bytes<=16000000);unsigned char *storage=malloc(bytes+32),*before=malloc(bytes);assert(storage && before);memset(storage,0xa5,bytes+32);assert(fread(storage+16,1,bytes,stdin)==bytes);memcpy(before,storage+16,bytes);
        struct tw_page p={storage+16,(void *)(uintptr_t)0x1136,bytes,width,height,stride,(uint16_t)dpi,(uint16_t)dpi,(uint16_t)pixel};
        struct sc_crop_rect rect;memcpy(&rect,input+6,16);
        struct {unsigned char before[16];struct sc_crop_plan value;unsigned char after[16];} plan;
        memset(&plan,0xa5,sizeof(plan));uint32_t cc=mode?sc_crop_mils_plan(&p,&rect,&plan.value):sc_crop_pixels_plan(&p,&rect,&plan.value);
        assert(fwrite(&cc,4,1,stdout)==1 && fwrite(&plan.value,1,52,stdout)==52);
        for(unsigned i=0;i<16;i++)assert(plan.before[i]==0xa5 && plan.after[i]==0xa5);
        if(cc) {
            for(unsigned i=0;i<52;i++)assert(((unsigned char *)&plan.value)[i]==0xa5);
            struct tw_page unchanged;memset(&unchanged,0xa5,sizeof(unchanged));struct tw_page saved=unchanged;
            assert((mode?sc_crop_mils(&p,&rect,storage+16,bytes,&unchanged):sc_crop_pixels(&p,&rect,storage+16,bytes,&unchanged))==cc && !memcmp(&saved,&unchanged,sizeof(saved)));
            assert(!memcmp(before,storage+16,bytes));
        } else {
            unsigned char *output=malloc(plan.value.bytes+32);assert(output);memset(output,0xa5,plan.value.bytes+32);
            struct tw_page result;assert(!(mode?sc_crop_mils(&p,&rect,output+16,plan.value.bytes,&result):sc_crop_pixels(&p,&rect,output+16,plan.value.bytes,&result)));
            assert(result.data==output+16 && result.lease==p.lease && result.width==plan.value.width && result.height==plan.value.height && result.stride==plan.value.stride && result.bytes==plan.value.bytes && result.pixel_type==pixel && result.x_dpi==dpi && result.y_dpi==dpi);
            uint32_t logical=pixel==0?(result.width+7)/8:result.width*(pixel==2?3u:1u);
            for(uint32_t y=0;y<result.height;y++) {
                assert(fwrite(output+16+y*result.stride,1,logical,stdout)==logical);
                for(uint32_t x=logical;x<result.stride;x++)assert(output[16+y*result.stride+x]==0);
            }
            guards(output,plan.value.bytes);assert(!memcmp(before,storage+16,bytes));
            struct tw_page in_place=p;assert(!(mode?sc_crop_mils(&in_place,&rect,storage+16,bytes,&in_place):sc_crop_pixels(&in_place,&rect,storage+16,bytes,&in_place)));
            assert(in_place.bytes==result.bytes && in_place.stride==result.stride && !memcmp(in_place.data,result.data,result.bytes));free(output);
        }
        guards(storage,bytes);free(before);free(storage);
    }
    assert(feof(stdin) && !ferror(stdin));
}
static void receiver(void) {
    uint32_t input[8];while(fread(input,1,32,stdin)==32) {
        struct sc_crop_rect defaults;memcpy(&defaults,input+4,16);struct sc_crop_rect out;
        assert(!sc_crop_receiver(input[0],input[2],input[3],&defaults,&out));assert(fwrite(&out,1,16,stdout)==16);
        assert(!sc_crop_receiver(input[0],input[2],input[3],&defaults,&defaults) && !memcmp(&out,&defaults,16));
    }
    assert(feof(stdin) && !ferror(stdin));
}
static void boundary(void) {
    unsigned char input[128],output[128];memset(input,0x96,sizeof(input));memset(output,0xa5,sizeof(output));
    struct tw_page p={input,(void *)(uintptr_t)0x1136,32,8,4,8,150,300,1};struct sc_crop_rect rect={1,1,7,3};
    struct sc_crop_plan plan;memset(&plan,0xa5,sizeof(plan));struct sc_crop_plan old_plan=plan;struct tw_page out;memset(&out,0xa5,sizeof(out));struct tw_page old_out=out;
    assert(sc_crop_pixels_plan(NULL,&rect,&plan)==10 && !memcmp(&plan,&old_plan,sizeof(plan)));
    assert(sc_crop_pixels_plan(&p,NULL,&plan)==10 && !memcmp(&plan,&old_plan,sizeof(plan)));
    assert(sc_crop_pixels_plan(&p,&rect,NULL)==10);
    assert(sc_crop_pixels_plan(&p,&rect,(struct sc_crop_plan *)(void *)input)==10 && input[0]==0x96);
    assert(sc_crop_pixels(&p,&rect,output,11,&out)==10 && !memcmp(&old_out,&out,sizeof(out)) && output[0]==0xa5);
    assert(sc_crop_pixels(&p,&rect,input+1,127,&out)==10 && !memcmp(&old_out,&out,sizeof(out)) && input[1]==0x96);
    assert(sc_crop_pixels(&p,&rect,output,sizeof(output),(struct tw_page *)(void *)(output+1))==10 && output[0]==0xa5);
    struct tw_page bad=p;bad.stride=0;assert(sc_crop_pixels_plan(&bad,&rect,&plan)==10 && !memcmp(&plan,&old_plan,sizeof(plan)));
    bad=p;bad.bytes++;assert(sc_crop_pixels_plan(&bad,&rect,&plan)==10);
    bad=p;bad.x_dpi=0;assert(sc_crop_mils_plan(&bad,&rect,&plan)==10);
    struct sc_crop_rect negative={-1,0,8,4};assert(sc_crop_pixels_plan(&p,&negative,&plan)==1 && !memcmp(&plan,&old_plan,sizeof(plan)));
    assert(!sc_crop_mils_plan(&p,&negative,&plan) && plan.pixels.left==0 && plan.pixels.right==1 && plan.pixels.bottom==1);
    struct sc_crop_rect huge={0,0,1000001,4};assert(sc_crop_mils_plan(&p,&huge,&plan)==10);
    struct sc_crop_rect defaults={0,0,8500,11690},value={1,2,3,4},saved=value;
    assert(sc_crop_receiver(0,1,150,&defaults,&value)==10 && !memcmp(&saved,&value,16));
    assert(sc_crop_receiver(1,1,0,&defaults,&value)==10 && !memcmp(&saved,&value,16));
    assert(sc_crop_receiver(1,1,150,NULL,&value)==10 && !memcmp(&saved,&value,16));
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors")) {vectors();return 0;}
    if(argc==2 && !strcmp(argv[1],"--receiver")) {receiver();return 0;}
    assert(argc==1);boundary();puts("original crop pixels, packed tails and receiver geometry passed; no device I/O");return 0;
}
