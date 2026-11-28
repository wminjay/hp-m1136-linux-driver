/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_edit_pipeline.h"
#include "scan_edit_order.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static void guard(const unsigned char *p) {for(unsigned i=0;i<32;i++)assert(p[i]==0xa5);}
static void vectors(void) {
    uint32_t header[2];assert(fread(header,4,2,stdin)==2 && header[0]==0x31504553 && header[1]<10000);
    for(uint32_t i=0;i<header[1];i++) {
        uint32_t a[10];assert(fread(a,4,10,stdin)==10 && a[6]<=256 && a[7]<=TE_CAPACITY && a[8]<=4096 && a[9]==0);
        struct tw_palette palette={0},saved;palette.count=a[6];struct te_list edits;te_reset(&edits);unsigned char raw[4128],before[4096];
        assert(fread(palette.colors,4,a[6],stdin)==a[6]);
        for(uint32_t j=0;j<a[7];j++) {struct te_record r;assert(fread(&r,1,8,stdin)==8 && !te_add(&edits,r.kind,r.value));}
        assert(fread(raw,1,a[8],stdin)==a[8]);memcpy(before,raw,a[8]);memset(raw+a[8],0xa5,32);saved=palette;struct te_list prior=edits;
        struct tw_page p={raw,(void *)0x1234,a[8],a[0],a[1],a[3],a[4],a[5],(uint16_t)a[2]},original=p,result={0};struct ep_layout plan;
        assert(!ep_plan(&p,palette.count?&palette:NULL,&edits,&plan) && plan.capacity<65536 && plan.workspace<2000000);
        unsigned char *out=malloc(plan.capacity+32),*inplace=malloc(plan.capacity+32),*work=malloc(plan.workspace+32);assert(out && inplace && work);
        memset(out,0xa5,plan.capacity+32);memset(work,0xa5,plan.workspace+32);
        assert(!ep_apply(&p,palette.count?&palette:NULL,&edits,out,plan.capacity,plan.workspace?work:NULL,plan.workspace,&result));
        assert(!memcmp(&p,&original,sizeof(p)) && !memcmp(&edits,&prior,sizeof(edits)) && !memcmp(raw,before,p.bytes));guard(raw+p.bytes);guard(out+plan.capacity);guard(work+plan.workspace);
        assert(result.data==out && !result.lease && result.width==plan.width && result.height==plan.height && result.stride==plan.stride && result.bytes==plan.bytes && result.x_dpi==plan.x_dpi && result.y_dpi==plan.y_dpi && result.pixel_type==plan.pixel_type);
        struct tw_palette colors=palette;palette=saved;memset(inplace,0xa5,plan.capacity+32);memcpy(inplace,raw,p.bytes);p.data=inplace;memset(work,0xa5,plan.workspace+32);
        assert(!ep_apply(&p,palette.count?&palette:NULL,&edits,inplace,plan.capacity,plan.workspace?work:NULL,plan.workspace,&result) && result.data==inplace && !result.lease && !memcmp(out,inplace,plan.bytes) && !memcmp(&palette,&colors,sizeof(palette)));
        guard(inplace+plan.capacity);guard(work+plan.workspace);assert(!memcmp(&edits,&prior,sizeof(edits)));
        uint32_t meta[]={plan.width,plan.height,plan.pixel_type,plan.stride,plan.x_dpi,plan.y_dpi,palette.count,plan.bytes};
        assert(fwrite(meta,4,8,stdout)==8 && fwrite(palette.colors,4,palette.count,stdout)==palette.count && fwrite(out,1,plan.bytes,stdout)==plan.bytes);
        free(work);free(inplace);free(out);
    }
    assert(getchar()==EOF);
}
static void validation(void) {
    unsigned char raw[128],out[128],work[300000];for(unsigned i=0;i<sizeof(raw);i++)raw[i]=(unsigned char)i;memset(out,0xa5,sizeof(out));
    struct tw_page p={raw,NULL,6,3,2,3,150,300,1},result,prior;memset(&result,0x51,sizeof(result));prior=result;
    struct tw_palette palette={0};palette.count=256;for(unsigned i=0;i<256;i++)for(unsigned c=0;c<3;c++)palette.colors[i][c]=(unsigned char)i;struct tw_palette saved=palette;
    struct te_list edits;te_reset(&edits);struct ep_layout plan;assert(!ep_plan(&p,NULL,&edits,&plan) && !plan.workspace && plan.capacity==6);
    assert(!ep_apply(&p,NULL,&edits,out,6,NULL,0,&result) && !memcmp(out,raw,6) && result.x_dpi==150 && result.y_dpi==300);
    assert(!te_add(&edits,5,9000) && !te_add(&edits,3,683) && !te_add(&edits,5,-9000));assert(!ep_plan(&p,&palette,&edits,&plan) && plan.width==3 && plan.height==2 && plan.capacity==6 && plan.frame_workspace==6 && plan.spatial_workspace>0 && plan.x_dpi==150 && plan.y_dpi==300);
    memset(out,0xa5,sizeof(out));result=prior;
    assert(ep_apply(&p,&palette,&edits,out,5,work,sizeof(work),&result)==10);
    assert(ep_apply(&p,&palette,&edits,out,6,work,plan.workspace-1,&result)==2);
    assert(ep_apply(&p,&palette,&edits,out,6,out,plan.workspace,&result)==10);
    assert(ep_apply(&p,&palette,&edits,raw+1,6,work,sizeof(work),&result)==10);
    assert(ep_apply(&p,&palette,&edits,&palette,sizeof(palette),work,sizeof(work),&result)==10);
    assert(ep_apply(&p,&palette,&edits,out,6,work,sizeof(work),&p)==10);
    assert(ep_apply(&p,&palette,&edits,out,6,&edits,plan.workspace,&result)==10);
    assert(ep_apply(&p,&palette,&edits,out,6,work,sizeof(work),(struct tw_page *)out)==10);
    assert(ep_apply(&p,&palette,&edits,(void *)(UINTPTR_MAX-2),6,work,sizeof(work),&result)==10);
    assert(ep_apply(&p,&palette,&edits,out,6,(void *)(UINTPTR_MAX-2),plan.workspace,&result)==10);
    assert(ep_plan(&p,&palette,&edits,(struct ep_layout *)&palette)==10);
    assert(!memcmp(&result,&prior,sizeof(result)) && !memcmp(&palette,&saved,sizeof(palette)) && out[0]==0xa5 && raw[0]==0);
    struct te_list valid=edits;edits.records[2].value=1;assert(ep_apply(&p,&palette,&edits,out,6,work,sizeof(work),&result)==10 && out[0]==0xa5);edits=valid;
    assert(!te_add(&edits,6,0) && ep_apply(&p,&palette,&edits,out,6,work,sizeof(work),&result)==10 && out[0]==0xa5);edits=valid;
    assert(!te_add(&edits,10,1001) && ep_apply(&p,&palette,&edits,out,6,work,sizeof(work),&result)==10 && out[0]==0xa5);edits=valid;
    p.pixel_type=3;assert(ep_plan(&p,NULL,&edits,&plan)==10);p.pixel_type=0;p.width=3;p.stride=1;p.bytes=2;assert(ep_plan(&p,&palette,&edits,&plan)==10);
    palette.count=2;assert(!ep_plan(&p,&palette,&edits,&plan) && plan.capacity==12 && plan.bytes==8 && plan.frame_workspace==12);palette=saved;p=(struct tw_page){raw,NULL,6,3,2,3,150,300,1};
    te_reset(&edits);assert(!te_add(&edits,3,1) && !ep_plan(&p,NULL,&edits,&plan) && plan.workspace==6);assert(!ep_apply(&p,NULL,&edits,out,6,work,sizeof(work),&result));
    assert(!te_add(&edits,10,0) && ep_plan(&p,NULL,&edits,&plan)==10);
    te_reset(&edits);assert(!te_add(&edits,1,0) && !ep_apply(&p,NULL,&edits,out,6,work,sizeof(work),&result));assert(out[0]==2 && out[1]==1 && out[2]==0 && out[3]==5 && out[4]==4 && out[5]==3);
    assert(!te_add(&edits,1,1) && !ep_apply(&p,NULL,&edits,out,6,work,sizeof(work),&result) && !memcmp(out,raw,6));
    struct tw_page huge={raw,NULL,16384,1,16384,1,150,150,2};assert(ep_plan(&huge,NULL,&edits,&plan)==10);
    huge.pixel_type=1;huge.height=65535;huge.bytes=65535;te_reset(&edits);assert(!te_add(&edits,5,9000) && ep_plan(&huge,NULL,&edits,&plan)==2);
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors")) {vectors();return 0;}
    assert(argc==1);validation();puts("Ordered spatial/color edits, intermediate bounds and validation passed; synthetic only");return 0;
}
