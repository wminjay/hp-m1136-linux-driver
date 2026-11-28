/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_dib.h"
#include "twain_palette.h"
static void put16(unsigned char *p,uint16_t n) {p[0]=(unsigned char)n;p[1]=(unsigned char)(n>>8);}
static void put32(unsigned char *p,uint32_t n) {
    for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(n>>(8*i));
}
static uint16_t dib_size(const struct tw_page *p,uint32_t colors,uint32_t *size) {
    if(!p || !size || !p->data || !p->width || p->width>65535 || !p->height || p->height>65535 ||
       !p->x_dpi || p->x_dpi>32767 || !p->y_dpi || p->y_dpi>32767 ||
       p->pixel_type>3 || (p->pixel_type==3 && (!colors || colors>256)))return TWC_CC_BADVALUE;
    uint32_t row=p->pixel_type==0?(p->width+7)/8:p->width*(p->pixel_type==2?3u:1u);
    if(p->stride<row || (p->pixel_type==0 && ((p->stride&3) || p->stride<((row+3)&~3u))) ||
       p->stride>TWC_MIN_BUFFER || p->height>TWC_MAX_PAGE/p->stride ||
       p->bytes!=p->height*p->stride)return TWC_CC_BADVALUE;
    uint32_t stride=(row+3)&~3u,header=40+(p->pixel_type==0?8:p->pixel_type==1?1024:p->pixel_type==3?4*colors:0);
    if(p->height>(TWC_MAX_PAGE-header)/stride)return TWC_CC_LOWMEMORY;
    *size=header+stride*p->height;return 0;
}
uint16_t tw_dib_size(const struct tw_page *p,uint32_t *size) {return dib_size(p,0,size);}
uint16_t tw_dib_encode(const struct tw_page *p,void *output,uint32_t capacity) {
    return tw_dib_palette_encode(p,NULL,output,capacity);
}
uint16_t tw_dib_palette_size(const struct tw_page *p,const struct tw_palette *palette,uint32_t *size) {
    if(!tw_palette_valid(p,palette))return TWC_CC_BADVALUE;
    return dib_size(p,p && p->pixel_type==3?palette->count:0,size);
}
uint16_t tw_dib_palette_encode(const struct tw_page *p,const struct tw_palette *palette,void *output,uint32_t capacity) {
    uint32_t size;uint16_t cc=tw_dib_palette_size(p,palette,&size);if(cc)return cc;
    uintptr_t dest=(uintptr_t)output,src=(uintptr_t)p->data;
    if(!output || capacity<size || dest>UINTPTR_MAX-size || src>UINTPTR_MAX-p->bytes ||
       (dest<src+p->bytes && src<dest+size))return TWC_CC_BADVALUE;
    if(palette) {
        uintptr_t address=(uintptr_t)palette;uint32_t bytes=4+4*palette->count;
        if(address>UINTPTR_MAX-bytes || (dest<address+bytes && address<dest+size))return TWC_CC_BADVALUE;
    }
    unsigned char *d=output;for(uint32_t i=0;i<size;i++)d[i]=0;
    uint32_t components=p->pixel_type==2?3:1,row=p->pixel_type==0?(p->width+7)/8:p->width*components,stride=(row+3)&~3u;
    put32(d,40);put32(d+4,p->width);put32(d+8,p->height);put16(d+12,1);put16(d+14,(uint16_t)(p->pixel_type==0?1:8*components));
    put32(d+20,stride*p->height);put32(d+24,(p->x_dpi*10000+127)/254);put32(d+28,(p->y_dpi*10000+127)/254);
    uint32_t header=40;
    if(p->pixel_type==0) {
        put32(d+32,2);header+=8;d[44]=d[45]=d[46]=255;
    } else if(p->pixel_type==1 || p->pixel_type==3) {
        uint32_t count=p->pixel_type==1?256:palette->count;put32(d+32,count);header+=4*count;
        if(p->pixel_type==1)for(unsigned i=0;i<256;i++)d[40+4*i]=d[41+4*i]=d[42+4*i]=(unsigned char)i;
    }
    if(palette)for(uint32_t i=0;i<palette->count;i++)for(unsigned c=0;c<4;c++)d[40+4*i+c]=p->pixel_type==3 && c==3?0:palette->colors[i][c];
    for(uint32_t y=0;y<p->height;y++) {
        const unsigned char *source=p->data+y*p->stride;
        unsigned char *row=d+header+(p->height-1-y)*stride;
        if(p->pixel_type==0) {
            for(uint32_t x=0;x<(p->width+7)/8;x++)row[x]=source[x];
            if(p->width&7)row[(p->width-1)/8]&=(unsigned char)(255u<<(8-(p->width&7)));
        } else for(uint32_t x=0;x<p->width;x++) {
            if(components==1)row[x]=source[x];
            else {row[3*x]=source[3*x+2];row[3*x+1]=source[3*x+1];row[3*x+2]=source[3*x];}
        }
    }
    return 0;
}
uint16_t tw_bw_pack_gray(const struct tw_page *p,void *out,uint32_t capacity,uint16_t threshold) {
    if(!p || !p->data || !out || p->pixel_type!=1 || threshold>255 ||
       !p->width || p->width>65535 || !p->height || p->height>65535 ||
       !p->x_dpi || p->x_dpi>32767 || !p->y_dpi || p->y_dpi>32767 ||
       p->stride<p->width || p->stride>TWC_MIN_BUFFER ||
       p->height>TWC_MAX_PAGE/p->stride || p->bytes!=p->height*p->stride)return TWC_CC_BADVALUE;
    uint32_t stride=(((p->width+7)/8)+3)&~3u;
    if(p->height>TWC_MAX_PAGE/stride)return TWC_CC_LOWMEMORY;
    uint32_t size=stride*p->height;uintptr_t dest=(uintptr_t)out,src=(uintptr_t)p->data;
    if(capacity<size || dest>UINTPTR_MAX-size || src>UINTPTR_MAX-p->bytes ||
       (dest!=src && dest<src+p->bytes && src<dest+size))return TWC_CC_BADVALUE;
    unsigned char *d=out;
    for(uint32_t i=0;i<p->height;i++) {
        uint32_t y=dest==src && stride>p->stride?p->height-1-i:i;
        const unsigned char *source=p->data+y*p->stride;unsigned char *row=d+y*stride;
        uint32_t x=0,j=0;
        while(x<p->width) {
            unsigned char value=0;
            for(unsigned bit=0;bit<8 && x<p->width;bit++,x++)
                if(source[x]>=threshold)value|=(unsigned char)(128u>>bit);
            row[j++]=value;
        }
        for(;j<stride;j++)row[j]=0;
    }
    return 0;
}
uint16_t tw_brightness_threshold(int16_t brightness,uint16_t *out) {
    if(!out || brightness < -1000 || brightness > 1000)return TWC_CC_BADVALUE;
    *out=(uint16_t)(255-(((int32_t)brightness+1000)*255+1000)/2000);return 0;
}
uint16_t tw_brightness_table(uint16_t pixel,uint16_t mechanism,int16_t brightness,unsigned char *out) {
    if(!out || pixel>2 || mechanism>2 || brightness < -1000 || brightness > 1000)return TWC_CC_BADVALUE;
    uint16_t threshold=0;int32_t offset=0;
    if(pixel==0)(void)tw_brightness_threshold(brightness,&threshold);
    else if(pixel==1 && mechanism==2) {
        int32_t scaled=(int32_t)brightness*128;
        /* The native interpolation rounds positive fractions half upward,
         * but truncates negative values towards zero. */
        offset=(scaled+(scaled>0?500:0))/1000;
    } else offset=((int32_t)brightness*255+500)/1000;
    for(unsigned i=0;i<256;i++) {
        int32_t value=(int32_t)i+offset;
        out[i]=pixel==0?(i>=threshold?255:0):(unsigned char)(value<0?0:value>255?255:value);
    }
    return 0;
}
uint16_t tw_brightness_apply(const struct tw_page *p,void *out,uint32_t capacity,int16_t brightness,uint16_t mechanism) {
    if(!p || !p->data || !out || (p->pixel_type!=1 && p->pixel_type!=2) ||
       !p->width || p->width>65535 || !p->height || p->height>65535 ||
       !p->x_dpi || p->x_dpi>32767 || !p->y_dpi || p->y_dpi>32767 ||
       p->stride<p->width*(p->pixel_type==1?1u:3u) || p->stride>TWC_MIN_BUFFER ||
       p->height>TWC_MAX_PAGE/p->stride || p->bytes!=p->height*p->stride)return TWC_CC_BADVALUE;
    uintptr_t dest=(uintptr_t)out,src=(uintptr_t)p->data;
    if(capacity<p->bytes || dest>UINTPTR_MAX-p->bytes || src>UINTPTR_MAX-p->bytes ||
       (dest!=src && dest<src+p->bytes && src<dest+p->bytes))return TWC_CC_BADVALUE;
    unsigned char table[256];uint16_t cc=tw_brightness_table(p->pixel_type,mechanism,brightness,table);if(cc)return cc;
    unsigned char *d=out;
    for(uint32_t i=0;i<p->bytes;i++)d[i]=p->data[i];
    uint32_t row=p->width*(p->pixel_type==1?1u:3u);
    for(uint32_t y=0;y<p->height;y++)for(uint32_t x=0;x<row;x++)d[y*p->stride+x]=table[d[y*p->stride+x]];
    return 0;
}
