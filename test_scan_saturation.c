/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic pixels only. */
#include "scan_saturation.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static void vectors(void) {
    uint32_t header[2];assert(fread(header,1,8,stdin)==8 && header[0]==0x31544153 && header[1]<10000);
    for(uint32_t i=0;i<header[1];i++) {
        int32_t a[3];unsigned char raw[4096],out[4096];assert(fread(a,1,sizeof(a),stdin)==sizeof(a) && a[2]>0 && a[2]<=(int32_t)sizeof(raw) && fread(raw,1,(size_t)a[2],stdin)==(size_t)a[2]);
        assert(!(a[0]?ss_palette4(raw,(uint32_t)a[2]/4,a[1],out,sizeof(out)):ss_rgb8(raw,(uint32_t)a[2]/3,a[1],out,sizeof(out))));assert(fwrite(out,1,(size_t)a[2],stdout)==(size_t)a[2]);
    }
    assert(getchar()==EOF);
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors")) {vectors();return 0;}
    assert(argc==1);unsigned char yellow[]={255,255,0},out[32];memset(out,0xa5,sizeof(out));assert(!ss_rgb8(yellow,1,0,out,32) && out[0]==255 && out[1]==254 && !out[2] && out[3]==0xa5);
    unsigned char gray[]={0,0,0,127,127,127,255,255,255};for(int32_t value=-1000;value<=1000;value++)assert(!ss_rgb8(gray,3,value,out,32) && !memcmp(out,gray,9));
    unsigned char palette[]={0,255,255,17,3,2,1,255},saved[8];memcpy(saved,palette,8);assert(!ss_palette4(palette,2,0,out,32) && out[0]==0 && out[1]==254 && out[2]==255 && out[3]==17 && out[7]==255);assert(!ss_palette4(palette,2,0,palette,8) && !memcmp(palette,out,8));memcpy(palette,saved,8);
    assert(ss_palette4(palette,2,0,palette+1,8)==10 && !memcmp(palette,saved,8));assert(ss_rgb8(palette,2,0,palette+1,8)==10 && !memcmp(palette,saved,8));memset(out,0xa5,32);assert(ss_rgb8(gray,3,1001,out,32)==10 && out[0]==0xa5 && ss_rgb8(gray,3,0,out,8)==10 && ss_rgb8(gray,UINT32_MAX,0,out,32)==10 && ss_palette4(palette,257,0,out,32)==10 && ss_palette4(palette,0,0,out,32)==10);
    puts("3 exact saturation, flags, in-place and validation groups passed; synthetic only");return 0;
}
