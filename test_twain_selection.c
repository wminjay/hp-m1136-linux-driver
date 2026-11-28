/* SPDX-License-Identifier: GPL-2.0-or-later. Pure geometry; no device APIs. */
#include "twain_selection.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uint32_t read_word(void) {
    unsigned char b[4];assert(fread(b,1,4,stdin)==4);
    return (uint32_t)b[0]|(uint32_t)b[1]<<8|(uint32_t)b[2]<<16|(uint32_t)b[3]<<24;
}
static void write_word(uint32_t n) {unsigned char b[4]={(unsigned char)n,(unsigned char)(n>>8),(unsigned char)(n>>16),(unsigned char)(n>>24)};assert(fwrite(b,1,4,stdout)==4);}
static struct ts_rect rect(const int32_t *v) {return (struct ts_rect){v[0],v[1],v[2],v[3]};}
static struct tw_rect_mils roi(const int32_t *v) {return (struct tw_rect_mils){(uint32_t)v[0],(uint32_t)v[1],(uint32_t)v[2],(uint32_t)v[3]};}
static int replay(void) {
    assert(read_word()==0x31565354);uint32_t count=read_word();assert(count && count<=10000);
    for(unsigned i=0;i<count;i++) {
        int32_t a[20],out[6];for(unsigned k=0;k<20;k++)a[k]=(int32_t)read_word();for(unsigned k=0;k<6;k++)out[k]=0x12345678;
        uint16_t cc=0;struct ts_rect b,r,p;struct tw_rect_mils q,s;
        if(a[0]==0)cc=ts_map(a[1],a[2],a[3],a[4],a[5],out);
        else if(a[0]==1) {
            b=rect(a+1);q=roi(a+7);r=rect(out);cc=ts_to_tracker(&b,(uint32_t)a[5],(uint32_t)a[6],&q,&r);
            if(!cc) {out[0]=r.left;out[1]=r.top;out[2]=r.right;out[3]=r.bottom;uint32_t w,h;cc=ts_minimum(&b,&w,&h);out[4]=(int32_t)w;out[5]=(int32_t)h;}
        } else if(a[0]==2 || a[0]==4) {
            b=rect(a+1);r=rect(a+7);p=rect(a+11);q=roi(a+15);s=roi(out);
            cc=ts_from_tracker(&b,(uint32_t)a[5],(uint32_t)a[6],&r,a[0]==4?&p:NULL,a[0]==4?&q:NULL,&s);
            if(!cc) {out[0]=(int32_t)s.left;out[1]=(int32_t)s.top;out[2]=(int32_t)s.right;out[3]=(int32_t)s.bottom;}
        } else {
            assert(a[0]==3);b=rect(a+1);r=rect(a+8);cc=ts_adjust(&b,(uint32_t)a[5],(uint32_t)a[6],(unsigned)a[7],&r);
            if(!cc) {out[0]=r.left;out[1]=r.top;out[2]=r.right;out[3]=r.bottom;}
        }
        write_word(cc);for(unsigned k=0;k<6;k++)write_word((uint32_t)out[k]);
    }
    assert(getchar()==EOF);return 0;
}
static uint16_t parse(const char *s,uint32_t *out) {uint16_t text[32];size_t n=strlen(s);assert(n<32);for(unsigned i=0;i<n;i++)text[i]=(unsigned char)s[i];return ts_parse_mils(text,(uint32_t)n,out);}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors"))return replay();
    assert(argc==1);unsigned groups=0;uint32_t n=0;
    for(unsigned mils=0;mils<=15000;mils++) {uint16_t text[8];assert(!ts_format_mils(mils,text,8));unsigned size=0;while(text[size])size++;assert(!ts_parse_mils(text,size,&n) && n==mils);}
    assert(!parse(" .5 ",&n) && n==500 && !parse("8.",&n) && n==8000 && !parse("15.000",&n) && n==15000);groups++;
    const char *invalid[]={""," ",".","-1","+1","1,2","0.0001","16","100","1 2","1e0","15.001","0.1x"};
    for(unsigned i=0;i<sizeof(invalid)/sizeof(*invalid);i++) {n=0xfedcba98;assert(parse(invalid[i],&n)==10 && n==0xfedcba98);}
    uint16_t text[8];for(unsigned i=0;i<8;i++)text[i]=0xaaaa;assert(ts_format_mils(15001,text,8)==10 && text[0]==0xaaaa);assert(ts_format_mils(15000,text,6)==10 && text[0]==0xaaaa);groups++;
    uint32_t w=77,h=88;assert(!ts_extent(1275,1754,150,&w,&h) && w==8500 && h==11690);assert(!ts_extent(3,2,150,&w,&h) && w==20 && h==13);
    assert(ts_extent(1,1,32767,&w,&h)==10 && w==20 && h==13);assert(ts_extent(1,1,150,&w,&w)==10 && w==20);assert(ts_extent(65536,1,150,&w,&h)==10);groups++;
    int32_t answer=123;assert(!ts_map(2,0,1,0,1,&answer) && answer==1);assert(!ts_map(2,0,-1,0,1,&answer) && answer==0);assert(!ts_map(2,0,-3,0,1,&answer) && answer==-1);
    answer=123;assert(ts_map(0,0,1,0,1,&answer)==10 && answer==123);assert(ts_map(1000001,0,1,0,1,&answer)==10 && answer==123);assert(ts_map(1,0,1000000,-1000000,1000000,&answer)==10 && answer==123);groups++;
    struct ts_rect b={-31,19,289,459},translated={69,-81,389,359},a,c;
    struct tw_rect_mils q={1000,2000,3000,5000},back;
    assert(!ts_to_tracker(&b,8500,11690,&q,&a) && !ts_to_tracker(&translated,8500,11690,&q,&c));
    assert(c.left==a.left+100 && c.top==a.top-100 && c.right==a.right+100 && c.bottom==a.bottom-100);
    assert(!ts_from_tracker(&translated,8500,11690,&c,&c,&q,&back) && back.right-back.left==2000 && back.bottom-back.top==3000);groups++;
    struct tw_rect_mils saved={111,222,333,444};back=saved;struct ts_rect invalid_rect={0,0,0,1};
    assert(ts_from_tracker(&b,8500,11690,&invalid_rect,NULL,NULL,&back)==10 && !memcmp(&saved,&back,sizeof(back)));
    assert(ts_from_tracker(&b,8500,11690,&a,&a,NULL,&back)==10 && !memcmp(&saved,&back,sizeof(back)));
    q.right=8501;c=(struct ts_rect){1,2,3,4};assert(ts_to_tracker(&b,8500,11690,&q,&c)==10 && c.left==1 && c.right==3);groups++;
    a=(struct ts_rect){10,20,110,220};for(unsigned i=0;i<8;i++) {assert(!ts_handle(&a,i,&c));assert(c.right-c.left==8 && c.bottom-c.top==8 && ts_hit(&a,c.left,c.top)==(int)i);}
    assert(ts_hit(&a,50,100)==8 && ts_hit(&a,110,100)==-1 && ts_hit(&a,9,20)==-1 && ts_handle(&a,8,&c)==10);groups++;
    struct ts_rect clip={1,1,319,439};a=(struct ts_rect){-100,-200,100,100};assert(!ts_adjust(&clip,38,38,8,&a) && a.left==1 && a.top==1 && a.right==201 && a.bottom==301);
    a=(struct ts_rect){300,400,400,500};assert(!ts_adjust(&clip,38,38,8,&a) && a.right==319 && a.bottom==439);
    a=(struct ts_rect){1,1,5,5};assert(!ts_adjust(&clip,38,38,0,&a) && a.left==-33 && a.top==-33); /* original minimum after clipping */
    c=a;assert(ts_adjust(&clip,38,38,9,&a)==10 && !memcmp(&a,&c,sizeof(a)));groups++;
    assert(groups==8);puts("8 selection geometry, parsing and ownership groups passed; synthetic only");return 0;
}
