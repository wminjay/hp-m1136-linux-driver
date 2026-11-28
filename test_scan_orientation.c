/* SPDX-License-Identifier: GPL-2.0-or-later. No vendor code, device or OS API. */
#include "scan_orientation.h"
#include "twain_selection.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint32_t read32(void) {unsigned char b[4];assert(fread(b,1,4,stdin)==4);return (uint32_t)b[0]|(uint32_t)b[1]<<8|(uint32_t)b[2]<<16|(uint32_t)b[3]<<24;}
static void write32(uint32_t n) {unsigned char b[4]={(unsigned char)n,(unsigned char)(n>>8),(unsigned char)(n>>16),(unsigned char)(n>>24)};assert(fwrite(b,1,4,stdout)==4);}
static struct ts_rect rect(const int32_t *a) {return (struct ts_rect){a[0],a[1],a[2],a[3]};}
static struct tw_rect_mils roi(const int32_t *a) {return (struct tw_rect_mils){(uint32_t)a[0],(uint32_t)a[1],(uint32_t)a[2],(uint32_t)a[3]};}
static int replay(void) {
    assert(read32()==0x3149524f);unsigned count=read32();assert(count && count<=10000);
    for(unsigned i=0;i<count;i++) {
        int32_t a[20];for(unsigned k=0;k<20;k++)a[k]=(int32_t)read32();uint16_t cc;
        if(a[0]==0) {
            unsigned pixel=(unsigned)a[1],w=(unsigned)a[2],h=(unsigned)a[3],flag=(unsigned)a[4],n=(unsigned)a[5];assert(pixel<=3 && w<=513 && h<=513 && flag<=7);
            unsigned line=pixel==0?(w+7)/8:w*(pixel==2?3:1),stride=line+5;assert(n==line*h);unsigned char *raw=malloc(n),*source=malloc(stride*h);assert(raw && source);assert(fread(raw,1,n,stdin)==n);
            for(unsigned y=0;y<h;y++) {memcpy(source+y*stride,raw+y*line,line);memset(source+y*stride+line,0xe7,5);}
            struct tw_page page={source,NULL,stride*h,w,h,stride,150,150,(uint16_t)pixel};struct so_layout plan;assert(!so_plan(w,h,(uint16_t)pixel,(uint16_t)flag,&plan));unsigned char *out=malloc(plan.bytes+32);assert(out);memset(out,0xa5,plan.bytes+32);cc=so_apply(&page,(uint16_t)flag,out,plan.bytes);assert(!cc);
            unsigned output_line=pixel==0?(plan.width+7)/8:plan.width*(pixel==2?3:1);write32(cc);write32(output_line*plan.height);
            for(unsigned y=0;y<plan.height;y++) {assert(fwrite(out+y*plan.stride,1,output_line,stdout)==output_line);for(unsigned x=output_line;x<plan.stride;x++)assert(!out[y*plan.stride+x]);}
            for(unsigned k=0;k<32;k++)assert(out[plan.bytes+k]==0xa5);
            for(unsigned y=0;y<h;y++) {assert(!memcmp(source+y*stride,raw+y*line,line));for(unsigned x=line;x<stride;x++)assert(source[y*stride+x]==0xe7);}
            free(out);free(source);free(raw);continue;
        }
        struct ts_rect b=rect(a+1),r,p,out={0x12345678,0x12345678,0x12345678,0x12345678};struct tw_rect_mils q,result=roi((const int32_t *)&out);
        if(a[0]==1) {q=roi(a+8);cc=ts_to_oriented(&b,(unsigned)a[5],(unsigned)a[6],&q,(uint16_t)a[7],&out);}
        else if(a[0]==2 || a[0]==4) {
            r=rect(a+8);p=rect(a+12);q=roi(a+16);cc=ts_from_oriented(&b,(unsigned)a[5],(unsigned)a[6],&r,a[0]==4?&p:NULL,a[0]==4?&q:NULL,(uint16_t)a[7],&result);
            out=(struct ts_rect){(int32_t)result.left,(int32_t)result.top,(int32_t)result.right,(int32_t)result.bottom};
        } else {assert(a[0]==3);out=rect(a+10);cc=ts_adjust_constrained(&b,(unsigned)a[5],(unsigned)a[6],(unsigned)a[7],(unsigned)a[8],(unsigned)a[9],&out);}
        write32(cc);write32(16);write32((uint32_t)out.left);write32((uint32_t)out.top);write32((uint32_t)out.right);write32((uint32_t)out.bottom);
    }
    assert(getchar()==EOF);return 0;
}
static uint32_t random_state=0x113690;
static uint32_t random32(void) {random_state=random_state*1664525u+1013904223u;return random_state;}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors"))return replay();
    assert(argc==1);unsigned groups=0;unsigned char source[8]={'a','b','c',0xe7,'d','e','f',0xe7},out[64];struct tw_page page={source,NULL,8,3,2,4,150,150,1};
    const char *expected[]={"abcdef","daebfc","fedcba","cfbead","cbafed","fcebda","defabc","adbecf"};
    for(unsigned f=0;f<8;f++) {struct so_layout plan;assert(!so_plan(3,2,1,(uint16_t)f,&plan));assert(plan.width==(f&1?2u:3u) && plan.height==(f&1?3u:2u) && plan.bytes==6);memset(out,0xa5,sizeof(out));assert(!so_apply(&page,(uint16_t)f,out,6));assert(!memcmp(out,expected[f],6));assert(out[6]==0xa5 && source[3]==0xe7 && source[7]==0xe7);}
    groups++;
    for(unsigned f=0;f<8;f++) {uint16_t q=(uint16_t)f;for(unsigned i=0;i<4;i++)assert(!so_turn(q,1,&q));assert(q==f);assert(!so_mirror(q,&q) && !so_mirror(q,&q) && q==f);assert(!so_turn(q,-1,&q) && !so_turn(q,1,&q) && q==f);}
    uint16_t q=1;assert(!so_mirror(q,&q) && q==7);assert(!so_turn(4,1,&q) && q==5);q=123;assert(so_turn(8,1,&q)==10 && q==123 && so_turn(0,0,&q)==10 && q==123 && so_mirror(8,&q)==10 && q==123);groups++;
    memset(out,0xa5,sizeof(out));assert(so_apply(&page,8,out,64)==10 && out[0]==0xa5);assert(so_apply(&page,1,out,5)==10 && out[0]==0xa5);unsigned char saved[8];memcpy(saved,source,8);assert(so_apply(&page,1,source,8)==10 && !memcmp(saved,source,8));
    struct tw_page bad=page;bad.stride=2;assert(so_apply(&bad,1,out,64)==10 && out[0]==0xa5);bad=page;bad.bytes=7;assert(so_apply(&bad,1,out,64)==10 && out[0]==0xa5);bad=page;bad.data=(const unsigned char *)(UINTPTR_MAX-3);assert(so_apply(&bad,1,out,64)==10 && out[0]==0xa5);groups++;
    struct so_layout plan={1,2,3,4},prior=plan;assert(so_plan(0,1,1,0,&plan)==10 && !memcmp(&plan,&prior,sizeof(plan)));assert(so_plan(65535,65535,0,0,&plan)==2 && !memcmp(&plan,&prior,sizeof(plan)));assert(so_plan(6000,2,2,0,&plan)==2 && !memcmp(&plan,&prior,sizeof(plan)));assert(!so_plan(3,2,0,1,&plan) && plan.width==2 && plan.height==3 && plan.stride==4 && plan.bytes==12);groups++;
    unsigned char bits[8]={0xa0,0xe7,0xe7,0xe7,0x40,0xe7,0xe7,0xe7};struct tw_page bw={bits,NULL,8,3,2,4,150,150,0};memset(out,0xa5,64);assert(!so_apply(&bw,1,out,12));assert(out[0]==0x40 && out[4]==0x80 && out[8]==0x40);for(unsigned y=0;y<3;y++)for(unsigned x=1;x<4;x++)assert(!out[4*y+x]);assert(out[12]==0xa5);groups++;
    struct ts_rect b={0,19,320,459},shifted={-31,55,289,495},r,t;struct tw_rect_mils region={1000,2000,3000,5000};
    for(unsigned f=0;f<8;f++) {assert(!ts_to_oriented(&b,8500,11690,&region,(uint16_t)f,&r) && !ts_to_oriented(&shifted,8500,11690,&region,(uint16_t)f,&t));assert(t.left==r.left-31 && t.right==r.right-31 && t.top==r.top+36 && t.bottom==r.bottom+36);}
    t=(struct ts_rect){1,2,3,4};r=t;assert(ts_to_oriented(&b,8500,11690,&region,8,&r)==10 && !memcmp(&r,&t,sizeof(r)));groups++;
    b=(struct ts_rect){1,1,319,439};r=(struct ts_rect){50,70,200,300};assert(!ts_adjust_constrained(&b,38,38,0,3,2,&r) && r.left==1 && r.top==167 && r.right==200 && r.bottom==300);r=(struct ts_rect){50,70,200,300};assert(!ts_adjust_constrained(&b,38,38,5,3,2,&r) && r.top==135 && r.bottom==235);t=r;assert(ts_adjust_constrained(&b,38,38,0,1,0,&r)==10 && !memcmp(&r,&t,sizeof(r)));groups++;
    for(unsigned i=0;i<100000;i++) {
        r=(struct ts_rect){(int32_t)(random32()%2000001)-1000000,(int32_t)(random32()%2000001)-1000000,(int32_t)(random32()%2000001)-1000000,(int32_t)(random32()%2000001)-1000000};t=r;
        uint16_t cc=ts_adjust_constrained(&b,random32()%65536,random32()%65536,random32()%9,1+random32()%65535,1+random32()%65535,&r);assert(cc==0 || cc==10);if(cc)assert(!memcmp(&r,&t,sizeof(r)));
    }
    groups++;
    b=(struct ts_rect){0,0,3,3};r=(struct ts_rect){757936,1,757937,2};t=(struct ts_rect){1,1,2,2};region=(struct tw_rect_mils){0,0,8500,11690};struct tw_rect_mils result={1,2,3,4},saved_roi=result;
    assert(ts_from_tracker(&b,8500,11690,&r,&t,&region,&result)==10 && !memcmp(&result,&saved_roi,sizeof(result)));groups++;
    assert(groups==9);puts("9 orientation pixels, composition, bounds and constrained geometry groups passed; synthetic only");return 0;
}
