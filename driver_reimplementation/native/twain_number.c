/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_number.h"
_Static_assert(sizeof(double)==8,"binary64 output");
struct wide {uint16_t limb[5];int32_t exponent;};
#include "twain_number_powers.h"
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static void copy(void *to,const void *from,uint32_t n) {unsigned char *d=to;const unsigned char *s=from;for(uint32_t i=0;i<n;i++)d[i]=s[i];}
static int digit(uint16_t ch) {return ch>='0' && ch<='9';}
static int space(uint16_t ch) {return ch==' ' || ch==160 || (ch>=9 && ch<=13);}
static struct wide integer(const unsigned char *digits,unsigned count) {
    struct wide result={{0,0,0,0,0},79};
    for(unsigned i=0;i<count;i++) {
        uint32_t carry=digits[i];
        for(unsigned j=0;j<5;j++) {uint32_t value=(uint32_t)result.limb[j]*10+carry;result.limb[j]=(uint16_t)value;carry=value>>16;}
    }
    while(!(result.limb[4]&0x8000)) {
        unsigned carry=0;
        for(unsigned i=0;i<5;i++) {uint32_t value=((uint32_t)result.limb[i]<<1)|carry;result.limb[i]=(uint16_t)value;carry=value>>16;}
        result.exponent--;
    }
    return result;
}
static struct wide multiply(struct wide a,const struct wide *b) {
    uint16_t product[6]={0,0,0,0,0,0};
    /* The original omits partial columns below bit64 before rounding the
     * retained96 bits. A full160-bit product would change rare boundary cases. */
    for(unsigned i=0;i<5;i++)for(unsigned j=4-i;j<5;j++) {
        unsigned k=i+j-4;uint32_t carry=(uint32_t)a.limb[i]*b->limb[j];
        while(carry && k<6) {uint32_t value=(uint32_t)product[k]+(carry&65535);product[k]=(uint16_t)value;carry=(carry>>16)+(value>>16);k++;}
    }
    struct wide result={{0,0,0,0,0},a.exponent+b->exponent+1};
    if(!(product[5]&0x8000)) {
        unsigned carry=0;
        for(unsigned i=0;i<6;i++) {uint32_t value=((uint32_t)product[i]<<1)|carry;product[i]=(uint16_t)value;carry=value>>16;}
        result.exponent--;
    }
    unsigned carry=product[0]>0x8000 || (product[0]==0x8000 && (product[1]&1));
    for(unsigned i=0;i<5;i++) {uint32_t value=(uint32_t)product[i+1]+carry;result.limb[i]=(uint16_t)value;carry=value>>16;}
    if(carry) {result.limb[4]=0x8000;result.exponent++;}
    return result;
}
static uint64_t rounded(const struct wide *v,unsigned shift) {
    uint64_t high=((uint64_t)v->limb[4]<<48)|((uint64_t)v->limb[3]<<32)|((uint64_t)v->limb[2]<<16)|v->limb[1];
    uint64_t result=shift>=80?0:high>>(shift-16);unsigned guard=shift-1;
    if(guard<80 && ((v->limb[guard/16]>>(guard%16))&1)) {
        unsigned sticky=0;
        for(unsigned i=0;i<guard/16;i++)sticky|=v->limb[i];
        sticky|=v->limb[guard/16]&((1u<<(guard%16))-1);
        if(sticky)result++; /* original halfway rule is toward zero */
    }
    return result;
}
static uint64_t binary64(const struct wide *v,uint64_t sign) {
    int32_t exponent=v->exponent;uint64_t mantissa=rounded(v,27);
    if(mantissa>>53) {mantissa>>=1;exponent++;}
    if(exponent>=1024)return sign|UINT64_C(0x7ff0000000000000);
    if(exponent>=-1022)return sign|((uint64_t)(exponent+1023)<<52)|(mantissa&UINT64_C(0xfffffffffffff));
    unsigned shift=(unsigned)(-1023-v->exponent),discard=shift>16?shift-16:0;
    struct wide clipped=*v;
    for(unsigned i=0;i<5;i++) {
        if(discard>=(i+1)*16)clipped.limb[i]=0;
        else if(discard>i*16)clipped.limb[i]&=(uint16_t)(65535u<<(discard-i*16));
    }
    /* The original rounds one bit finer, then drops that bit. Its preceding
     * shift also loses sticky bits; ordinary subnormal rounding differs. */
    mantissa=v->exponent< -1076?0:rounded(&clipped,27+shift)>>1;
    return sign|mantissa;
}
uint16_t tn_parse(const uint16_t *text,uint32_t length,tn_space_fn classify,void *context,double *out) {
    if(length>65535 || !range(text,length*2) || !range(out,8))return TWC_CC_BADVALUE;
    uint32_t at=0;uint64_t result=0,sign=0;
    while(at<length && text[at]) {
        uint16_t ch=text[at];int blank;
        if(ch==65535)blank=0; /* original WEOF sentinel */
        else if(ch<256)blank=space(ch);
        else {
            if(!classify)return TWC_CC_BADVALUE;
            blank=classify(context,ch)!=0;
        }
        if(!blank)break;
        at++;
    }
    if(at<length && (text[at]=='-' || text[at]=='+')) {if(text[at]=='-')sign=UINT64_C(0x8000000000000000);at++;}
    unsigned char digits[25];unsigned count=0,valid=0;int32_t exponent=0;
    while(at<length && digit(text[at])) {
        unsigned n=text[at++]-'0';valid=1;
        if(count || n) {if(count<25)digits[count++]=(unsigned char)n;else exponent++;}
    }
    if(at<length && text[at]=='.') {
        at++;
        while(at<length && digit(text[at])) {
            unsigned n=text[at++]-'0';valid=1;
            if(!count && !n)exponent--;
            else if(count<25) {digits[count++]=(unsigned char)n;exponent--;}
        }
    }
    if(valid && at<length && (text[at]=='e' || text[at]=='E' || text[at]=='d' || text[at]=='D')) {
        uint32_t next=at+1;int negative=0;
        if(next<length && (text[next]=='+' || text[next]=='-')) {negative=text[next]=='-';next++;}
        int32_t decimal=0;
        while(next<length && digit(text[next])) {unsigned n=text[next++]-'0';decimal=decimal<5201?decimal*10+(int32_t)n:5201;if(decimal>5201)decimal=5201;}
        exponent+=negative?-decimal:decimal;
    }
    if(valid) {
        result=sign;
        if(count) {
            if(count==25) {
                if(digits[23]>4)digits[23]++;
                count=24;exponent++;
            }
            while(!digits[count-1]) {count--;exponent++;}
            if(exponent>=400)result|=UINT64_C(0x7ff0000000000000);
            else if(exponent> -400) {
                struct wide value=integer(digits,count);
                if(exponent) {
                    value.limb[0]=0;unsigned positive=exponent>0,magnitude=positive?(unsigned)exponent:(unsigned)-exponent,row=0;
                    while(magnitude) {
                        unsigned n=magnitude&7;
                        if(n)value=multiply(value,&powers[positive][row][n-1]);
                        magnitude>>=3;row++;
                    }
                }
                result=binary64(&value,sign);
            }
        }
    }
    copy(out,&result,8);return 0;
}
