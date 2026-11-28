/* SPDX-License-Identifier: GPL-2.0-or-later. No Windows or scanner access. */
#include "scan_color_edit.h"
#include "scan_preview_edit.h"
#include "scan_edit_order.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static void vectors(void) {
    uint32_t header[2];assert(fread(header,1,8,stdin)==8 && header[0]==0x314c4f43 && header[1]<=10000);
    for(uint32_t i=0;i<header[1];i++) {
        int32_t a[13];unsigned char raw[2048],out[6144];assert(fread(a,1,sizeof(a),stdin)==sizeof(a) && a[12]>0 && a[12]<=(int32_t)sizeof(raw) && fread(raw,1,(size_t)a[12],stdin)==(size_t)a[12]);
        struct te_list edits;te_reset(&edits);assert(!te_set(&edits,0,a[8],0));for(unsigned k=0;k<3;k++)assert(!te_set(&edits,7+k,a[9+k],0));
        struct tw_page page={raw,NULL,(uint32_t)a[12],(uint32_t)a[0],(uint32_t)a[1],(uint32_t)a[2],150,150,(uint16_t)a[3]},result;
        struct spe_options options={(uint16_t)a[4],(uint16_t)a[5],(int16_t)a[6],a[7],&edits};struct tw_palette palette;
        assert(!spe_prepare(&page,&options,out,sizeof(out),&palette,&result));uint32_t fields[]={result.pixel_type,result.stride,result.bytes,palette.count};
        assert(fwrite(fields,1,sizeof(fields),stdout)==sizeof(fields) && fwrite(palette.colors,1,1024,stdout)==1024 && fwrite(out,1,result.bytes,stdout)==result.bytes);
    }
    assert(getchar()==EOF);
}
static void luts(void) {
    unsigned char table[3][256];
    for(int32_t n=-1000;n<=1000;n++)for(int32_t inv=0;inv<=1;inv++) {struct ce_levels levels={inv,n,n,n};assert(!ce_rgb_tables(&levels,table) && fwrite(table,1,sizeof(table),stdout)==sizeof(table));}
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors")) {vectors();return 0;}
    if(argc==2 && !strcmp(argv[1],"--luts")) {luts();return 0;}
    assert(argc==1);unsigned groups=0;struct te_list edits;te_reset(&edits);struct ce_levels levels={7,8,9,10},saved=levels;
    assert(!ce_read(NULL,2,&levels) && !levels.invert && !levels.red);assert(!te_add(&edits,0,1) && !te_add(&edits,7,1000) && !te_add(&edits,8,-1000) && !te_add(&edits,9,37));assert(!ce_read(&edits,3,&levels) && levels.invert==1 && levels.red==1000 && levels.green==-1000 && levels.blue==37);assert(!ce_read(&edits,1,&levels) && levels.invert==1 && !levels.red && !levels.green && !levels.blue);
    levels=saved;edits.count=33;assert(ce_read(&edits,2,&levels)==10 && !memcmp(&levels,&saved,sizeof(levels)));groups++;
    unsigned char raw[22],out[32],prior[22];for(unsigned i=0;i<22;i++)raw[i]=(unsigned char)(11*i);memcpy(prior,raw,22);memset(out,0xa5,sizeof(out));
    struct tw_page page={raw,NULL,22,3,2,11,150,150,2};levels=(struct ce_levels){1,0,0,0};assert(!ce_apply_rgb(&page,&levels,out,22) && !memcmp(raw,prior,22));for(unsigned y=0;y<2;y++)for(unsigned x=0;x<11;x++)assert(out[11*y+x]==(x<9?(unsigned char)(255-raw[11*y+x]):raw[11*y+x]));assert(out[22]==0xa5);assert(!ce_apply_rgb(&page,&levels,raw,22) && !memcmp(raw,out,22));memcpy(raw,prior,22);
    assert(ce_apply_rgb(&page,&levels,raw+1,22)==10 && !memcmp(raw,prior,22));assert(ce_apply_rgb(&page,&levels,out,21)==10);struct tw_page snapshot=page;assert(ce_apply_rgb(&page,&levels,&page,sizeof(page))==10 && !memcmp(&page,&snapshot,sizeof(page)));groups++;
    const unsigned char gray[]={0,127,255};page=(struct tw_page){gray,NULL,3,3,1,3,150,150,1};te_reset(&edits);assert(!te_add(&edits,0,1));struct spe_options options={1,2,1000,0,&edits};struct tw_palette palette;struct tw_page result;
    assert(!spe_prepare(&page,&options,out,32,&palette,&result) && result.pixel_type==3 && out[0]==128 && out[1]==255 && out[2]==255 && palette.colors[0][0]==255 && !palette.colors[255][0]);options.pixel_type=0;options.brightness=0;assert(!spe_prepare(&page,&options,out,32,&palette,&result) && !memcmp(out,gray,3) && palette.colors[0][0]==255 && !palette.colors[255][0]);
    const unsigned char rgb[]={255,0,0,0,255,0,0,0,255};page=(struct tw_page){rgb,NULL,9,3,1,9,150,150,2};options.pixel_type=1;assert(!spe_prepare(&page,&options,out,32,&palette,&result) && out[0]==191 && out[1]==96 && out[2]==223 && result.pixel_type==1);groups++;
    memset(out,0x6d,32);struct tw_palette palette_before;memset(&palette_before,0x6d,sizeof(palette_before));palette=palette_before;struct tw_page before;memset(&before,0x6d,sizeof(before));result=before;edits.count=33;assert(spe_prepare(&page,&options,out,32,&palette,&result)==10 && out[0]==0x6d && !memcmp(&palette,&palette_before,sizeof(palette)) && !memcmp(&result,&before,sizeof(result)));
    te_reset(&edits);assert(!te_add(&edits,7,1001));options.pixel_type=2;assert(spe_prepare(&page,&options,out,32,&palette,&result)==10 && out[0]==0x6d);te_reset(&edits);assert(spe_prepare(&page,&options,&edits,sizeof(edits),&palette,&result)==10);groups++;
    assert(groups==4);puts("4 inversion, channel, immutable preview and validation groups passed; synthetic only");return 0;
}
