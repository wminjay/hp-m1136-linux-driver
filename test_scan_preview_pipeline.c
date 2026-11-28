/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_preview_edit.h"
#include "scan_edit_order.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static void guard(const unsigned char *p) {for(unsigned i=0;i<32;i++)assert(p[i]==0xa5);}
static void vectors(void) {
    uint32_t head[2];assert(fread(head,4,2,stdin)==2 && (head[0]==0x32565053 || head[0]==0x33565053) && head[1]<10000);
    for(uint32_t i=0;i<head[1];i++) {
        unsigned fields=head[0]==0x33565053?12:11;int32_t a[12]={0};assert(fread(a,4,fields,stdin)==fields && a[8]>=0 && a[8]<=32 && a[9]>0 && a[9]<=2048 && !a[10]);
        struct te_list edits;te_reset(&edits);for(int j=0;j<a[8];j++) {struct te_record r;assert(fread(&r,1,8,stdin)==8 && !te_add(&edits,r.kind,r.value));}
        unsigned char raw[2080],saved[2048];assert(fread(raw,1,(size_t)a[9],stdin)==(size_t)a[9]);memcpy(saved,raw,(size_t)a[9]);memset(raw+a[9],0xa5,32);
        struct tw_page p={raw,(void *)0x1234,(uint32_t)a[9],(uint32_t)a[0],(uint32_t)a[1],(uint32_t)a[2],150,300,(uint16_t)a[3]},prior=p,result;
        struct spe_options options={(uint16_t)a[4],(uint16_t)a[5],(int16_t)a[6],a[7],&edits};struct spe_options original=options;struct te_list before=edits;struct spe_full_layout plan;
        uint32_t master=fields==12?(uint32_t)a[11]:p.height;assert(!spe_master_plan(&p,&options,master,&plan) && plan.edit.capacity<65536 && plan.edit.workspace<2000000);
        unsigned char *out=malloc(plan.edit.capacity+32),*second=malloc(plan.edit.capacity+32),*work=malloc(plan.edit.workspace+32);assert(out && second && work);memset(out,0xa5,plan.edit.capacity+32);memset(work,0xa5,plan.edit.workspace+32);
        struct tw_palette colors,again;assert(!spe_master_prepare(&p,&options,master,out,plan.edit.capacity,plan.edit.workspace?work:NULL,plan.edit.workspace,&colors,&result));
        assert(result.data==out && !result.lease && result.width==plan.edit.width && result.height==plan.edit.height && result.pixel_type==plan.edit.pixel_type && result.bytes==plan.edit.bytes && result.stride==plan.edit.stride && result.x_dpi==plan.edit.x_dpi && result.y_dpi==plan.edit.y_dpi);guard(out+plan.edit.capacity);guard(work+plan.edit.workspace);guard(raw+p.bytes);
        memset(second,0xa5,plan.edit.capacity+32);memset(work,0xa5,plan.edit.workspace+32);assert(!spe_master_prepare(&p,&options,master,second,plan.edit.capacity,plan.edit.workspace?work:NULL,plan.edit.workspace,&again,&result));
        assert(!memcmp(out,second,plan.edit.bytes) && !memcmp(&colors,&again,sizeof(colors)) && !memcmp(&p,&prior,sizeof(p)) && !memcmp(&options,&original,sizeof(options)) && !memcmp(&edits,&before,sizeof(edits)) && !memcmp(raw,saved,p.bytes));guard(second+plan.edit.capacity);guard(work+plan.edit.workspace);guard(raw+p.bytes);
        uint32_t meta[]={result.width,result.height,result.pixel_type,result.stride,result.x_dpi,result.y_dpi,colors.count,result.bytes};assert(fwrite(meta,4,8,stdout)==8 && fwrite(colors.colors,4,colors.count,stdout)==colors.count && fwrite(out,1,result.bytes,stdout)==result.bytes);free(work);free(second);free(out);
    }
    assert(getchar()==EOF);
}
static void validation(void) {
    unsigned char raw[18]={255,0,0,0,255,0,0,0,255,73,17,201,250,255,7,127,128,129},out[128],work[128];struct tw_page p={raw,NULL,18,3,2,9,150,300,2},result,before;memset(&result,0x51,sizeof(result));before=result;struct tw_palette colors,saved;memset(&colors,0x51,sizeof(colors));saved=colors;
    struct te_list edits;te_reset(&edits);assert(!te_add(&edits,3,683) && !te_add(&edits,5,9000));struct spe_options options={2,2,0,0,&edits};uint32_t master=p.height;struct spe_full_layout plan;assert(!spe_full_plan(&p,&options,&plan) && plan.edit.width==2 && plan.edit.height==3 && plan.edit.capacity==18 && plan.edit.workspace==36);
    memset(out,0xa5,sizeof(out));assert(spe_master_prepare(&p,&options,master,out,17,work,36,&colors,&result)==10);assert(spe_master_prepare(&p,&options,master,out,18,work,35,&colors,&result)==2);
    assert(spe_full_prepare(&p,&options,raw,18,work,36,&colors,&result)==10);assert(spe_master_prepare(&p,&options,master,out,18,out,36,&colors,&result)==10);assert(spe_master_prepare(&p,&options,master,out,18,work,36,&colors,&p)==10);assert(spe_master_prepare(&p,&options,master,out,18,&colors,36,&colors,&result)==10);
    assert(spe_master_prepare(&p,&options,master,out,18,work,36,(struct tw_palette *)&edits,&result)==10);assert(spe_full_plan(&p,&options,(struct spe_full_layout *)&edits)==10);
    assert(!memcmp(&result,&before,sizeof(result)) && !memcmp(&colors,&saved,sizeof(colors)) && out[0]==0xa5 && raw[0]==255);
    assert(!te_add(&edits,6,0) && spe_master_prepare(&p,&options,master,out,18,work,36,&colors,&result)==10 && out[0]==0xa5);
    edits.count--;edits.records[1].value=1;assert(spe_master_prepare(&p,&options,master,out,18,work,36,&colors,&result)==10 && out[0]==0xa5);
}
int main(int argc,char **argv) {if(argc==2 && !strcmp(argv[1],"--vectors"))vectors();else {assert(argc==1);validation();puts("Retained preview spatial/color order, recomputation and validation passed; synthetic only");}return 0;}
