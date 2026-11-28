/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_adaptive.h"
enum { QA_HIST=0,QA_INDEX=131072,QA_BOX=262144,QA_ORDER=275456,QA_COLORS=2097152,QA_PALETTE=2098176,QA_WORK=2099204 };
struct box {uint32_t first,count,mean[3],variance[3],score,mass,sum[3];};
_Static_assert(sizeof(struct box)==52,"Adaptive box storage");
static int range(const void *p,uint32_t n) {return p && (uintptr_t)p<=UINTPTR_MAX-n;}
static int overlap(const void *a,uint32_t n,const void *b,uint32_t k) {return (uintptr_t)a<(uintptr_t)b+k && (uintptr_t)b<(uintptr_t)a+n;}
static void zero(void *out,uint32_t n) {unsigned char *p=out;for(uint32_t i=0;i<n;i++)p[i]=0;}
static void copy(void *out,const void *in,uint32_t n) {unsigned char *d=out;const unsigned char *s=in;for(uint32_t i=0;i<n;i++)d[i]=s[i];}
static unsigned channel(uint32_t bin,unsigned c) {return (bin>>(10-5*c))&31;}
static uint32_t bucket(const unsigned char *p) {return ((uint32_t)(p[2]&248)<<7)|((uint32_t)(p[1]&248)<<2)|(p[0]>>3);}
static int color_greater(const unsigned char *a,const unsigned char *b) {
    if(a[2]!=b[2])return a[2]>b[2];
    if(a[1]!=b[1])return a[1]>b[1];
    return a[0]>b[0];
}
static void sort_colors(unsigned char *colors,uint32_t n,uint32_t *order) {
    for(uint32_t i=0;i<n;i++)if(order)order[i]=i;
    for(uint32_t i=0;i+1<n;i++)for(uint32_t j=i+1;j<n;j++)if(color_greater(colors+4*i,colors+4*j)) {
        for(unsigned c=0;c<4;c++) {unsigned char v=colors[4*i+c];colors[4*i+c]=colors[4*j+c];colors[4*j+c]=v;}
        if(order) {uint32_t v=order[i];order[i]=order[j];order[j]=v;}
    }
}
static int measure(struct box *box,const uint32_t *index,const uint32_t *hist) {
    box->mass=0;for(unsigned c=0;c<3;c++)box->sum[c]=0;
    for(uint32_t i=0;i<box->count;i++) {
        uint32_t bin=index[box->first+i],weight=hist[bin];box->mass+=weight;
        for(unsigned c=0;c<3;c++)box->sum[c]+=channel(bin,c)*weight;
    }
    if(!box->mass)return 0;
    for(unsigned c=0;c<3;c++)box->mean[c]=box->sum[c]/box->mass;
    return 1;
}
static int variance(struct box *box,const uint32_t *index,const uint32_t *hist) {
    if(!box->mass)return 0;
    uint32_t sum[3]={0,0,0};
    for(uint32_t i=0;i<box->count;i++) {
        uint32_t bin=index[box->first+i],weight=hist[bin];
        for(unsigned c=0;c<3;c++) {int32_t delta=(int32_t)channel(bin,c)-(int32_t)box->mean[c];sum[c]+=(uint32_t)(delta*delta)*weight;}
    }
    box->score=0;for(unsigned c=0;c<3;c++) {box->variance[c]=sum[c]/box->mass;box->score+=box->variance[c];}
    return 1;
}
static void partition(struct box *old,struct box *next,uint32_t *index) {
    unsigned c=old->variance[0]>=old->variance[1] && old->variance[0]>=old->variance[2]?0:old->variance[1]>=old->variance[2]?1:2;
    uint32_t left=old->first,right=left+old->count-1,cut=old->mean[c];next->first=old->first;
    while(left<right) {
        while(channel(index[left],c)<=cut) {next->first++;left++;if(right<=left)goto done;}
        while(left<right && channel(index[right],c)>cut)right--;
        if(left>=right)break;
        uint32_t v=index[left];index[left]=index[right];index[right]=v;left++;right--;next->first++;
    }
done:
    next->count=old->first+old->count-next->first;old->count-=next->count;
}
static int update_split(struct box *old,struct box *next,const uint32_t *index,const uint32_t *hist) {
    uint32_t mass=old->mass,sum[3];for(unsigned c=0;c<3;c++)sum[c]=old->sum[c];
    struct box *small=old->count<next->count?old:next,*large=small==old?next:old;
    if(!measure(small,index,hist))return 0;
    large->mass=mass-small->mass;if(!large->mass)return 0;
    for(unsigned c=0;c<3;c++) {large->sum[c]=sum[c]-small->sum[c];large->mean[c]=large->sum[c]/large->mass;}
    return variance(old,index,hist) && variance(next,index,hist);
}
static uint16_t quantize(uint32_t maximum,unsigned fast,uint32_t bins,uint32_t *hist,uint32_t *index,struct box *boxes,uint32_t *order,unsigned char *colors) {
    zero(boxes,sizeof(*boxes));boxes[0].count=bins;uint32_t n=1,threshold=fast?2:64;
    while(threshold<=maximum && boxes[n-1].count>=2) {
        struct box *old=boxes+n-1;uint32_t highest=0,second=0,position=0;
        for(uint32_t i=0;i<old->count;i++) {
            uint32_t v=hist[index[old->first+i]];
            if(v>highest) {second=highest;highest=v;position=i;}
            else if(v>second)second=v;
        }
        if(highest<=2*second)break;
        struct box *next=boxes+n;copy(next,old,sizeof(*old));uint32_t bin=index[old->first+position];index[old->first+position]=index[old->first];index[old->first]=bin;
        old->count=1;next->first++;next->count--;for(unsigned c=0;c<3;c++) {old->mean[c]=channel(bin,c);old->variance[c]=0;}old->score=0;n++;threshold++;
    }
    if(!measure(boxes+n-1,index,hist) || !variance(boxes+n-1,index,hist))return TWC_CC_OPERATIONERROR;
    while(n<maximum) {
        uint32_t chosen=0;
        for(uint32_t i=1;i<n;i++)if(boxes[i].score>boxes[chosen].score || (boxes[i].score==boxes[chosen].score && boxes[i].count>boxes[chosen].count))chosen=i;
        struct box *old=boxes+chosen;if(old->count<2)break;
        partition(old,boxes+n,index);if(!old->count || !boxes[n].count || !update_split(old,boxes+n,index,hist))return TWC_CC_OPERATIONERROR;n++;
    }
    zero(colors,1024);
    for(uint32_t i=0;i<n;i++)for(unsigned c=0;c<3;c++) {uint32_t v=boxes[i].mean[c];colors[4*i+2-c]=(unsigned char)((v<<3)|(v>>2));}
    sort_colors(colors,n,order);
    for(uint32_t i=0;i<n;i++) {const struct box *box=boxes+order[i];for(uint32_t j=0;j<box->count;j++)hist[index[box->first+j]]=i+1;}
    return 0;
}
uint16_t qa_palette_workspace(uint32_t *bytes) {if(!bytes)return TWC_CC_BADVALUE;*bytes=QA_WORK;return 0;}
uint16_t qa_palette_build(const unsigned char *input,uint32_t input_bytes,uint32_t width,uint32_t height,uint32_t stride,
    uint16_t maximum,uint16_t fast,const struct tw_palette_system *system,struct qa_palette *out,void *workspace,uint32_t capacity) {
    if(!width || width>65535 || !height || height>65535 || stride<3*width || !maximum || maximum>256 || fast>1)return TWC_CC_BADVALUE;
    uint64_t span=(uint64_t)(height-1)*stride+3*width;if(span>TWC_MAX_PAGE || span>input_bytes)return TWC_CC_BADVALUE;
    uint32_t size=(uint32_t)span;
    if(!range(input,size) || !range(out,sizeof(*out)) || !range(workspace,QA_WORK) || ((uintptr_t)workspace&3) || capacity<QA_WORK ||
       overlap(input,size,out,sizeof(*out)) || overlap(input,size,workspace,QA_WORK) || overlap(out,sizeof(*out),workspace,QA_WORK))return TWC_CC_BADVALUE;
    if(system && (!range(system,sizeof(*system)) || system->reserved>256 || overlap(system,sizeof(*system),workspace,QA_WORK) || overlap(system,sizeof(*system),out,sizeof(*out))))return TWC_CC_BADVALUE;
    unsigned char *w=workspace,*colors=w+QA_COLORS;uint32_t reserve=system?(system->reserved<maximum?system->reserved:maximum):0,free_count=maximum-reserve,unique=0;unsigned has_match=0,dither=1;uint32_t count=maximum;
    uint32_t *hist=(uint32_t *)(w+QA_HIST),*index=(uint32_t *)(w+QA_INDEX),*order=(uint32_t *)(w+QA_ORDER);struct box *boxes=(struct box *)(w+QA_BOX);
    zero(colors,1024);
    if(free_count) {
        zero(w,2097152);unsigned overflow=0;
        for(uint32_t y=0;y<height && !overflow;y++)for(uint32_t x=0;x<width;x++) {
            const unsigned char *p=input+(size_t)y*stride+3*x;uint32_t rgb=((uint32_t)p[2]<<16)|((uint32_t)p[1]<<8)|p[0];unsigned char mask=(unsigned char)(128u>>(rgb&7));
            if(!(w[rgb>>3]&mask)) {
                if(unique==free_count) {overflow=1;break;}
                w[rgb>>3]|=mask;copy(colors+4*unique,p,3);unique++;
            }
        }
        if(!overflow) {sort_colors(colors,unique,NULL);count=reserve+unique;dither=reserve/2?1:0;}
        else {
            zero(hist,131072);uint32_t bins=0;
            for(uint32_t y=0;y<height;y++)for(uint32_t x=0;x<width;x++) {
                uint32_t bin=bucket(input+(size_t)y*stride+3*x);if(!hist[bin])index[bins++]=bin;
                if(hist[bin]==32768)for(uint32_t i=0;i<32768;i++)hist[i]=(hist[i]+1)>>1;
                hist[bin]++;
            }
            uint16_t cc=quantize(free_count,fast,bins,hist,index,boxes,order,colors);if(cc)return cc;has_match=reserve/2?0:1;
        }
    }
    struct tw_palette *palette=(struct tw_palette *)(w+QA_PALETTE);zero(palette,sizeof(*palette));palette->count=count;uint32_t first=reserve/2,last=reserve-first;
    for(uint32_t i=0;i<count;i++) {
        if(i<first) {copy(palette->colors[i],system->colors[i],3);}
        else if(i>=maximum-last) {copy(palette->colors[i],system->colors[256-(maximum-i)],3);}
        else copy(palette->colors[i],colors+4*(i-first),4);
    }
    copy(&out->palette,palette,sizeof(*palette));out->has_match=has_match;out->dither_required=dither;if(has_match)copy(out->match,hist,131072);else zero(out->match,131072);return 0;
}
