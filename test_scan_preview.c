/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_preview.h"
#include "scan_shrink.h"
#include "scan_indexed_frame.h"
#include "twain_resample.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned groups;
static void zoom(void) {
    struct tp_extent out={0};assert(!tp_zoom_fit(21,32,32,24,&out) && out.width==16 && out.height==24);
    assert(!tp_zoom_fit(24,15,32,24,&out) && out.width==32 && out.height==20);
    out=(struct tp_extent){0x51515151,0x51515151};assert(tp_zoom_fit(0,1,32,24,&out)==10 && out.width==0x51515151);
    assert(tp_zoom_fit(1,65535,1,1,&out)==10 && out.height==0x51515151);
    assert(tp_zoom_fit(65535,1,1,65535,&out)==10 && out.width==0x51515151);
    assert(tp_zoom_fit(1,1,32,24,NULL)==10 && tp_zoom_fit(1,1,32,24,(void *)(UINTPTR_MAX-2))==10);groups++;
}
static void zoom_vectors(void) {
    uint32_t head[2];assert(fread(head,4,2,stdin)==2 && head[0]==0x314d5a50 && head[1]<10000);
    for(uint32_t i=0;i<head[1];i++) {
        uint32_t a[4];assert(fread(a,4,4,stdin)==4);struct tp_extent out;memset(&out,0xa5,sizeof(out));uint32_t result[3];result[0]=tp_zoom_fit(a[0],a[1],a[2],a[3],&out);result[1]=out.width;result[2]=out.height;assert(fwrite(result,4,3,stdout)==3);
    }
    assert(getchar()==EOF);
}
static void *allocate(uint32_t bytes) {void *p=malloc(bytes?bytes:1);assert(p);return p;}
static uint32_t logical(uint32_t width,uint16_t pixel) {return !pixel?(width+7)/8:width*(pixel==2?3u:1u);}
static void palette_gray(struct tw_palette *palette) {
    memset(palette,0,sizeof(*palette));palette->count=256;
    for(unsigned i=0;i<256;i++) {palette->colors[i][0]=palette->colors[i][1]=palette->colors[i][2]=(unsigned char)i;palette->colors[i][3]=3;}
}
static void plans(void) {
    struct tp_layout p;assert(!tp_plan(13,17,7,19,2,&p));assert(p.width==7 && p.height==9 && p.stride==21 && p.bytes==189);groups++;
    assert(!tp_plan(3,7,59,36,1,&p));assert(p.width==15 && p.height==36);groups++;
    assert(!tp_plan(33,31,33,31,0,&p));assert(p.width==33 && p.height==31 && p.stride==8);groups++;
    assert(!tp_plan(5,1754,338,258,1,&p) && p.width==5 && p.height==1754);
    assert(!tp_plan(1,65535,1,1,1,&p) && p.width==1 && p.height==65535);
    assert(!tp_plan(65535,1,1,1,1,&p) && p.width==65535 && p.height==1);
    memset(&p,0xa5,sizeof(p));struct tp_layout before=p;
#define BAD_PLAN(a,b,c,d,e) do {assert(tp_plan(a,b,c,d,e,&p)==TWC_CC_BADVALUE);assert(!memcmp(&p,&before,sizeof(p)));}while(0)
    BAD_PLAN(0,17,7,19,2);BAD_PLAN(13,0,7,19,2);BAD_PLAN(13,17,0,19,2);BAD_PLAN(13,17,7,0,2);
    BAD_PLAN(65536,17,7,19,2);BAD_PLAN(13,65536,7,19,2);BAD_PLAN(13,17,65536,19,2);BAD_PLAN(13,17,7,65536,2);BAD_PLAN(13,17,7,19,4);
    BAD_PLAN(65535,65535,65535,65535,2);assert(tp_plan(1,1,1,1,1,NULL)==TWC_CC_BADVALUE);groups++;
#undef BAD_PLAN
}
static void rows(void) {
    unsigned char input[]={0,64,128,255},out[2];assert(!ss_row8(input,4,2,1,out) && out[0]==32 && out[1]==191);groups++;
    for(uint32_t width=1;width<=67;width++) {for(uint32_t target=1;target<=width;target++) {for(uint16_t channels=1;channels<=3;channels+=2) {
        unsigned char *source=allocate(width*channels),*output=allocate(target*channels+32);memset(source,255,width*channels);memset(output,0xa5,target*channels+32);
        assert(!ss_row8(source,width,target,channels,output));for(uint32_t x=0;x<target*channels;x++)assert(output[x]==255);for(unsigned x=0;x<32;x++)assert(output[target*channels+x]==0xa5);free(output);free(source);
    }}}groups++;
    for(uint32_t width=1023;width<=65535;width=width==65535?65536:width*2+1) {
        uint32_t targets[]={1,7,13,width/2,width-1,width};
        for(unsigned k=0;k<6;k++)for(uint16_t channels=1;channels<=3;channels+=2) {
            unsigned char *source=allocate(width*channels),*output=allocate(targets[k]*channels);memset(source,0,width*channels);
            assert(!ss_row8(source,width,targets[k],channels,output));for(uint32_t i=0;i<targets[k]*channels;i++)assert(!output[i]);free(source);free(output);
        }
    }groups++;
    unsigned char *white=allocate(65535);memset(white,255,65535);assert(!ss_row8(white,65535,1,1,out) && out[0]==62);free(white);groups++;
    memset(out,0xa5,2);assert(ss_row8(input,4,5,1,out)==TWC_CC_BADVALUE && out[0]==0xa5);assert(ss_row8(input,4,2,2,out)==TWC_CC_BADVALUE);assert(ss_row8(input,4,2,1,input+1)==TWC_CC_BADVALUE);assert(ss_row8(NULL,4,2,1,out)==TWC_CC_BADVALUE);assert(ss_row8(input,65536,2,1,out)==TWC_CC_BADVALUE);groups++;
}
static void frames(void) {
    struct tw_palette palette;palette_gray(&palette);struct tw_palette before_palette=palette;
    for(uint16_t pixel=0;pixel<4;pixel++) {
        uint32_t line=logical(13,pixel),stride=pixel?line+7:8;unsigned char *input=allocate(stride*17),*before=allocate(stride*17);
        for(uint32_t i=0;i<stride*17;i++)input[i]=(unsigned char)(i*73+19);
        memcpy(before,input,stride*17);struct tw_page page={input,NULL,stride*17,13,17,stride,150,300,pixel},saved=page;
        uint32_t clients[][2]={{2,2},{7,19},{13,17},{41,53},{13,37},{37,17}};
        for(unsigned k=0;k<6;k++) {
            struct tp_layout p;assert(!tp_plan(13,17,clients[k][0],clients[k][1],pixel,&p));unsigned char *out=allocate(p.bytes+32),*expected=allocate(p.bytes);void *work=allocate(p.workspace+32);memset(out,0xa5,p.bytes+32);memset(work,0xe7,p.workspace+32);
            assert(!tp_prepare(&page,&palette,clients[k][0],clients[k][1],out,p.bytes,work,p.workspace));
            for(unsigned i=0;i<32;i++)assert(out[p.bytes+i]==0xa5 && ((unsigned char *)work)[p.workspace+i]==0xe7);
            uint16_t cc=p.width<=13 && p.height<=17?ss_resize(&page,&palette,p.width,p.height,expected,p.bytes,work,p.workspace):pixel==3?si_enlarge(&page,&palette,p.width,p.height,expected,p.bytes,work,p.workspace):tw_scan_enlarge(&page,p.width,p.height,expected,p.bytes,work,p.workspace);
            assert(!cc && !memcmp(out,expected,p.bytes));if(!pixel)for(uint32_t y=0;y<p.height;y++) {uint32_t n=logical(p.width,0);if(p.width&7)assert(!(out[y*p.stride+n-1]&((1u<<(8-(p.width&7)))-1)));for(uint32_t x=n;x<p.stride;x++)assert(!out[y*p.stride+x]);}
            free(work);free(expected);free(out);
        }
        assert(!memcmp(input,before,stride*17) && !memcmp(&page,&saved,sizeof(page)) && !memcmp(&palette,&before_palette,sizeof(palette)));free(before);free(input);groups++;
    }
    unsigned char input[4]={0,64,128,255},out[2];struct tw_page p={input,NULL,4,1,4,1,150,150,1};uint32_t size;assert(!ss_workspace(1,1,1,&size));void *work=allocate(size);assert(!ss_resize(&p,NULL,1,2,out,2,work,size) && out[0]==32 && out[1]==191);free(work);groups++;
    unsigned char *white=allocate(65535);memset(white,255,65535);p.data=white;p.bytes=p.height=65535;work=allocate(size);assert(!ss_resize(&p,NULL,1,1,out,1,work,size) && out[0]==62);free(work);free(white);groups++;
    for(uint32_t width=1;width<=65;width++) {
        uint32_t stride=((width+31)/32)*4;unsigned char input_bits[12],output[12];memset(input_bits,255,sizeof(input_bits));p=(struct tw_page){input_bits,NULL,stride,width,1,stride,150,150,0};assert(!ss_workspace(width,width,0,&size));work=allocate(size);assert(!ss_resize(&p,NULL,width,1,output,stride,work,size));uint32_t n=logical(width,0);assert(output[n-1]==(unsigned char)(255u<<(8-((width-1)%8+1))));for(uint32_t i=n;i<stride;i++)assert(!output[i]);free(work);
    }groups++;
}
static void invalid(void) {
    unsigned char input[256],output[256];memset(input,0x33,sizeof(input));struct tw_page p={input,NULL,77,7,11,7,150,150,3},saved=p;struct tw_palette palette;palette_gray(&palette);struct tp_layout plan;assert(!tp_plan(7,11,3,7,3,&plan));uint32_t size=plan.workspace;void *work=allocate(size+4),*snapshot=allocate(size+4);memset(work,0xe7,size+4);memcpy(snapshot,work,size+4);memset(output,0xa5,sizeof(output));
#define BAD(call) do {assert((call)==TWC_CC_BADVALUE);assert(!memcmp(work,snapshot,size+4));for(unsigned i=0;i<sizeof(output);i++)assert(output[i]==0xa5);}while(0)
    BAD(tp_prepare(NULL,&palette,3,7,output,sizeof(output),work,size));BAD(tp_prepare(&p,NULL,3,7,output,sizeof(output),work,size));BAD(tp_prepare(&p,&palette,3,7,output,plan.bytes-1,work,size));BAD(tp_prepare(&p,&palette,3,7,output,sizeof(output),work,size-1));BAD(tp_prepare(&p,&palette,3,7,output,sizeof(output),(unsigned char *)work+1,size));
    BAD(tp_prepare(&p,&palette,3,7,input+1,sizeof(output),work,size));BAD(tp_prepare(&p,&palette,3,7,output,sizeof(output),output,size));BAD(tp_prepare(&p,&palette,3,7,&p,sizeof(output),work,size));BAD(tp_prepare(&p,&palette,3,7,&palette,sizeof(output),work,size));
    palette.count=0;BAD(tp_prepare(&p,&palette,3,7,output,sizeof(output),work,size));palette.count=257;BAD(tp_prepare(&p,&palette,3,7,output,sizeof(output),work,size));palette.count=2;BAD(tp_prepare(&p,&palette,3,7,output,sizeof(output),work,size));palette.count=256;
    p.bytes--;BAD(tp_prepare(&p,&palette,3,7,output,sizeof(output),work,size));p=saved;p.stride=6;p.bytes=66;BAD(tp_prepare(&p,&palette,3,7,output,sizeof(output),work,size));p=saved;p.data=NULL;BAD(tp_prepare(&p,&palette,3,7,output,sizeof(output),work,size));p=saved;p.pixel_type=4;BAD(tp_prepare(&p,&palette,3,7,output,sizeof(output),work,size));p=saved;p.height=0;BAD(tp_prepare(&p,&palette,3,7,output,sizeof(output),work,size));p=saved;p.bytes=UINT32_MAX;p.stride=UINT32_MAX;BAD(tp_prepare(&p,&palette,3,7,output,sizeof(output),work,size));p=saved;
    BAD(ss_resize(&p,&palette,8,5,output,sizeof(output),work,size));BAD(ss_resize(&p,&palette,3,12,output,sizeof(output),work,size));for(unsigned i=0;i<sizeof(input);i++)assert(input[i]==0x33);groups++;
#undef BAD
    free(snapshot);free(work);
}
static uint32_t word(FILE *f) {unsigned char b[4];assert(fread(b,1,4,f)==4);return (uint32_t)b[0]|(uint32_t)b[1]<<8|(uint32_t)b[2]<<16|(uint32_t)b[3]<<24;}
static void vectors(const char *name) {
    FILE *f=fopen(name,"rb");assert(f);unsigned char magic[8];assert(fread(magic,1,8,f)==8 && !memcmp(magic,"M1136PV1",8));uint32_t count=word(f);uint32_t bytes=0;
    for(uint32_t i=0;i<count;i++) {
        uint32_t kind=word(f),sw=word(f),sh=word(f),dw=word(f),dh=word(f),pixel=word(f),colors=word(f),inbytes=word(f),outbytes=word(f);assert(kind>=1 && kind<=4 && colors<=256 && inbytes<=TWC_MAX_PAGE && outbytes<=TWC_MAX_PAGE);
        struct tw_palette palette;memset(&palette,0,sizeof(palette));palette.count=colors;assert(fread(palette.colors,4,colors,f)==colors);unsigned char *raw=allocate(inbytes),*expected=allocate(outbytes);assert(fread(raw,1,inbytes,f)==inbytes && fread(expected,1,outbytes,f)==outbytes);
        if(kind==1) {unsigned char *out=allocate(outbytes);assert(!ss_row8(raw,sw,dw,(uint16_t)pixel,out) && !memcmp(out,expected,outbytes));free(out);}
        else if(kind==3) {
            assert(outbytes==8);uint32_t w=(uint32_t)expected[0]|(uint32_t)expected[1]<<8|(uint32_t)expected[2]<<16|(uint32_t)expected[3]<<24,h=(uint32_t)expected[4]|(uint32_t)expected[5]<<8|(uint32_t)expected[6]<<16|(uint32_t)expected[7]<<24;
            /* Frozen vectors store the requested Fit dimensions. Original
             * Size rejects a zero dimension, retaining the prior Copy. */
            if(!w || !h) {w=sw;h=sh;}
            for(uint16_t type=0;type<4;type++) {struct tp_layout p;uint32_t line=!type?((w+31)/32)*4:w*(type==2?3u:1u);uint16_t cc=tp_plan(sw,sh,dw,dh,type,&p);if((uint64_t)line*h<=TWC_MAX_PAGE)assert(!cc && p.width==w && p.height==h);else assert(cc==TWC_CC_BADVALUE);}
        } else {
            uint32_t line=logical(sw,(uint16_t)pixel),stride=pixel?line:((line+3)&~3u);assert(inbytes==line*sh);unsigned char *input=allocate(stride*sh);memset(input,0xe7,stride*sh);for(uint32_t y=0;y<sh;y++)memcpy(input+y*stride,raw+y*line,line);
            struct tw_page page={input,NULL,stride*sh,sw,sh,stride,150,150,(uint16_t)pixel};struct tp_layout p;
            if(kind==4)assert(!tp_plan(sw,sh,dw,dh,(uint16_t)pixel,&p));else {p.width=dw;p.height=dh;assert(!ss_output(dw,dh,(uint16_t)pixel,&p.stride,&p.bytes));assert(!ss_workspace(sw,dw,(uint16_t)pixel,&p.workspace));}
            void *work=allocate(p.workspace);unsigned char *out=allocate(p.bytes);assert(!(kind==4?tp_prepare(&page,colors?&palette:NULL,dw,dh,out,p.bytes,work,p.workspace):ss_resize(&page,colors?&palette:NULL,dw,dh,out,p.bytes,work,p.workspace)));
            line=logical(p.width,(uint16_t)pixel);assert(outbytes==line*p.height);for(uint32_t y=0;y<p.height;y++)assert(!memcmp(out+y*p.stride,expected+y*line,line));free(out);free(work);free(input);
        }
        bytes+=outbytes;free(expected);free(raw);
    }
    assert(fgetc(f)==EOF && !ferror(f));assert(!fclose(f));printf("%u original vector records, %u output bytes passed; synthetic only\n",count,bytes);
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--zoom")) {zoom_vectors();return 0;}
    if(argc==3 && !strcmp(argv[1],"--vectors")) {vectors(argv[2]);return 0;}
    assert(argc==1);zoom();plans();rows();frames();invalid();printf("%u preview fit, shrink, preparation and ownership groups passed; synthetic only\n",groups);return 0;
}
