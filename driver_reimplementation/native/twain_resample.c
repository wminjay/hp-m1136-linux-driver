/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_resample.h"
#include "twain_color.h"
_Static_assert(sizeof(float)==4 && sizeof(double)==8,"binary32/binary64 storage");
#if defined(_WIN32)
__declspec(selectany) int _fltused=0;
#endif
static void copy(void *d,const void *s,uint32_t n) {unsigned char *a=d;const unsigned char *b=s;for(uint32_t i=0;i<n;i++)a[i]=b[i];}
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlap(const void *a,uint32_t na,const void *b,uint32_t nb) {
    return (uintptr_t)a<(uintptr_t)b+nb && (uintptr_t)b<(uintptr_t)a+na;
}
static int disjoint(const void *const *p,const uint32_t *n,unsigned count) {
    for(unsigned i=0;i<count;i++) {
        if(!range(p[i],n[i]))return 0;
        for(unsigned j=0;j<i;j++)if(overlap(p[i],n[i],p[j],n[j]))return 0;
    }
    return 1;
}
static float stored(double v) {volatile float value=(float)v;return value;}
static uint32_t integral(double value) {
    /* All callers supply finite nonnegative values below 32768. Decode the
     * binary64 integer part without an MSVC _ftol runtime or SSE2 dependency
     * in the x86 build. The constant word shift needs no 64-bit arithmetic
     * helper; source and integer representations use the same byte order. */
    uint64_t bits;copy(&bits,&value,8);uint32_t high=(uint32_t)(bits>>32);
    int exponent=(int)((high>>20)&0x7ff)-1023;
    if(exponent<0)return 0;
    if(exponent>20)return UINT32_MAX;
    return ((high&0xfffff)|0x100000)>>(20-exponent);
}
static unsigned char clip(double value) {
    if(value<=0)return 0;
    if(value>=255)return 255;
    return (unsigned char)integral(value);
}
uint16_t tw_cubic_workspace(uint32_t src,uint32_t dst,uint16_t channels,uint32_t *out) {
    if(!out || !src || src>65535 || dst<src || dst>65535 || (channels!=1 && channels!=3))return TWC_CC_BADVALUE;
    uint32_t row=dst*channels,padded=(row+3)&~3u;
    *out=8*src*channels+4*padded+8*row;return 0;
}
static void coefficients(const unsigned char *p,uint32_t width,uint16_t channels,float *d,float *aux) {
    for(uint32_t c=0;c<channels;c++)d[c]=aux[c]=0;
    for(uint32_t x=1;x+1<width;x++)for(uint32_t c=0;c<channels;c++) {
        uint32_t i=x*channels+c;
        int rhs=6*((int)p[i-channels]-2*(int)p[i]+p[i+channels]);
        /* The acquired fast path resets both recurrence slots when rhs=0,
         * even if the preceding auxiliary value is nonzero. */
        if(!rhs)d[i]=aux[i]=0;
        else {
            float factor=stored(-1.0/((double)d[i-channels]+4.0));
            d[i]=factor;aux[i]=stored(((double)aux[i-channels]-rhs)*factor);
        }
    }
    if(width>1)for(uint32_t c=0;c<channels;c++)d[(width-1)*channels+c]=0;
    if(width>2) {
        for(uint32_t c=0;c<channels;c++)d[(width-2)*channels+c]=aux[(width-2)*channels+c];
        /* Preserve the original flat backward traversal. It starts at the
         * FIRST channel of width-3 and updates (width-4)*channels slots;
         * replacing it with a textbook per-channel spline changes pixels. */
        if(width>4) {
            uint32_t i=(width-3)*channels,count=(width-4)*channels;
            for(uint32_t k=0;k<count;k++,i--)d[i]=stored((double)d[i+channels]*d[i]+aux[i]);
        }
    }
}
static void weights(float fraction,float *remaining,float *left,float *right) {
    double f=fraction;*remaining=stored(1.0-f);double a=*remaining;
    *left=stored((a*a*a-a)/6.0);*right=stored((f*f*f-f)/6.0);
}
static void row(const unsigned char *p,uint32_t width,uint32_t dst,uint16_t channels,unsigned char *out,float *d,float *aux) {
    coefficients(p,width,channels,d,aux);
    float step=stored((double)width/dst),fraction=0;uint32_t index=0;
    for(uint32_t x=0;x<dst;x++) {
        uint32_t next=index+1<width?index+1:index;float remaining,left,right;weights(fraction,&remaining,&left,&right);
        for(uint32_t c=0;c<channels;c++) {
            uint32_t a=index*channels+c,b=next*channels+c;
            double value=(double)p[b]*fraction+(double)p[a]*remaining;
            value+=(double)left*d[a];value+=(double)right*d[b];
            out[x*channels+c]=clip(value+0.5);
        }
        if(!x) {
            uint32_t repeat=integral(0.5/(double)step);
            while(repeat && x+1<dst) {copy(out+(x+1)*channels,out+x*channels,channels);x++;repeat--;}
        }
        fraction=stored((double)fraction+step);
        if(fraction>=1) {fraction=stored((double)fraction-1.0);if(index+1<width)index++;}
    }
}
uint16_t tw_cubic_row8(const unsigned char *p,uint32_t width,uint32_t dst,uint16_t channels,unsigned char *out,float *d,float *aux) {
    uint32_t ignored;uint16_t cc=tw_cubic_workspace(width,dst,channels,&ignored);if(cc)return cc;
    uint32_t source=width*channels,output=dst*channels;const void *pointers[]={p,out,d,aux};const uint32_t sizes[]={source,output,4*source,4*source};
    if(((uintptr_t)d&3) || ((uintptr_t)aux&3) || !disjoint(pointers,sizes,4))return TWC_CC_BADVALUE;
    row(p,width,dst,channels,out,d,aux);return 0;
}
static void vertical_coefficients(const unsigned char *previous,const unsigned char *current,const unsigned char *next,const unsigned char *after,uint32_t count,float *left,float *right) {
    for(uint32_t i=0;i<count;i++) {
        float a=stored(((int)previous[i]-2*(int)current[i]+next[i])*1.5);
        float b=stored((6*((int)current[i]-2*(int)next[i]+after[i])-(double)a)*0.26666700839996337890625);
        right[i]=b;left[i]=stored((double)a-(double)b*0.25);
    }
}
static void vertical(const unsigned char *current,const unsigned char *next,uint32_t count,float fraction,unsigned char *out,const float *left,const float *right) {
    if(fraction<=0) {copy(out,current,count);return;}
    float remaining,l,r;weights(fraction,&remaining,&l,&r);
    for(uint32_t i=0;i<count;i++) {
        double value=(double)current[i]*remaining+(double)next[i]*fraction;
        value+=(double)left[i]*l;value+=(double)right[i]*r;
        out[i]=clip(value+0.5);
    }
}
uint16_t tw_cubic_vertical8(const unsigned char *previous,const unsigned char *current,const unsigned char *next,const unsigned char *after,uint32_t count,float fraction,unsigned char *out,float *left,float *right) {
    if(!count || count>65535*3u || !(fraction>=0 && fraction<=1) || ((uintptr_t)left&3) || ((uintptr_t)right&3))return TWC_CC_BADVALUE;
    const void *pointers[]={previous,current,next,after,out,left,right};const uint32_t sizes[]={count,count,count,count,count,4*count,4*count};
    /* Read-only rows may alias each other at replicated image boundaries. */
    for(unsigned i=0;i<7;i++) {
        if(!range(pointers[i],sizes[i]))return TWC_CC_BADVALUE;
        for(unsigned j=0;j<i;j++)if((i>=4 || j>=4) && overlap(pointers[i],sizes[i],pointers[j],sizes[j]))return TWC_CC_BADVALUE;
    }
    vertical_coefficients(previous,current,next,after,count,left,right);vertical(current,next,count,fraction,out,left,right);return 0;
}
static uint16_t load_row(const struct tw_page *p,uint32_t y,uint32_t width,uint16_t channels,unsigned char *out,float *d,float *aux,unsigned char *expanded,int legacy) {
    const unsigned char *source=p->data+y*p->stride;
    if(legacy) {
        uint16_t cc=p->pixel_type==0?tw_color_bw_to_bgr24(source,p->width,expanded,3*p->width):
            p->pixel_type==1?tw_color_gray_to_bgr24(source,p->width,expanded,3*p->width):
            tw_color_swap24(source,p->width,expanded,3*p->width);
        if(cc)return cc;
        source=expanded;
    }
    row(source,p->width,width,channels,out,d,aux);return 0;
}
static uint16_t enlarge(const struct tw_page *p,uint32_t width,uint32_t height,void *output,void *workspace,
    uint16_t channels,uint32_t output_stride,unsigned char *expanded,unsigned char *converted,unsigned char *dither,uint32_t dither_bytes,int legacy) {
    uint32_t src=p->width*channels,dst=width*channels,padded=(dst+3)&~3u;
    unsigned char *w=workspace,*out=output;float *d=(float *)w,*aux=d+src;
    unsigned char *rows[4];w+=8*src;
    for(unsigned i=0;i<4;i++) {rows[i]=w;w+=padded;uint32_t y=i<2?0:i-1;if(y>=p->height)y=p->height-1;
        uint16_t cc=load_row(p,y,width,channels,rows[i],d,aux,expanded,legacy);if(cc)return cc;}
    float *left=(float *)w,*right=left+dst;uint32_t base=0;float step=stored((double)p->height/height),fraction=0;
    vertical_coefficients(rows[0],rows[1],rows[2],rows[3],dst,left,right);
    for(uint32_t y=0;y<height;y++) {
        unsigned char *target=out+y*output_stride;
        vertical(rows[1],rows[2],dst,fraction,legacy?converted:target,left,right);
        if(legacy) {
            uint16_t cc;
            if(p->pixel_type==2)cc=tw_color_swap24(converted,width,target,output_stride);
            else if(p->pixel_type==1)cc=tw_color_bgr_to_gray8(converted,width,target,output_stride);
            else {
                for(uint32_t i=0;i<output_stride;i++)target[i]=0;
                cc=tw_bw_dither_row(converted,width,target,output_stride,dither,dither_bytes);
            }
            if(cc)return cc;
        }
        if(!y) {
            uint32_t repeat=integral(0.5/(double)step);
            while(repeat && y+1<height) {copy(out+(y+1)*output_stride,out+y*output_stride,output_stride);y++;repeat--;}
        }
        fraction=stored((double)fraction+step);
        if(fraction>=1) {
            fraction=stored((double)fraction-1.0);if(base+1<p->height)base++;
            unsigned char *old=rows[0];rows[0]=rows[1];rows[1]=rows[2];rows[2]=rows[3];rows[3]=old;
            uint32_t next=base+2;if(next>=p->height)next=p->height-1;
            uint16_t cc=load_row(p,next,width,channels,rows[3],d,aux,expanded,legacy);if(cc)return cc;
            vertical_coefficients(rows[0],rows[1],rows[2],rows[3],dst,left,right);
        }
    }
    return 0;
}
static int source_shape(const struct tw_page *p,uint32_t width,uint32_t height,uint32_t minimum) {
    return p && p->height && p->height<=65535 && height>=p->height && height<=65535 &&
        width>=p->width && p->stride>=minimum && p->stride<=TWC_MAX_PAGE/p->height && p->bytes==p->stride*p->height;
}
uint16_t tw_cubic_enlarge8(const struct tw_page *p,uint32_t width,uint32_t height,void *output,uint32_t capacity,void *workspace,uint32_t work_capacity) {
    if(!p || (p->pixel_type!=1 && p->pixel_type!=2))return TWC_CC_BADVALUE;
    uint16_t channels=p->pixel_type==1?1:3;uint32_t needed;uint16_t cc=tw_cubic_workspace(p->width,width,channels,&needed);if(cc)return cc;
    uint32_t dst=width*channels;
    if(!source_shape(p,width,height,p->width*channels) || height>TWC_MAX_PAGE/dst)return TWC_CC_BADVALUE;
    uint32_t bytes=dst*height;
    if(capacity<bytes || work_capacity<needed || ((uintptr_t)workspace&3))return TWC_CC_BADVALUE;
    const void *pointers[]={p->data,output,workspace,p};const uint32_t sizes[]={p->bytes,bytes,needed,sizeof(*p)};
    if(!disjoint(pointers,sizes,4))return TWC_CC_BADVALUE;
    return enlarge(p,width,height,output,workspace,channels,dst,NULL,NULL,NULL,0,0);
}
uint16_t tw_scan_enlarge_output(uint32_t width,uint32_t height,uint16_t pixel,uint32_t *stride,uint32_t *bytes) {
    if(!stride || !bytes || !width || width>65535 || !height || height>65535 || pixel>2)return TWC_CC_BADVALUE;
    uint32_t row=pixel==0?(((width+7)/8+3)&~3u):width*(pixel==1?1:3);
    if(height>TWC_MAX_PAGE/row)return TWC_CC_BADVALUE;
    *stride=row;*bytes=row*height;return 0;
}
uint16_t tw_scan_enlarge_workspace(uint32_t src,uint32_t dst,uint16_t pixel,uint32_t *bytes) {
    if(!bytes || pixel>2)return TWC_CC_BADVALUE;
    uint32_t base,dither=0;uint16_t cc=tw_cubic_workspace(src,dst,3,&base);if(cc)return cc;
    if(!pixel) {cc=tw_bw_dither_size(dst,&dither);if(cc)return cc;}
    *bytes=base+((3*src+3)&~3u)+((3*dst+3)&~3u)+dither;return 0;
}
uint16_t tw_scan_enlarge(const struct tw_page *p,uint32_t width,uint32_t height,void *output,uint32_t capacity,void *workspace,uint32_t work_capacity) {
    if(!p || p->pixel_type>2)return TWC_CC_BADVALUE;
    uint32_t stride,bytes,needed;uint16_t cc=tw_scan_enlarge_output(width,height,p->pixel_type,&stride,&bytes);if(cc)return cc;
    cc=tw_scan_enlarge_workspace(p->width,width,p->pixel_type,&needed);if(cc)return cc;
    uint32_t minimum=p->pixel_type==0?(((p->width+7)/8+3)&~3u):p->width*(p->pixel_type==1?1:3);
    if(!source_shape(p,width,height,minimum) || (!p->pixel_type && (p->stride&3)) ||
       capacity<bytes || work_capacity<needed || ((uintptr_t)workspace&3))return TWC_CC_BADVALUE;
    const void *pointers[]={p->data,output,workspace,p};const uint32_t sizes[]={p->bytes,bytes,needed,sizeof(*p)};
    if(!disjoint(pointers,sizes,4))return TWC_CC_BADVALUE;
    uint32_t base;cc=tw_cubic_workspace(p->width,width,3,&base);if(cc)return cc;
    unsigned char *expanded=(unsigned char *)workspace+base,*converted=expanded+((3*p->width+3)&~3u),*dither=converted+((3*width+3)&~3u);
    uint32_t dither_bytes=needed-(uint32_t)(dither-(unsigned char *)workspace);
    if(!p->pixel_type) {cc=tw_bw_dither_init(width,dither,dither_bytes);if(cc)return cc;}
    return enlarge(p,width,height,output,workspace,3,stride,expanded,converted,dither,dither_bytes,1);
}
