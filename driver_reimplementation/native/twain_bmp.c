/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_bmp.h"
#include "twain_palette.h"
static void put32(unsigned char *p,uint32_t n) {for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(n>>(8*i));}
uint16_t tw_bmp_size(const struct tw_page *p,uint32_t *bytes,uint32_t *row_size) {
    if(!p || !bytes || !row_size || !p->data || !p->width || p->width>65535 || !p->height || p->height>65535 ||
       !p->x_dpi || p->x_dpi>32767 || !p->y_dpi || p->y_dpi>32767 ||
       p->pixel_type>3)return TWC_CC_BADVALUE;
    uint32_t input=p->pixel_type==0?((((p->width+7)/8)+3)&~3u):p->width*(p->pixel_type==2?3u:1u);
    if(p->stride<input || (p->pixel_type==0 && (p->stride&3)) || p->stride>TWC_MIN_BUFFER || p->height>TWC_MAX_PAGE/p->stride ||
       p->bytes!=p->height*p->stride)return TWC_CC_BADVALUE;
    uint32_t stride=(p->width*3+3)&~3u;
    if(p->height>(UINT32_MAX-54)/stride)return TWC_CC_LOWMEMORY;
    *bytes=54+stride*p->height;*row_size=stride;return 0;
}
uint16_t tw_bmp_encode(const struct tw_page *p,void *scratch,uint32_t capacity,void *ctx,
    uint16_t (*write)(void *,const void *,uint32_t)) {
    return tw_bmp_palette_encode(p,NULL,scratch,capacity,ctx,write);
}
uint16_t tw_bmp_palette_size(const struct tw_page *p,const struct tw_palette *palette,uint32_t *bytes,uint32_t *stride) {
    if(!tw_palette_valid(p,palette))return TWC_CC_BADVALUE;
    return tw_bmp_size(p,bytes,stride);
}
uint16_t tw_bmp_palette_encode(const struct tw_page *p,const struct tw_palette *palette,void *scratch,uint32_t capacity,void *ctx,
    uint16_t (*write)(void *,const void *,uint32_t)) {
    uint32_t bytes,stride;uint16_t cc=tw_bmp_palette_size(p,palette,&bytes,&stride);if(cc)return cc;
    uintptr_t row_address=(uintptr_t)scratch,src=(uintptr_t)p->data;
    if(!scratch || capacity<stride || !write || row_address>UINTPTR_MAX-stride || src>UINTPTR_MAX-p->bytes ||
       (row_address<src+p->bytes && src<row_address+stride))return TWC_CC_BADVALUE;
    if(palette) {
        uintptr_t address=(uintptr_t)palette;uint32_t size=4+4*palette->count;
        if(address>UINTPTR_MAX-size || (row_address<address+size && address<row_address+stride))return TWC_CC_BADVALUE;
    }
    unsigned char header[54]={0};header[0]='B';header[1]='M';put32(header+2,bytes);put32(header+10,54);
    put32(header+14,40);put32(header+18,p->width);put32(header+22,p->height);header[26]=1;header[28]=24;
    put32(header+34,bytes-54);put32(header+38,(p->x_dpi*10000+127)/254);put32(header+42,(p->y_dpi*10000+127)/254);
    cc=write(ctx,header,sizeof(header));if(cc)return cc;
    unsigned char *row=scratch;
    for(uint32_t y=p->height;y>0;y--) {
        const unsigned char *source=p->data+(y-1)*p->stride;
        for(uint32_t x=0;x<p->width;x++) {
            if(palette) {
                uint32_t index=p->pixel_type==0?((source[x/8]&(128u>>(x&7)))?1u:0u):source[x];
                for(unsigned c=0;c<3;c++)row[3*x+c]=palette->colors[index][c];
            } else if(p->pixel_type==0)row[3*x]=row[3*x+1]=row[3*x+2]=(source[x/8]&(128u>>(x&7)))?255:0;
            else if(p->pixel_type==1)row[3*x]=row[3*x+1]=row[3*x+2]=source[x];
            else {row[3*x]=source[3*x+2];row[3*x+1]=source[3*x+1];row[3*x+2]=source[3*x];}
        }
        for(uint32_t x=p->width*3;x<stride;x++)row[x]=0;
        cc=write(ctx,row,stride);if(cc)return cc;
    }
    return 0;
}
