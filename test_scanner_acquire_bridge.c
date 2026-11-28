/* SPDX-License-Identifier: GPL-2.0-or-later. Offline differential test bridge. */
#include "scanner_acquire.h"
#include <string.h>
int acquisition_oracle(const unsigned char *input,uint32_t input_size,uint32_t cancel_at,const struct ac_config *config,
    unsigned char *pixels,unsigned char *source,unsigned char *commands,uint32_t *command_sizes,
    uint32_t *stats,unsigned char *settings) {
    struct ac_state s;unsigned char frame[4096],raw[4096],image[4096];
    struct ac_storage storage={frame,raw,image,sizeof(frame),sizeof(raw),sizeof(image)};
    int result=ac_begin(&s,config,&storage,0);uint32_t offset=0,written=0,parts=0,cancelled=0;
    for(unsigned step=0;step<20000 && (result==AC_WRITE || result==AC_READ);step++) {
        if(result==AC_READ && offset==cancel_at && !cancelled) {result=ac_cancel(&s,0);cancelled=1;}
        if(result==AC_WRITE) {
            const unsigned char *bytes;uint32_t size;
            if(ac_next_write(&s,&bytes,&size)!=AC_WRITE || parts>=16 || written+size>1024)return -1;
            memcpy(commands+written,bytes,size);written+=size;command_sizes[parts++]=size;
            result=ac_write_result(&s,1,size,0);
        } else {
            if(offset==input_size)break;
            uint32_t used=0;result=ac_feed(&s,input+offset,1,&used,0);offset+=used;
            if(!used)return -2;
        }
    }
    if(s.pixel_bytes>4096 || s.source_bytes>4096)return -3;
    memcpy(pixels,image,s.pixel_bytes);memcpy(source,raw,s.source_bytes);memcpy(settings,s.settings,100);
    const uint32_t values[16]={s.result,s.error,s.ownership,s.job_possible,s.width,s.rows,s.pixel_bytes,s.source_bytes,
        s.source_used,s.operation,s.status,s.event,s.frames,s.wire_bytes,parts,offset};
    memcpy(stats,values,sizeof(values));return (int)written;
}
