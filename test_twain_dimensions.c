/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_dimensions.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static void vectors(void) {
    uint32_t count;assert(fread(&count,4,1,stdin)==1 && count<1000000);
    for(uint32_t i=0;i<count;i++) {
        uint32_t input[7];assert(fread(input,4,7,stdin)==7);struct td_layout out;memset(&out,0xa5,sizeof(out));
        assert(!td_prepare(input[0],input[1],input[2],input[3],(uint16_t)input[4],(uint16_t)input[5],(uint16_t)input[6],&out));
        assert(fwrite(out.values.size,8,4,stdout)==4 && fwrite(&out.values.integral_mask,4,1,stdout)==1 && fwrite(out.text,48,4,stdout)==4);
    }
    assert(getchar()==EOF);
}
static void format_vectors(void) {
    uint32_t count;assert(fread(&count,4,1,stdin)==1 && count<1000000);
    for(uint32_t i=0;i<count;i++) {
        double value;assert(fread(&value,8,1,stdin)==1);uint16_t out[40];memset(out,0xa5,sizeof(out));
        assert(!td_format2(value,out,24));unsigned end=0;while(end<24 && out[end])end++;assert(end<24);
        for(unsigned j=end+1;j<40;j++)assert(out[j]==0xa5a5);
        for(unsigned j=end+1;j<24;j++)out[j]=0;
        assert(fwrite(out,2,24,stdout)==24);
    }
    assert(getchar()==EOF);
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors")) {vectors();return 0;}
    if(argc==2 && !strcmp(argv[1],"--format")) {format_vectors();return 0;}
    assert(argc==1);struct td_layout out,saved;memset(&out,0xa5,sizeof(out));saved=out;
    assert(td_prepare(0,1,150,100,0,0,0,&out)==10 && !memcmp(&out,&saved,sizeof(out)));
    assert(td_prepare(1,15001,150,100,0,0,0,&out)==10 && !memcmp(&out,&saved,sizeof(out)));
    assert(td_prepare(1,1,0,100,0,0,0,&out)==10 && !memcmp(&out,&saved,sizeof(out)));
    assert(td_prepare(1,1,150,0,0,0,0,&out)==10 && !memcmp(&out,&saved,sizeof(out)));
    assert(td_prepare(1,1,150,601,0,0,0,&out)==10 && !memcmp(&out,&saved,sizeof(out)));
    assert(td_prepare(1,1,150,100,4,0,0,&out)==10 && !memcmp(&out,&saved,sizeof(out)));
    assert(td_prepare(1,1,150,100,0,8,0,&out)==10 && !memcmp(&out,&saved,sizeof(out)));
    assert(td_prepare(1,1,150,100,0,0,2,&out)==10 && !memcmp(&out,&saved,sizeof(out)));
    uint16_t text[24],prior[24];memset(text,0xa5,sizeof(text));memcpy(prior,text,sizeof(text));
    assert(td_format2(-1,text,24)==10 && !memcmp(prior,text,sizeof(text)));
    assert(td_format2(3000001,text,24)==10 && !memcmp(prior,text,sizeof(text)));
    assert(td_format2(8.5,text,4)==10 && !memcmp(prior,text,sizeof(text)));
    assert(!td_format2(10.795,text,24) && text[0]=='1' && text[1]=='0' && text[2]=='.' && text[3]=='8' && text[4]=='0' && !text[5]);
    assert(!td_format2(2.675,text,24) && text[0]=='2' && text[1]=='.' && text[2]=='6' && text[3]=='7' && !text[4]);
    assert(!td_format2(-0.0,text,24) && text[0]=='-' && text[1]=='0' && text[2]=='.' && text[3]=='0' && text[4]=='0' && !text[5]);
    assert(!td_prepare(8500,11690,150,50,2,0,0,&out) && out.values.integral_mask==3 && out.values.size[0]==612 && out.values.size[1]==842 && out.values.size[2]==306 && out.values.size[3]==421);
    assert(!td_prepare(13,17,150,50,3,0,0,&out) && out.values.integral_mask==15 && out.values.size[0]==2 && out.values.size[1]==3 && out.values.size[2]==1 && out.values.size[3]==1);
    puts("original four-unit dimension math, legacy decimal rounding and atomicity passed; synthetic only");return 0;
}
