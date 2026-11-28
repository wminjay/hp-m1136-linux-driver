/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_number.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "test_twain_number_fixture.h"
static uint64_t bits(double value) {uint64_t result;memcpy(&result,&value,8);return result;}
static uint64_t number(const char *text) {
    uint16_t input[256];size_t n=strlen(text);assert(n<256);for(size_t i=0;i<n;i++)input[i]=(unsigned char)text[i];
    double out=0;assert(!tn_parse(input,(uint32_t)n,NULL,NULL,&out));return bits(out);
}
static void vectors(void) {
    uint32_t count;assert(fread(&count,4,1,stdin)==1 && count<1000000);
    for(uint32_t i=0;i<count;i++) {
        uint32_t fields[2];assert(fread(fields,4,2,stdin)==2 && fields[0]<=65535);uint32_t n=fields[0];
        uint16_t *input=malloc(n?2*n:2),*prior=malloc(n?2*n:2);assert(input && prior);assert(fread(input,2,n,stdin)==n);memcpy(prior,input,2*n);
        uint64_t box[3]={UINT64_C(0x1136abcdef1136ab),0,UINT64_C(0x1136abcdef1136ab)};uint32_t state[2]={0x1136abcd,0};
        assert(!tn_parse(input,n,tn_test_space,state,(double *)(box+1)) && state[1]==fields[1]);
        assert(box[0]==UINT64_C(0x1136abcdef1136ab) && box[2]==UINT64_C(0x1136abcdef1136ab) && !memcmp(input,prior,2*n));
        assert(fwrite(box+1,8,1,stdout)==1);free(input);free(prior);
    }
    assert(getchar()==EOF);
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors")) {vectors();return 0;}
    assert(argc==1);
    assert(number("")==0 && number("abc")==0 && number("-")==0 && number("nan")==0 && number("inf")==0);
    assert(number("-0")==UINT64_C(0x8000000000000000) && number("  +2.5junk")==UINT64_C(0x4004000000000000));
    assert(number("1D2")==UINT64_C(0x4059000000000000) && number("1d-2")==UINT64_C(0x3f847ae147ae147b));
    assert(number("1e+")==UINT64_C(0x3ff0000000000000) && number("1,5")==UINT64_C(0x3ff0000000000000));
    assert(number("1e6000")==UINT64_C(0x7ff0000000000000) && number("-1e-6000")==UINT64_C(0x8000000000000000));
    uint16_t wide[]={0x3000,'1','.','5',0};uint32_t state[2]={0x1136abcd,0};double out=123.0;uint64_t before=bits(out);
    assert(tn_parse(wide,4,NULL,NULL,&out)==10 && bits(out)==before);
    assert(!tn_parse(wide,4,tn_test_space,state,&out) && bits(out)==UINT64_C(0x3ff8000000000000) && state[1]==1);
    before=bits(out);assert(tn_parse(NULL,0,NULL,NULL,&out)==10 && bits(out)==before);
    assert(tn_parse(wide,65536,NULL,NULL,&out)==10 && bits(out)==before && tn_parse(wide,4,NULL,NULL,NULL)==10);
    uint16_t embedded[]={'1',0,'e','9'};assert(!tn_parse(embedded,4,NULL,NULL,&out) && bits(out)==UINT64_C(0x3ff0000000000000));
    uint16_t *long_text=malloc(65535*2);assert(long_text);
    for(unsigned i=0;i<65535;i++)long_text[i]='0';
    long_text[65534]='1';assert(!tn_parse(long_text,65535,NULL,NULL,&out) && bits(out)==UINT64_C(0x3ff0000000000000));free(long_text);
    puts("legacy UTF16 numeric prefixes, decimal powers, subnormal rounding, Unicode delegation and atomicity passed; synthetic only");return 0;
}
