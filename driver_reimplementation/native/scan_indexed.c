/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_indexed.h"
enum { IX_MAGIC=0x31584449,IX_PALETTE=32,IX_ELIGIBLE=1056,IX_CACHE=2080,IX_ERRORS=67616,IX_BOUND=50136000 };
static void copy(void *out,const void *input,uint32_t n) {unsigned char *d=out;const unsigned char *s=input;for(uint32_t i=0;i<n;i++)d[i]=s[i];}
static uint32_t word(const unsigned char *p) {uint32_t n;copy(&n,p,4);return n;}
static int32_t signed_word(const unsigned char *p) {int32_t n;copy(&n,p,4);return n;}
static uint16_t half(const unsigned char *p) {uint16_t n;copy(&n,p,2);return n;}
static void put(unsigned char *p,uint32_t n) {copy(p,&n,4);}
static void put_signed(unsigned char *p,int32_t n) {copy(p,&n,4);}
static void put_half(unsigned char *p,uint16_t n) {copy(p,&n,2);}
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlap(const void *a,uint32_t n,const void *b,uint32_t k) {return (uintptr_t)a<(uintptr_t)b+k && (uintptr_t)b<(uintptr_t)a+n;}
static unsigned order(unsigned r,unsigned g,unsigned b) {
    unsigned mask=0,hi=r,lo=b;if(r<b) {mask=4;hi=b;lo=r;}
    if(g<lo)mask|=2;else lo=g;
    if(hi<lo)mask|=1;
    return mask;
}
static uint16_t nearest(const unsigned char *p,uint32_t n,unsigned r,unsigned g,unsigned b) {
    if(!(r|g|b)) {if(!(p[0]|p[1]|p[2]))return 0;const unsigned char *last=p+4*(n-1);if(!(last[0]|last[1]|last[2]))return (uint16_t)(n-1);}
    else if((r&g&b)==255) {const unsigned char *last=p+4*(n-1);if((last[0]&last[1]&last[2])==255)return (uint16_t)(n-1);if((p[0]&p[1]&p[2])==255)return 0;}
    uint32_t best=UINT32_MAX;uint16_t index=0;unsigned wanted=order(r,g,b);
    for(uint32_t i=0;i<n;i++) {
        if(!best)break;
        const unsigned char *color=p+4*i;int32_t db=(int32_t)color[0]-(int32_t)b,dg=(int32_t)color[1]-(int32_t)g,dr=(int32_t)color[2]-(int32_t)r;
        uint32_t distance=(uint32_t)(db*db+dg*dg+dr*dr);
        if(distance<best || (distance==best && order(color[2],color[1],color[0])==wanted)) {best=distance;index=(uint16_t)i;}
    }
    return index;
}
uint16_t ix_palette_nearest(const struct tw_palette *p,uint32_t r,uint32_t g,uint32_t b,uint16_t *index) {
    if(!range(p,sizeof(*p)) || !range(index,2) || !p->count || p->count>256 || r>255 || g>255 || b>255 || overlap(p,sizeof(*p),index,2))return TWC_CC_BADVALUE;
    *index=nearest(&p->colors[0][0],p->count,r,g,b);return 0;
}
static void fixed_color(unsigned bits,unsigned i,unsigned char *color) {
    unsigned r=0,g=0,b=0;
    if(bits<=2)r=g=b=i*255/((1u<<bits)-1);
    else if(bits==4) {
        if(i==8)r=g=b=192;
        else {unsigned level=i<8?128:255;r=(i&1)?level:0;g=(i&2)?level:0;b=(i&4)?level:0;}
    } else {
        unsigned bb=bits==3 || bits==5?1:2,gb=bits>=7?3:bits>=5?2:1,rb=bits-bb-gb;
        unsigned bm=(1u<<bb)-1,gm=(1u<<gb)-1,rm=(1u<<rb)-1;
        b=((i&bm)*255+bm/2)/bm;g=(((i>>bb)&gm)*255+gm/2)/gm;r=(((i>>(bb+gb))&rm)*255+rm/2)/rm;
    }
    color[0]=(unsigned char)b;color[1]=(unsigned char)g;color[2]=(unsigned char)r;color[3]=0;
}
static void web_color(unsigned i,unsigned char *color) {color[0]=(unsigned char)(i<216?(i%6)*51:0);color[1]=(unsigned char)(i<216?((i/6)%6)*51:0);color[2]=(unsigned char)(i<216?(i/36)*51:0);color[3]=0;}
uint16_t ix_palette_fixed(uint16_t bits,struct tw_palette *out) {
    if(bits<1 || bits>8 || !range(out,sizeof(*out)))return TWC_CC_BADVALUE;
    out->count=1u<<bits;for(unsigned i=0;i<256;i++)if(i<out->count)fixed_color(bits,i,out->colors[i]);else for(unsigned c=0;c<4;c++)out->colors[i][c]=0;
    return 0;
}
uint16_t ix_palette_web(struct tw_palette *out) {
    if(!range(out,sizeof(*out)))return TWC_CC_BADVALUE;
    out->count=256;for(unsigned i=0;i<256;i++)web_color(i,out->colors[i]);return 0;
}
static unsigned classify(const struct tw_palette *palette) {
    unsigned bits=1;while((1u<<bits)<palette->count)bits++;
    int match=1;unsigned char color[4];
    for(unsigned i=0;i<palette->count;i++) {fixed_color(bits,i,color);for(unsigned c=0;c<4;c++)if(color[c]!=palette->colors[i][c])match=0;}
    if(match)return bits+1;
    if(bits==8) {
        match=1;for(unsigned i=0;i<palette->count;i++) {web_color(i,color);for(unsigned c=0;c<4;c++)if(color[c]!=palette->colors[i][c])match=0;}
        if(match)return 10;
    }
    return 0;
}
uint16_t ix_dither_size(uint32_t width,uint32_t *bytes) {
    if(!bytes || !width || width>65535)return TWC_CC_BADVALUE;
    *bytes=IX_ERRORS+12*(width+2);return 0;
}
static unsigned bucket(unsigned r,unsigned g,unsigned b) {return ((r&248)<<7)|((g&248)<<2)|(b>>3);}
uint16_t ix_dither_init_match(uint32_t width,const struct tw_palette *palette,const uint32_t *match,void *memory,uint32_t capacity) {
    uint32_t bytes;uint16_t cc=ix_dither_size(width,&bytes);if(cc)return cc;
    if(capacity<bytes || !range(memory,bytes) || !range(palette,sizeof(*palette)) || !palette->count || palette->count>256 || overlap(memory,bytes,palette,sizeof(*palette)))return TWC_CC_BADVALUE;
    if(match) {
        if(!range(match,131072) || overlap(match,131072,memory,bytes))return TWC_CC_BADVALUE;
        for(unsigned i=0;i<32768;i++)if(word((const unsigned char *)match+4*i)>256)return TWC_CC_BADVALUE;
    }
    unsigned kind=match?1:classify(palette);unsigned char *s=memory;for(uint32_t i=0;i<bytes;i++)s[i]=0;
    put(s,IX_MAGIC);put(s+4,width);put(s+12,kind);put(s+16,palette->count);copy(s+IX_PALETTE,palette->colors,palette->count*4);
    if(kind<=1) {
        unsigned count=0;
        for(unsigned i=0;i<palette->count;i++)if(!(palette->colors[i][3]&3)) {
            copy(s+IX_ELIGIBLE+4*count,palette->colors[i],3);s[IX_ELIGIBLE+4*count+3]=(unsigned char)i;count++;
        }
        put(s+20,count);const unsigned char *colors=s+(count?IX_ELIGIBLE:IX_PALETTE);unsigned n=count?count:palette->count;
        if(match)for(unsigned i=0;i<32768;i++)put_half(s+IX_CACHE+2*i,(uint16_t)word((const unsigned char *)match+4*i));
        for(unsigned i=0;i<n;i++) {unsigned key=bucket(colors[4*i+2],colors[4*i+1],colors[4*i]);if(!half(s+IX_CACHE+2*key))put_half(s+IX_CACHE+2*key,(uint16_t)(i+1));}
    }
    return 0;
}
uint16_t ix_dither_init(uint32_t width,const struct tw_palette *palette,void *memory,uint32_t capacity) {
    return ix_dither_init_match(width,palette,NULL,memory,capacity);
}
static int32_t clamp(int32_t n) {return n<0?0:n>255?255:n;}
static unsigned fast(unsigned kind,unsigned r,unsigned g,unsigned b) {
    switch(kind) {
    case 2:return (2*r+5*g+b+4)>>10;
    case 3:return (2*r+5*g+b+4)>>9;
    case 4:return (r&128)>>5 | (g&128)>>6 | b>>7;
    case 5:{unsigned n=(b&128)>>5 | (g&128)>>6 | r>>7;return n?n|8:0;}
    case 6:return (r&192)>>3 | (g&192)>>5 | b>>7;
    case 7:return (r&192)>>2 | (g&192)>>4 | b>>6;
    case 8:return (r&192)>>1 | (g&224)>>3 | b>>6;
    case 9:return (r&224) | (g&224)>>3 | b>>6;
    default:return (r/51)*36+(g/51)*6+b/51;
    }
}
uint16_t ix_dither_row(const unsigned char *input,uint32_t width,void *output,uint32_t capacity,void *memory,uint32_t state_capacity) {
    uint32_t bytes;uint16_t cc=ix_dither_size(width,&bytes);if(cc)return cc;
    unsigned char *s=memory,*out=output;
    if(capacity<width || state_capacity<bytes || !range(input,3*width) || !range(out,width) || !range(s,bytes) ||
       (input!=out && overlap(input,3*width,out,width)) || overlap(input,3*width,s,bytes) || overlap(out,width,s,bytes))return TWC_CC_BADVALUE;
    unsigned kind=word(s+12),count=word(s+16),eligible=word(s+20);
    if(word(s)!=IX_MAGIC || word(s+4)!=width || word(s+8)>=65535 || kind>10 || !count || count>256 || eligible>count || word(s+24) || word(s+28))return TWC_CC_BADVALUE;
    if(kind<=1)for(unsigned i=0;i<32768;i++)if(half(s+IX_CACHE+2*i)>(kind==1?256:eligible?eligible:count))return TWC_CC_BADVALUE;
    for(uint32_t i=IX_ERRORS;i<bytes;i+=4) {int32_t value=signed_word(s+i);if(value< -IX_BOUND || value>IX_BOUND)return TWC_CC_BADVALUE;}
    int32_t carry[3];unsigned char *errors[3];
    for(unsigned c=0;c<3;c++) {errors[c]=s+IX_ERRORS+4*c*(width+2);carry[c]=signed_word(errors[c]+4)/16;put_signed(errors[c]+4,0);}
    for(uint32_t x=0;x<width;x++) {
        int32_t values[3]={clamp(input[3*x+2]+carry[0]),clamp(input[3*x+1]+carry[1]),clamp(input[3*x]+carry[2])};
        unsigned index;
        if(kind>=2)index=fast(kind,(unsigned)values[0],(unsigned)values[1],(unsigned)values[2]);
        else if(!eligible)index=0;
        else {
            unsigned key=bucket((unsigned)values[0],(unsigned)values[1],(unsigned)values[2]);uint16_t cached=half(s+IX_CACHE+2*key);
            if(!cached) {cached=(uint16_t)(1+nearest(s+IX_ELIGIBLE,eligible,(unsigned)values[0]&248,(unsigned)values[1]&248,(unsigned)values[2]&248));put_half(s+IX_CACHE+2*key,cached);}
            index=s[IX_ELIGIBLE+4*(cached-1)+3];
        }
        out[x]=(unsigned char)index;
        for(unsigned c=0;c<3;c++) {
            int32_t error=values[c]-s[IX_PALETTE+4*index+2-c];unsigned char *p=errors[c]+4*x;
            carry[c]=(signed_word(p+8)+7*error)/16;put_signed(p+8,error);put_signed(p+4,signed_word(p+4)+5*error);put_signed(p,signed_word(p)+3*error);
        }
    }
    put(s+8,word(s+8)+1);return 0;
}
