/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_output_scale.h"
#if defined(OS_EXPORT_ONLY)
/* Private, import-free PE instruction/ABI probe; not a product API. */
int _fltused=0;
uint16_t os_probe(uint32_t w,uint32_t h,uint32_t source,uint32_t output,int32_t percent,struct os_extent *out) {
    return os_plan(w,h,source,output,percent,out);
}
#else
#include <assert.h>
#include <stdio.h>
#include <string.h>
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors")) {
        uint32_t n;assert(fread(&n,4,1,stdin)==1 && n<1000000);
        for(uint32_t i=0;i<n;i++) {
            int32_t in[5];assert(fread(in,4,5,stdin)==5);
            struct os_extent out;memset(&out,0xa5,sizeof(out));
            uint32_t cc=os_plan((uint32_t)in[0],(uint32_t)in[1],(uint32_t)in[2],(uint32_t)in[3],in[4],&out);
            assert(fwrite(&cc,4,1,stdout)==1 && fwrite(&out,sizeof(out),1,stdout)==1);
        }
        assert(getchar()==EOF);return 0;
    }
    assert(argc==1);struct os_extent out,saved;memset(&out,0xa5,sizeof(out));saved=out;
    assert(os_plan(0,1,150,150,100,&out)==10 && !memcmp(&out,&saved,sizeof(out)));
    assert(os_plan(1,1,150,150,0,&out)==10 && !memcmp(&out,&saved,sizeof(out)));
    assert(os_plan(1,1,150,150,-1,&out)==10 && !memcmp(&out,&saved,sizeof(out)));
    assert(os_plan(1,1,0,150,100,&out)==10 && !memcmp(&out,&saved,sizeof(out)));
    assert(os_plan(1,1,150,32768,100,&out)==10 && !memcmp(&out,&saved,sizeof(out)));
    assert(os_plan(65535,1,150,150,600,&out)==2 && !memcmp(&out,&saved,sizeof(out)));
    assert(os_plan(1,1,150,150,49,&out)==10 && !memcmp(&out,&saved,sizeof(out)));
    assert(!os_plan(13,17,150,150,50,&out) && out.width==7 && out.height==9 && out.resize);
    assert(!os_plan(3,2,1200,2400,50,&out) && out.width==3 && out.height==2 && !out.resize);
    assert(!os_plan(65535,1,1000,999,100,&out) && out.width==65469 && out.height==1 && out.resize);
    assert(!os_plan(65535,1,1000,1001,100,&out) && out.width==65535 && out.height==1 && !out.resize);
    assert(os_plan(1,1,150,150,100,NULL)==10);
    puts("output scale factor, tolerance, rounding and atomicity passed; no device I/O");return 0;
}
#endif
