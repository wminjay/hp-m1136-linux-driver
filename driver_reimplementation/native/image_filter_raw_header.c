/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "image_filter_raw.h"
#define IFR_FAIL ((int32_t)0x80004005u)
static uint32_t u32(const unsigned char *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static void put(unsigned char *p,uint32_t n) {for(unsigned i=0;i<4;i++)p[i]=(unsigned char)(n>>(8*i));}
static void zero(void *p,size_t n) {unsigned char *b=p;for(size_t i=0;i<n;i++)b[i]=0;}
static int32_t dpi_to_ppm(uint32_t mode,uint32_t n,int32_t *out) {
    if(mode==IMF_X86) {uint64_t product=(uint64_t)n*10320609u;product>>=18;if(product>INT32_MAX)return IMF_INVALIDARG;*out=(int32_t)product;}
    else {volatile float input=(float)n,result=input*0x1.3af5c2p+5f;if(result>=2147483648.0f)return IMF_INVALIDARG;*out=(int32_t)result;}
    return 0;
}
static int32_t ppm_to_dpi(uint32_t mode,int32_t n) {
    if(mode==IMF_X86) {
        uint64_t numerator=(uint64_t)(n<0?-(int64_t)n:n)<<18,divisor=UINT64_C(10320609)<<31;uint32_t quotient=0;
        for(uint32_t bit=0x80000000u;bit;bit>>=1,divisor>>=1)if(numerator>=divisor) {numerator-=divisor;quotient|=bit;}
        return n<0?-(int32_t)quotient:(int32_t)quotient;
    }
    volatile float input=(float)n,result=input/0x1.3af5c2p+5f;return (int32_t)result;
}
int32_t ifr_header(uint32_t mode,uint32_t direction,const unsigned char *in,unsigned char *out) {
    if(!in||!out||(mode!=IMF_X86 && mode!=IMF_X64))return IMF_INVALIDARG;
    if(direction==IFR_RAW_TO_BMP) {
        if(u32(in)!=0x57415257 || u32(in+4)!=0x10000 || u32(in+8)!=80 || u32(in+32)!=24 || u32(in+36)!=3 ||
           in[44]!=8 || in[45]!=8 || in[46]!=8 || u32(in+52) || u32(in+76))return IFR_FAIL;
        uint32_t w=u32(in+20),h=u32(in+24);int32_t x,y;
        if(!w||!h||w>INT32_MAX||h>INT32_MAX)return IMF_INVALIDARG;
        int32_t hr=dpi_to_ppm(mode,u32(in+12),&x);if(hr<0)return hr;
        hr=dpi_to_ppm(mode,u32(in+16),&y);if(hr<0)return hr;
        zero(out,54);out[0]='B';out[1]='M';put(out+2,14);put(out+10,54);put(out+14,40);put(out+18,w);
        put(out+22,u32(in+60)==2?h:(uint32_t)(-(int32_t)h));out[26]=1;out[28]=24;put(out+34,u32(in+68));put(out+38,(uint32_t)x);put(out+42,(uint32_t)y);
        return 0;
    }
    if(direction!=IFR_BMP_TO_RAW)return IMF_INVALIDARG;
    uint32_t w=u32(in+18),h=u32(in+22);
    if(in[0]!='B'||in[1]!='M'||u32(in+10)!=54||u32(in+14)!=40||!w||!h||w>INT32_MAX/3u||h>INT32_MAX||
       in[26]!=1||in[27]||in[28]!=24||in[29]||u32(in+30))return IFR_FAIL;
    zero(out,80);put(out,0x57415257);put(out+4,0x10000);put(out+8,80);
    put(out+12,(uint32_t)ppm_to_dpi(mode,(int32_t)u32(in+38)));put(out+16,(uint32_t)ppm_to_dpi(mode,(int32_t)u32(in+42)));
    put(out+20,w);put(out+24,h);put(out+28,w*3);put(out+32,24);put(out+36,3);put(out+40,6);out[44]=out[45]=out[46]=8;
    /* Acquired converters wrote biSizeImage to BOTH PhotometricInterp and
     * RawDataSize; retained here, along with tight row length and BGR payload.
     */
    put(out+56,u32(in+34));put(out+60,2);put(out+64,80);put(out+68,u32(in+34));return 0;
}

static int32_t scan_dimensions(struct ifr_scan_layout *layout) {
    if(!layout->width || layout->width>IFR_SCAN_MAX_ROW/3 || !layout->height)return IMF_INVALIDARG;
    layout->stride=((layout->width*layout->depth+31)/32)*4;
    layout->bmp_stride=(layout->width*3+3)&~3u;
    uint32_t header=layout->palette_size?IFR_BMP_HEADER+layout->palette_size:80;
    if(layout->height>(INT32_MAX-IFR_BMP_HEADER)/layout->bmp_stride ||
        layout->height>(INT32_MAX-header)/layout->stride)return IMF_INVALIDARG;
    layout->size=layout->height*layout->stride;
    layout->bmp_size=layout->height*layout->bmp_stride;
    return 0;
}

void ifr_scan_encode_bmp(const struct ifr_scan_layout *layout,unsigned char *bmp,int intermediate) {
    uint32_t offset=IFR_BMP_HEADER+(intermediate?0:layout->palette_size);
    uint32_t size=intermediate?layout->bmp_size:layout->size;
    zero(bmp,IFR_BMP_HEADER);
    bmp[0]='B';bmp[1]='M';put(bmp+2,offset+size);put(bmp+10,offset);put(bmp+14,40);
    put(bmp+18,layout->width);
    put(bmp+22,layout->line_order==1?(uint32_t)-(int32_t)layout->height:layout->height);
    bmp[26]=1;bmp[28]=intermediate?24:(unsigned char)layout->depth;put(bmp+34,size);
    put(bmp+38,layout->x_ppm);put(bmp+42,layout->y_ppm);put(bmp+46,(offset-IFR_BMP_HEADER)/4);
}

int32_t ifr_scan_read_bmp(const unsigned char *bmp,struct ifr_scan_layout *out) {
    int32_t height=(int32_t)u32(bmp+22);
    uint32_t depth=bmp[28],colors=u32(bmp+46);
    if(bmp[0]!='B'||bmp[1]!='M'||u32(bmp+6)||u32(bmp+14)!=40||height==INT32_MIN||
        bmp[26]!=1||bmp[27]||bmp[29]||u32(bmp+30)||(depth!=24 && depth!=8 && depth!=1))
        return IMF_INVALIDARG;
    uint32_t entries=depth==24?0:1u<<depth;
    if((colors && colors!=entries)||u32(bmp+50)>entries)return IMF_INVALIDARG;
    struct ifr_scan_layout layout={.width=u32(bmp+18),.height=(uint32_t)(height<0?-height:height),
        .datatype=depth==24?7:2,.line_order=height<0?1:2,.depth=depth,
        .x_ppm=u32(bmp+38),.y_ppm=u32(bmp+42),.palette_size=4*entries};
    if(scan_dimensions(&layout)<0||u32(bmp+10)!=IFR_BMP_HEADER+layout.palette_size||
        u32(bmp+2)!=IFR_BMP_HEADER+layout.palette_size+layout.size||
        (u32(bmp+34) && u32(bmp+34)!=layout.size))return IMF_INVALIDARG;
    *out=layout;
    return 0;
}

int32_t ifr_scan_to_bmp(const unsigned char *raw,unsigned char *bmp,struct ifr_scan_layout *out) {
    if(!raw || !bmp || !out)return IMF_INVALIDARG;
    struct ifr_scan_layout layout={.x_dpi=u32(raw+12),.y_dpi=u32(raw+16),.width=u32(raw+20),
        .height=u32(raw+24),.datatype=u32(raw+40),.line_order=u32(raw+60),.depth=u32(raw+32),.photo=u32(raw+56)};
    int gray=layout.datatype==2;
    if(u32(raw)!=0x57415257 || u32(raw+4)!=0x10000 || u32(raw+8)!=80 ||
        !layout.x_dpi || !layout.y_dpi || layout.x_dpi>1200 || layout.y_dpi>1200 ||
        u32(raw+36)!=(gray?1u:3u) || u32(raw+44)!=(gray?layout.depth:0x00080808) || u32(raw+48) || u32(raw+52) ||
        (layout.line_order!=1 && layout.line_order!=2) || u32(raw+64)!=80 || u32(raw+72) || u32(raw+76))
        return IMF_INVALIDARG;
    if(gray) {
        if((layout.depth!=1 && layout.depth!=8) || layout.photo>1)return IMF_INVALIDARG;
    } else {
        if(layout.depth!=24 || (layout.datatype!=6 && layout.datatype!=7))return IMF_INVALIDARG;
        layout.photo=0;
    }
    if(scan_dimensions(&layout)<0 || u32(raw+28)!=layout.stride || u32(raw+68)!=layout.size)return IMF_INVALIDARG;
    layout.x_ppm=(layout.x_dpi*10000+127)/254;
    layout.y_ppm=(layout.y_dpi*10000+127)/254;
    ifr_scan_encode_bmp(&layout,bmp,1);
    *out=layout;
    return 0;
}

int32_t ifr_scan_rendered(const unsigned char *bmp,struct ifr_scan_layout *layout,int32_t rotation) {
    if(rotation<0 || rotation>3)return IMF_INVALIDARG;
    layout->width=u32(bmp+18);layout->height=u32(bmp+22);
    if(bmp[0]!='B' || bmp[1]!='M' || u32(bmp+10)!=54 || u32(bmp+14)!=40 ||
        bmp[26]!=1 || bmp[27] || bmp[28]!=24 || bmp[29] || u32(bmp+30) ||
        layout->height>INT32_MAX || scan_dimensions(layout)<0 ||
        u32(bmp+2)!=54+layout->bmp_size || u32(bmp+34)!=layout->bmp_size)
        return IMF_INVALIDARG;
    if(rotation&1) {
        uint32_t dpi=layout->x_dpi,ppm=layout->x_ppm;
        layout->x_dpi=layout->y_dpi;layout->y_dpi=dpi;
        layout->x_ppm=layout->y_ppm;layout->y_ppm=ppm;
    }
    return 0;
}

void ifr_scan_encode_raw(const struct ifr_scan_layout *layout,unsigned char *raw) {
    zero(raw,80);
    put(raw,0x57415257);put(raw+4,0x10000);put(raw+8,80);
    put(raw+12,layout->x_dpi);put(raw+16,layout->y_dpi);put(raw+20,layout->width);put(raw+24,layout->height);
    int gray=layout->datatype==2;
    put(raw+28,layout->stride);put(raw+32,layout->depth);put(raw+36,gray?1:3);
    put(raw+40,layout->datatype);put(raw+44,gray?layout->depth:0x00080808);
    put(raw+56,layout->photo);put(raw+60,layout->line_order);put(raw+64,80);put(raw+68,layout->size);
}
