/* SPDX-License-Identifier: GPL-2.0-or-later. Owned color records only. */
#include "scan_edit_color.h"
#include "scan_edit_order.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static void vectors(void) {
    uint32_t header[2];assert(fread(header,1,8,stdin)==8 && header[0]==0x314c4345 && header[1]<10000);
    for(uint32_t i=0;i<header[1];i++) {
        int32_t a[8];unsigned char raw[4096],out[4096];struct te_list edits,normalized;te_reset(&edits);assert(fread(a,1,sizeof(a),stdin)==sizeof(a) && a[6]>=0 && a[6]<=32 && a[7]>0 && a[7]<=(int32_t)sizeof(raw));
        for(int j=0;j<a[6];j++) {int32_t r[2];assert(fread(r,1,8,stdin)==8 && !te_add(&edits,(uint32_t)r[0],r[1]));}
        assert(fread(raw,1,(size_t)a[7],stdin)==(size_t)a[7] && !ec_records(&edits,a[5],&normalized));uint32_t n=(uint32_t)a[7];
        if(a[0]) {struct tw_palette p={0};p.count=(uint32_t)a[4];assert(n==p.count*4);memcpy(p.colors,raw,n);assert(!ec_palette(&p,&normalized));memcpy(out,p.colors,n);}
        else {struct tw_page p={raw,NULL,n,(uint32_t)a[1],(uint32_t)a[2],(uint32_t)a[3],150,150,2};assert(!ec_rgb(&p,&normalized,out,sizeof(out)));}
        assert(fwrite(&normalized.count,1,4,stdout)==4 && fwrite(normalized.records,8,normalized.count,stdout)==normalized.count && fwrite(&n,1,4,stdout)==4 && fwrite(out,1,n,stdout)==n);
    }
    assert(getchar()==EOF);
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors")) {vectors();return 0;}
    assert(argc==1);struct te_list edits,copy;te_reset(&edits);assert(!te_add(&edits,4,-683) && !te_add(&edits,10,683));assert(!ec_records(&edits,1000,&copy) && copy.count==2 && copy.records[0].kind==10 && copy.records[1].kind==4 && copy.records[1].value==1000);
    unsigned char raw[]={255,255,0,0xe7},out[32];struct tw_page p={raw,NULL,4,1,1,4,150,150,2};te_reset(&edits);assert(!ec_rgb(&p,&edits,out,32) && !memcmp(out,raw,4));assert(!te_add(&edits,10,0) && ec_has(&edits) && !ec_rgb(&p,&edits,out,32) && out[0]==255 && out[1]==254 && !out[2] && out[3]==0xe7);
    unsigned char saved[4];memcpy(saved,raw,4);assert(ec_rgb(&p,&edits,raw+1,4)==10 && !memcmp(raw,saved,4));struct tw_page prior=p;assert(ec_rgb(&p,&edits,&p,sizeof(p))==10 && !memcmp(&p,&prior,sizeof(p)));
    memset(out,0xa5,32);assert(!te_add(&edits,10,1001));assert(ec_rgb(&p,&edits,out,32)==10 && out[0]==0xa5);te_reset(&edits);assert(!te_add(&edits,3,1));assert(ec_rgb(&p,&edits,out,32)==TWC_CC_CAPUNSUPPORTED && out[0]==0xa5);te_reset(&edits);for(unsigned i=0;i<32;i++)assert(!te_add(&edits,10,1));te_reset(&copy);assert(ec_records(&edits,1,&copy)==2 && !copy.count);
    struct tw_palette palette={0},before=palette;te_reset(&edits);assert(ec_palette(&palette,&edits)==10 && !memcmp(&palette,&before,sizeof(palette)));palette.count=1;palette.colors[0][3]=17;assert(!te_add(&edits,10,1000) && !ec_palette(&palette,&edits) && palette.colors[0][3]==17);
    assert(!te_add(&edits,3,683) && !ec_records(&edits,0,&copy) && ec_has(&copy) && copy.records[1].kind==3);
    before=palette;assert(ec_palette(&palette,&copy)==13 && !memcmp(&palette,&before,sizeof(palette)));
    edits.records[1].value=1001;assert(ec_records(&edits,0,&copy)==10 && copy.records[1].value==683);
    puts("4 ordered color, explicit-zero, scalar compatibility and validation groups passed; synthetic only");return 0;
}
