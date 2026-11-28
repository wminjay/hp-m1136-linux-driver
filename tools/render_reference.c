/* SPDX-License-Identifier: GPL-2.0-or-later
 * New destination-traversal reference for our declared Gray8 render contract.
 * NOT HP/Windows/HPLIP rendering. Lab stdin/stdout only; one request/process.
 * Python uses source traversal and a table; this oracle uses inverse geometry
 * and a bit formula for Bayer ranks. No external image library or device I/O.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define SOURCE_LIMIT (64u*1024u*1024u)
static uint32_t word(const unsigned char *p) {return (uint32_t)p[0]<<24|(uint32_t)p[1]<<16|(uint32_t)p[2]<<8|p[3];}
int main(void) {
    unsigned char header[60];uint32_t v[14];
    if(fread(header,1,60,stdin)!=60||memcmp(header,"GRF1",4))return 2;
    for(int i=0;i<14;i++)v[i]=word(header+4+4*i);
    uint32_t w=v[0],h=v[1],stride=v[2],bottom=v[3],pw=v[4],ph=v[5],rot=v[6],mirror=v[7],left=v[8],top=v[9],method=v[10],threshold=v[11],px=v[12],py=v[13];
    if(!w||!h||w>65535||h>65535||stride<w||(uint64_t)stride*h>SOURCE_LIMIT||bottom>1||!pw||!ph||pw>65535||ph>65535||rot>3||mirror>1||method>1||px>3||py>3||left>65535||top>65535)return 3;
    if((method==0&&(!threshold||threshold>255||px||py))||(method==1&&threshold))return 4;
    uint32_t rw=(pw+31)/32*32,tw=(rot&1)?h:w,th=(rot&1)?w:h;
    if(rw>65535||(uint64_t)rw*ph>SOURCE_LIMIT||(uint64_t)left+tw>pw||(uint64_t)top+th>ph)return 5;
    size_t size=(size_t)stride*h,bytes=(size_t)(rw/8)*ph;
    unsigned char *src=malloc(size),*out=calloc(bytes,1);
    if(!src||!out)return 6;
    if(fread(src,1,size,stdin)!=size||fgetc(stdin)!=EOF){free(src);free(out);return 7;}
    for(uint32_t y=0;y<ph;y++)for(uint32_t x=0;x<pw;x++) {
        if(x<left||y<top||x-left>=tw||y-top>=th)continue;
        uint32_t u=x-left,z=y-top,sx,sy;
        switch(rot) {
            case 0:sx=u;sy=z;break;
            case 1:sx=z;sy=h-1-u;break;
            case 2:sx=w-1-u;sy=h-1-z;break;
            default:sx=w-1-z;sy=u;break;
        }
        if(mirror)sx=w-1-sx;
        if(bottom)sy=h-1-sy;
        unsigned cut=threshold;
        if(method) {
            unsigned a=(x+px)&3,b=(y+py)&3;
            unsigned low=2*((a^b)&1)+(b&1);
            unsigned high=2*(((a>>1)^(b>>1))&1)+((b>>1)&1);
            cut=8+16*(4*low+high);
        }
        if(src[(size_t)sy*stride+sx]<cut)out[(size_t)y*(rw/8)+x/8]|=1u<<(7-x%8);
    }
    int ok=fwrite(out,1,bytes,stdout)==bytes&&!fflush(stdout);free(src);free(out);return ok?0:8;
}
