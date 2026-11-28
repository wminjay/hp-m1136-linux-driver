/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_preview_edit.h"
#include "scan_edit_order.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static void run(void) {
    const unsigned char raw[8]={0,127,255,0xee,16,128,240,0xee};unsigned char out[32];struct tw_palette palette;struct tw_page result;
    struct tw_page page={raw,NULL,8,3,2,4,150,150,1};struct spe_options o={0,2,0,0,NULL};struct spe_layout plan;
    assert(!spe_plan(&page,&o,&plan) && plan.pixel_type==3 && plan.stride==3 && plan.bytes==6);
    assert(!spe_prepare(&page,&o,out,sizeof(out),&palette,&result) && result.pixel_type==3 && !result.lease && palette.count==256);
    assert(!memcmp(out,"\0\177\377\020\200\360",6));
    for(unsigned i=0;i<256;i++)for(unsigned c=0;c<4;c++)assert(palette.colors[i][c]==(c==3?0:i>=127?255:0));
    unsigned char saved[6];memcpy(saved,out,6);o.brightness=1000;assert(!spe_prepare(&page,&o,out,sizeof(out),&palette,&result));o.brightness=0;assert(!spe_prepare(&page,&o,out,sizeof(out),&palette,&result) && !memcmp(saved,out,6) && !memcmp(raw,"\0\177\377\356\020\200\360\356",8));
    o=(struct spe_options){1,2,1000,0,NULL};assert(!spe_prepare(&page,&o,out,sizeof(out),&palette,&result) && result.pixel_type==1 && out[0]==128 && out[1]==255);
    o=(struct spe_options){3,2,0,0,NULL};assert(!spe_prepare(&page,&o,out,sizeof(out),&palette,&result) && result.pixel_type==2 && result.bytes==18 && !palette.count);
    for(unsigned i=0;i<6;i++)for(unsigned c=0;c<3;c++)assert(out[3*i+c]==raw[(i/3)*4+i%3]);
    const unsigned char rgb[]={255,0,0,0,255,0,0,0,255};struct tw_page color={rgb,NULL,9,3,1,9,150,150,2};o=(struct spe_options){1,2,0,0,NULL};assert(!spe_prepare(&color,&o,out,sizeof(out),&palette,&result) && out[0]==64 && out[1]==159 && out[2]==32);
    o=(struct spe_options){1,0,1000,-1000,NULL};assert(!spe_prepare(&page,&o,out,sizeof(out),&palette,&result) && result.pixel_type==3 && !memcmp(out,saved,6));
    for(unsigned i=0;i<256;i++)assert(palette.colors[i][0]==palette.colors[0][0]);
    memset(out,0x6d,sizeof(out));struct tw_palette sentinel;memset(&sentinel,0x6d,sizeof(sentinel));palette=sentinel;struct tw_page before;memset(&before,0x6d,sizeof(before));result=before;
    o.brightness=1001;assert(spe_prepare(&page,&o,out,sizeof(out),&palette,&result)==10 && !memcmp(&palette,&sentinel,sizeof(palette)) && !memcmp(&result,&before,sizeof(result)) && out[0]==0x6d);
    o.brightness=0;assert(spe_prepare(&page,&o,(void *)raw,6,&palette,&result)==10);assert(spe_prepare(&page,&o,out,5,&palette,&result)==10);assert(spe_prepare(&page,&o,&palette,sizeof(palette),&palette,&result)==10);
    struct te_list edits;te_reset(&edits);assert(!te_add(&edits,3,1));o.edits=&edits;
    assert(spe_prepare(&page,&o,out,sizeof(out),&palette,&result)==13 && out[0]==0x6d && !memcmp(&palette,&sentinel,sizeof(palette)) && !memcmp(&result,&before,sizeof(result)));o.edits=NULL;
    page.bytes--;assert(spe_plan(&page,&o,&plan)==10);page.bytes++;page.pixel_type=0;assert(spe_plan(&page,&o,&plan)==10);page.pixel_type=1;page.height=0;assert(spe_plan(&page,&o,&plan)==10);
    puts("5 immutable preview, palette, conversion, recomputation and validation groups passed; synthetic only");
}
static void vectors(void) {
    uint32_t header[2];assert(fread(header,1,sizeof(header),stdin)==sizeof(header) && header[0]==UINT32_C(0x31565053) && header[1]<=10000);
    for(uint32_t i=0;i<header[1];i++) {
        int32_t a[9];unsigned char raw[2048],out[6144];assert(fread(a,1,sizeof(a),stdin)==sizeof(a) && a[8]>0 && a[8]<=(int32_t)sizeof(raw) && fread(raw,1,(size_t)a[8],stdin)==(size_t)a[8]);
        struct tw_page page={raw,NULL,(uint32_t)a[8],(uint32_t)a[0],(uint32_t)a[1],(uint32_t)a[2],150,150,(uint16_t)a[3]},result;struct spe_options options={(uint16_t)a[4],(uint16_t)a[5],(int16_t)a[6],a[7],NULL};struct tw_palette palette;
        assert(!spe_prepare(&page,&options,out,sizeof(out),&palette,&result));uint32_t fields[]={result.pixel_type,result.stride,result.bytes,palette.count};
        assert(fwrite(fields,1,sizeof(fields),stdout)==sizeof(fields) && fwrite(palette.colors,1,1024,stdout)==1024 && fwrite(out,1,result.bytes,stdout)==result.bytes);
    }
    assert(fgetc(stdin)==EOF);
}
int main(int argc,char **argv) {if(argc==2 && !strcmp(argv[1],"--vectors"))vectors();else {assert(argc==1);run();}return 0;}
