/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_indexed_frame.h"
#include "scan_indexed.h"
#include "twain_resample.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned groups;
static void system_colors(struct tw_palette_system *s,unsigned reserve) {
    memset(s,0,sizeof(*s));s->reserved=reserve;
    for(unsigned i=0;i<256;i++)for(unsigned c=0;c<3;c++)s->colors[i][c]=(unsigned char)(i*(17+26*(2-c))+39*(2-c)+13);
}
static void convert_cases(void) {
    uint32_t size=0;assert(!si_convert_workspace(1,&size) && size==2231312);void *work=malloc(size);assert(work);
    unsigned char input[5*31],source[sizeof(input)],out[5*9+32],same[sizeof(input)],expected[45];struct tw_palette palette,other;struct tw_palette_system system;
    for(unsigned y=0;y<5;y++)for(unsigned x=0;x<31;x++)input[y*31+x]=(unsigned char)(y*79+x*37);
    memcpy(source,input,sizeof(input));system_colors(&system,20);
    for(unsigned selector=1002;selector<=1005;selector++) {
        memset(out,0xa5,sizeof(out));assert(!si_convert(input,sizeof(input),9,5,31,selector,&system,out+16,45,&palette,work,size));assert(!memcmp(source,input,sizeof(input)));memcpy(expected,out+16,45);
        for(unsigned i=0;i<16;i++)assert(out[i]==0xa5 && out[61+i]==0xa5);
        memcpy(same,input,sizeof(input));assert(!si_convert(same,sizeof(same),9,5,31,selector,&system,same,45,&other,work,size));assert(!memcmp(same,expected,45) && !memcmp(&other,&palette,sizeof(palette)));assert(!memcmp(same+45,input+45,sizeof(input)-45));groups++;
    }
    unsigned char tiny[]={7,0,0,0,0,0,255,255,255,0,7,0,0,0,7,4,5,6};assert(!si_convert(tiny,sizeof(tiny),3,2,9,1004,NULL,out,6,&palette,work,size));assert(palette.count==6);
    for(unsigned i=0;i<6;i++) {assert(!memcmp(palette.colors[out[i]],tiny+3*i,3));}groups++;
    memset(work,0xa5,size);memset(out,0xa5,sizeof(out));memset(&palette,0xa5,sizeof(palette));unsigned char *snapshot=malloc(size);assert(snapshot);memcpy(snapshot,work,size);struct tw_palette before=palette;
#define BAD(call) do {assert((call)==TWC_CC_BADVALUE);assert(!memcmp(snapshot,work,size) && !memcmp(&palette,&before,sizeof(palette)));for(unsigned k=0;k<sizeof(out);k++)assert(out[k]==0xa5);}while(0)
    BAD(si_convert(input,sizeof(input),0,5,31,1004,NULL,out,45,&palette,work,size));
    BAD(si_convert(input,sizeof(input),65536,5,31,1004,NULL,out,45,&palette,work,size));
    BAD(si_convert(input,sizeof(input),9,0,31,1004,NULL,out,45,&palette,work,size));
    BAD(si_convert(input,sizeof(input),9,5,26,1004,NULL,out,45,&palette,work,size));
    BAD(si_convert(input,150,9,5,31,1004,NULL,out,45,&palette,work,size));
    BAD(si_convert(input,sizeof(input),9,5,31,1004,NULL,out,44,&palette,work,size));
    BAD(si_convert(input,sizeof(input),9,5,31,1004,NULL,out,45,&palette,work,size-1));
    BAD(si_convert(input,sizeof(input),9,5,31,1004,NULL,out,45,&palette,(unsigned char *)work+1,size));
    BAD(si_convert(input,sizeof(input),9,5,31,1004,NULL,input+1,45,&palette,work,size));
    BAD(si_convert(input,sizeof(input),9,5,31,1004,NULL,out,45,(struct tw_palette *)out,work,size));
    system.reserved=257;BAD(si_convert(input,sizeof(input),9,5,31,1004,&system,out,45,&palette,work,size));
    BAD(si_convert(input,UINT32_MAX,9,2,TWC_MAX_PAGE,1004,NULL,out,45,&palette,work,size));groups++;
#undef BAD
    /* Fixed/web ignore an unneeded system pointer; no display dependency. */
    assert(!si_convert(input,sizeof(input),9,5,31,1002,(void *)(uintptr_t)1,out,45,&palette,work,size));groups++;
    unsigned char *wide=malloc(3*65535),*indices=malloc(65535);assert(wide && indices);memset(wide,0,3*65535);
    assert(!si_convert(wide,3*65535,65535,1,3*65535,1004,NULL,indices,65535,&palette,work,size));assert(palette.count==1);for(unsigned i=0;i<65535;i++) {assert(!indices[i]);}
    assert(!si_convert(wide,3*65535,1,65535,3,1004,NULL,indices,65535,&palette,work,size));assert(palette.count==1);for(unsigned i=0;i<65535;i++) {assert(!indices[i]);}groups++;
    free(wide);free(indices);free(snapshot);free(work);
}
static void enlarge_cases(void) {
    unsigned char input[4*9],original[sizeof(input)];for(unsigned i=0;i<sizeof(input);i++)input[i]=(unsigned char)(i*71+13);memcpy(original,input,sizeof(input));
    struct tw_page p={input,NULL,sizeof(input),7,4,9,150,150,3};struct tw_palette palette;uint32_t size=0;assert(!si_enlarge_workspace(7,28,&size));void *work=malloc(size);assert(work);unsigned char out[28*16+32],expected[28*16];
    assert(!ix_palette_fixed(8,&palette));struct tw_palette before=palette;assert(!si_enlarge(&p,&palette,28,16,out+16,sizeof(out)-32,work,size));memcpy(expected,out+16,sizeof(expected));memset(work,0xa5,size);assert(!si_enlarge(&p,&palette,28,16,out+16,sizeof(expected),work,size));assert(!memcmp(out+16,expected,sizeof(expected)) && !memcmp(input,original,sizeof(input)) && !memcmp(&palette,&before,sizeof(palette)));
    assert(!memcmp(out+16,out+16+28,28) && !memcmp(out+16,out+16+56,28));groups++;
    /* A standard ascending gray256 palette takes the acquired non-dither path,
     * even if reserved bytes would exclude every palette entry from dithering. */
    palette.count=256;for(unsigned i=0;i<256;i++) {palette.colors[i][0]=palette.colors[i][1]=palette.colors[i][2]=(unsigned char)i;palette.colors[i][3]=3;}
    assert(!si_enlarge(&p,&palette,28,16,out+16,sizeof(expected),work,size));struct tw_page gray=p;gray.pixel_type=1;uint32_t n=0;assert(!tw_scan_enlarge_workspace(7,28,1,&n));void *gray_work=malloc(n);assert(gray_work);assert(!tw_scan_enlarge(&gray,28,16,expected,sizeof(expected),gray_work,n));assert(!memcmp(expected,out+16,sizeof(expected)));free(gray_work);groups++;
    memset(work,0xa5,size);memset(out,0xa5,sizeof(out));unsigned char *snapshot=malloc(size);assert(snapshot);memcpy(snapshot,work,size);
#define BAD(call) do {assert((call)==TWC_CC_BADVALUE);assert(!memcmp(snapshot,work,size));for(unsigned k=0;k<sizeof(out);k++)assert(out[k]==0xa5);}while(0)
    BAD(si_enlarge(&p,&palette,6,16,out,28*16,work,size));BAD(si_enlarge(&p,&palette,28,3,out,28*16,work,size));BAD(si_enlarge(&p,&palette,28,16,out,28*16-1,work,size));BAD(si_enlarge(&p,&palette,28,16,out,28*16,work,size-1));BAD(si_enlarge(&p,&palette,28,16,out,28*16,(unsigned char *)work+1,size));
    palette.count=0;BAD(si_enlarge(&p,&palette,28,16,out,28*16,work,size));palette.count=257;BAD(si_enlarge(&p,&palette,28,16,out,28*16,work,size));palette.count=255;input[0]=255;BAD(si_enlarge(&p,&palette,28,16,out,28*16,work,size));input[0]=original[0];palette.count=256;
    struct tw_page bad=p;bad.pixel_type=1;BAD(si_enlarge(&bad,&palette,28,16,out,28*16,work,size));bad=p;bad.bytes--;BAD(si_enlarge(&bad,&palette,28,16,out,28*16,work,size));BAD(si_enlarge(&p,&palette,28,16,input,28*16,work,size));groups++;
#undef BAD
    unsigned char zero=0;struct tw_page black={&zero,NULL,1,1,1,1,150,150,3};unsigned char *large=malloc(65535);assert(large);free(work);assert(!si_enlarge_workspace(1,65535,&size));work=malloc(size);assert(work);
    assert(!si_enlarge(&black,&palette,65535,1,large,65535,work,size));for(unsigned i=0;i<65535;i++) {assert(!large[i]);}groups++;
    free(work);assert(!si_enlarge_workspace(1,1,&size));work=malloc(size);assert(work);assert(!si_enlarge(&black,&palette,1,65535,large,65535,work,size));for(unsigned i=0;i<65535;i++) {assert(!large[i]);}groups++;
    free(work);free(large);free(snapshot);
}
int main(void) {
    uint32_t n=123;assert(si_convert_workspace(0,&n)==10 && n==123);assert(si_convert_workspace(65536,&n)==10 && n==123);assert(si_enlarge_workspace(2,1,&n)==10 && n==123);assert(si_enlarge_workspace(1,1,NULL)==10);groups++;
    convert_cases();enlarge_cases();assert(groups==14);puts("14 indexed frame conversion, palette enlargement and ownership groups passed; synthetic only");return 0;
}
