/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic protocol/pixels only. */
#include "scanner_acquire.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct ac_state state;
static unsigned char frame_buffer[4096],source_buffer[4096],pixels[4096],template_bytes[100];
static uint32_t get(const unsigned char *p) {return (uint32_t)p[0]<<24|(uint32_t)p[1]<<16|(uint32_t)p[2]<<8|p[3];}
static void put(unsigned char *p,uint32_t v) {p[0]=(unsigned char)(v>>24);p[1]=(unsigned char)(v>>16);p[2]=(unsigned char)(v>>8);p[3]=(unsigned char)v;}
static void begin(unsigned layout) {
    for(unsigned i=0;i<25;i++)put(template_bytes+4*i,0xa000+i);
    put(template_bytes+56,0);put(template_bytes+80,0);put(template_bytes+84,0);put(template_bytes+88,1500);put(template_bytes+92,850);
    struct ac_config c={150,layout,0,0,100,100,3,2,30000,30000,180000};
    struct ac_storage b={frame_buffer,source_buffer,pixels,sizeof(frame_buffer),sizeof(source_buffer),sizeof(pixels)};
    memset(pixels,0xa5,sizeof(pixels));assert(ac_begin(&state,&c,&b,0)==AC_WRITE);
}
static void write_part(unsigned op,unsigned size) {
    const unsigned char *data;uint32_t n;
    assert(ac_next_write(&state,&data,&n)==AC_WRITE && n==size);
    if(size==32)assert(get(data)==AC_MAGIC && get(data+4)==op && get(data+20)==(op==7?100u:0u));
    else assert(!memcmp(data,state.settings,100));
    assert(ac_write_result(&state,1,n,state.now)==(op==7 && size==32?AC_WRITE:AC_READ));
}
static int receive(unsigned op,const unsigned char *body,unsigned size,unsigned chunk) {
    unsigned char data[4096]={0};assert(size+32<=sizeof(data));
    put(data,AC_MAGIC);put(data+4,op);put(data+8,11);put(data+12,22);put(data+20,size);put(data+24,33);put(data+28,44);
    if(size)memcpy(data+32,body,size);
    unsigned offset=0;int action=AC_READ;
    while(offset<size+32) {
        uint32_t used=0,n=size+32-offset;if(n>chunk)n=chunk;
        action=ac_feed(&state,data+offset,n,&used,state.now);assert(used==n);offset+=used;
        if(offset<size+32)assert(action==AC_READ);
    }
    return action;
}
static void prepared(unsigned layout) {
    begin(layout);write_part(6,32);assert(receive(6,template_bytes,100,1)==AC_WRITE);
    assert(get(state.settings)==0xa000 && get(state.settings+4)==0xa001 && get(state.settings+12)==150);
    for(unsigned i=0;i<100;i++)if(i<12 || (i>=16 && i<60) || (i>=80 && i<96))assert(state.settings[i]==template_bytes[i]);
    write_part(0,32);assert(receive(0,NULL,0,3)==AC_WRITE && state.ownership==2);
    write_part(7,32);write_part(7,100);assert(receive(7,NULL,0,32)==AC_WRITE);
    write_part(2,32);assert(receive(2,NULL,0,5)==AC_READ);
    assert(receive(9,state.settings,100,13)==AC_READ);assert(receive(10,NULL,0,32)==AC_READ);assert(receive(11,NULL,0,32)==AC_READ);
}
static int image(const unsigned char *data,unsigned n,unsigned format,unsigned stride) {
    unsigned char body[2048]={0};assert(n+24<=sizeof(body));put(body,format);put(body+4,99);put(body+8,77);put(body+12,1);put(body+16,3);put(body+20,stride);
    memcpy(body+24,data,n);return receive(5,body,n+24,7);
}
static void finish(void) {
    assert(receive(14,NULL,0,32)==AC_READ && state.page_complete);
    assert(receive(13,NULL,0,32)==AC_READ);assert(receive(12,NULL,0,32)==AC_WRITE && !state.job_possible);
    write_part(1,32);assert(receive(1,NULL,0,32)==AC_DONE && !state.ownership);
}
int main(void) {
    unsigned groups=0;
    prepared(AC_GRAY8);assert(image((const unsigned char *)"abcXde",6,6,4)==AC_READ);
    assert(image((const unsigned char *)"fY",2,6,4)==AC_READ);finish();
    assert(state.width==3 && state.rows==2 && state.source_bytes==8 && state.source_used==8 && state.pixel_bytes==6);
    assert(!memcmp(source_buffer,"abcXdefY",8) && !memcmp(pixels,"abcdef",6) && pixels[6]==0xa5);groups++;
    prepared(AC_BRG8);unsigned char brg[]={1,2,3,99,11,12,13,98,21,22,23,97,4,5,6,96,14,15,16,95,24,25,26,94};
    assert(image(brg,9,10,4)==AC_READ);assert(image(brg+9,15,10,4)==AC_READ);finish();
    unsigned char rgb[]={11,21,1,12,22,2,13,23,3,14,24,4,15,25,5,16,26,6};
    assert(!memcmp(pixels,rgb,18) && !memcmp(source_buffer,brg,24) && state.pixel_bytes==18 && pixels[18]==0xa5);groups++;
    prepared(AC_GRAY8);assert(image((const unsigned char *)"abcXdef",7,6,4)==AC_READ);
    assert(receive(14,NULL,0,32)==AC_FAILED && state.error==AC_ERROR_ROWS && state.source_bytes==7 && state.pixel_bytes==3 && state.ownership==2);groups++;
    prepared(AC_GRAY8);assert(image((const unsigned char *)"abcXdefYghiZ",12,6,4)==AC_FAILED && state.error==AC_ERROR_ROWS && state.source_bytes==12);groups++;
    prepared(AC_GRAY8);assert(image((const unsigned char *)"abcXdefY",8,10,4)==AC_FAILED && state.error==AC_ERROR_IMAGE);groups++;
    begin(AC_GRAY8);assert(ac_cancel(&state,0)==AC_CANCELLED && !state.ownership && !state.job_possible);groups++;
    begin(AC_GRAY8);write_part(6,32);assert(receive(6,template_bytes,100,132)==AC_WRITE);write_part(0,32);assert(receive(0,NULL,0,32)==AC_WRITE);
    write_part(7,32);assert(ac_cancel(&state,0)==AC_WRITE && state.tx_part==1 && state.command==7);
    write_part(7,100);assert(receive(7,NULL,0,32)==AC_WRITE && state.command==1);write_part(1,32);
    assert(receive(1,NULL,0,32)==AC_CANCELLED && !state.ownership && !(state.issued&(1u<<2)));groups++;
    prepared(AC_GRAY8);assert(ac_cancel(&state,0)==AC_WRITE && state.command==3);write_part(3,32);
    assert(receive(4,NULL,0,32)==AC_WRITE && state.command==1 && state.aborted && !state.job_possible);
    write_part(1,32);assert(receive(1,NULL,0,32)==AC_CANCELLED && !state.ownership);
    prepared(AC_GRAY8);assert(ac_cancel(&state,0)==AC_WRITE);write_part(3,32);
    assert(receive(3,NULL,0,32)==AC_WRITE);write_part(1,32);assert(receive(1,NULL,0,32)==AC_CANCELLED);
    prepared(AC_GRAY8);assert(receive(4,NULL,0,32)==AC_WRITE && state.aborted);write_part(1,32);
    assert(receive(1,NULL,0,32)==AC_ABORTED && state.error==AC_ERROR_ABORT && !state.ownership);groups++;
    begin(AC_GRAY8);write_part(6,32);assert(receive(6,template_bytes,100,132)==AC_WRITE);write_part(0,32);
    unsigned char late[32]={0};put(late,AC_MAGIC);uint32_t used=0;
    assert(ac_feed(&state,late,32,&used,30000)==AC_FAILED && state.error==AC_ERROR_TIMEOUT && state.ownership==2);groups++;
    begin(AC_GRAY8);write_part(6,32);assert(receive(6,template_bytes,100,132)==AC_WRITE);
    assert(ac_write_result(&state,0,0,0)==AC_FAILED && state.ownership==1 && !state.last_write_known);
    const unsigned char *out;uint32_t size;assert(ac_next_write(&state,&out,&size)==AC_ARGUMENT);groups++;
    prepared(AC_GRAY8);unsigned char bad[32]={0};put(bad,AC_MAGIC);put(bad+4,5);put(bad+20,4097);
    assert(ac_feed(&state,bad,32,&used,0)==AC_FAILED && state.error==AC_ERROR_BUDGET);groups++;
    prepared(AC_GRAY8);unsigned char first[15]={0};put(first,AC_MAGIC);put(first+4,5);
    assert(ac_feed(&state,first,15,&used,0)==AC_READ && used==15);
    assert(ac_cancel(&state,0)==AC_WRITE && state.header_bytes==15 && state.command==3);groups++;
    assert(groups==12);printf("%u native acquisition groups passed; synthetic frames only\n",groups);return 0;
}
