/* SPDX-License-Identifier: GPL-2.0-or-later
 * Cached TW_PALETTE8 behavior. Synthetic metadata; no SDK/UI/device I/O.
 */
#include "twain_core.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static struct tw_source source;
static const struct tw_identity app={.id=42},foreign_app={.id=43},identity={.id=77};
static struct tw_palette input;
static unsigned callbacks;
static uint16_t acquire(void *c,struct tw_page *p) {(void)c;(void)p;callbacks++;return 3;}
static void initialize(void) {
    struct tw_backend backend={0};backend.acquire=acquire;
    tw_source_initialize(&source,&backend,(struct tw_profile){2,150,150});
    callbacks=0;assert(tw_source_enable_scan_settings(&source));
}
static uint16_t entry(uint16_t msg,void *out) {return tw_source_entry(&source,&app,2,TWC_PALETTE8,msg,out);}
static void fill_palette(unsigned seed) {
    input.count=256;
    for(unsigned i=0;i<256;i++)for(unsigned c=0;c<4;c++)input.colors[i][c]=(unsigned char)(seed+i*(17+c*14)+c*53);
}
static void assert_conversion(const struct tw_palette8 *out,const struct tw_palette *in,unsigned char index) {
    assert(out->count==256 && !out->type);
    for(unsigned i=0;i<256;i++)assert(out->colors[i].index==index && out->colors[i].red==in->colors[i][2] &&
        out->colors[i].green==in->colors[i][1] && out->colors[i].blue==in->colors[i][0]);
}
/* Stable wire output for acquired x86 and ARMv6 differential replay. Buffers
 * are valid/disjoint. Initial arbitrary cache bytes test exact copy behavior. */
uint32_t palette8_reference_run(uint32_t state,uint32_t selector,uint32_t allocated,uint32_t bits,
    uint32_t msg,uint32_t foreign,uint32_t seed,uint32_t zero_caches,unsigned char *output) {
    initialize();source.state=(uint16_t)state;source.owner=42;source.palette_selector=selector;
    source.preview_allocated=(uint16_t)allocated;source.preview_bits=(uint16_t)bits;source.condition=29;
    fill_palette(seed);source.preview_palette=input;
    for(unsigned slot=0;slot<4;slot++) {
        unsigned char *raw=(unsigned char *)&source.palette8[slot];
        for(unsigned i=0;i<sizeof(struct tw_palette8);i++)raw[i]=zero_caches?0:(unsigned char)(seed+slot*61+i*29+i/7);
    }
    unsigned char guarded[1060];memset(guarded,0xa5,sizeof(guarded));
    uint16_t rc=tw_source_entry(&source,foreign?&foreign_app:&app,2,TWC_PALETTE8,(uint16_t)msg,guarded+16);
    assert(!callbacks && source.owner==42 && source.state==(uint16_t)state && source.palette_selector==selector);
    for(unsigned i=0;i<16;i++)assert(guarded[i]==0xa5 && guarded[1044+i]==0xa5);
    memcpy(output,guarded,sizeof(guarded));memcpy(output+sizeof(guarded),source.palette8,sizeof(source.palette8));
    return rc|((uint32_t)source.condition<<16);
}
#ifndef PALETTE8_REFERENCE_ONLY
int main(void) {
    unsigned cases=0;struct tw_palette8 out,before;initialize();
    assert(sizeof(out)==1028 && offsetof(struct tw_palette8,colors)==4 && sizeof(struct tw_element8)==4);cases++;
    assert(tw_source_entry(&source,&app,1,3,TWC_OPENDS,(void *)&identity)==0);
    memset(&out,0xa5,sizeof(out));assert(!entry(TWC_GET,&out));before=(struct tw_palette8){0};assert(!memcmp(&out,&before,sizeof(out)));cases++;
    fill_palette(73);
    for(unsigned slot=0;slot<3;slot++) {
        memset(&source.palette8[slot],0x80+slot,sizeof(out));source.condition=22;
        assert(!tw_source_palette8_store(&source,slot,&input) && source.condition==22);
        assert_conversion(&source.palette8[slot],&input,(unsigned char)(0x80+slot));
    }
    cases++;
    /* Storage owns a copy and never changes input or source-held page palette. */
    before=source.palette8[0];input.colors[0][2]^=255;assert(!memcmp(&before,&source.palette8[0],sizeof(out)));
    for(unsigned i=0;i<sizeof(source.palette);i++)assert(((unsigned char *)&source.palette)[i]==0);
    cases++;
    const uint32_t selectors[]={1002,1004,0,1001,1003,1005,0xffffffffu};
    for(unsigned i=0;i<sizeof(selectors)/sizeof(*selectors);i++) {
        assert(!tw_source_palette8_selector(&source,selectors[i]));memset(&out,0xa5,sizeof(out));
        assert(!entry(TWC_GET,&out));unsigned slot=selectors[i]==1002?0:selectors[i]==1004?1:2;
        assert(!memcmp(&out,&source.palette8[slot],sizeof(out)));
    }
    cases++;
    fill_palette(119);memset(&source.palette8[3],0x6d,sizeof(out));assert(!tw_source_palette8_preview(&source,1,8,&input));
    assert(!entry(TWC_GET,&out));assert_conversion(&out,&input,0x6d);input.colors[0][0]^=255;
    assert(!entry(TWC_GET,&out));assert(out.colors[0].blue!=input.colors[0][0]);cases++;
    for(unsigned bits=0;bits<=64;bits++)if(bits!=8) {
        assert(!tw_source_palette8_preview(&source,1,(uint16_t)bits,NULL));assert(!entry(TWC_GET,&out));
        assert(!memcmp(&out,&source.palette8[2],sizeof(out)));
    }
    assert(!tw_source_palette8_preview(&source,0,8,NULL));assert(!entry(TWC_GET,&out));assert(!memcmp(&out,&source.palette8[2],sizeof(out)));cases++;
    /* Preview conversion occurs on GET even when sequence validation fails. */
    assert(!tw_source_palette8_preview(&source,1,8,&input));
    for(unsigned state=0;state<=9;state++) {
        source.state=(uint16_t)state;memset(&source.palette8[3],0x43,sizeof(out));memset(&out,0xa5,sizeof(out));before=out;
        uint16_t rc=entry(TWC_GET,&out);assert_conversion(&source.palette8[3],&input,0x43);
        if(state>=4 && state<=6)assert(!rc && !memcmp(&out,&source.palette8[3],sizeof(out)));
        else assert(rc==1 && source.condition==11 && !memcmp(&out,&before,sizeof(out)));
    }
    cases++;
    for(unsigned state=0;state<=9;state++)for(unsigned msg=0;msg<=8;msg++)if(msg!=1) {
        source.state=(uint16_t)state;memset(&source.palette8[3],0x37,sizeof(out));before=source.palette8[3];
        source.condition=22;assert(entry((uint16_t)msg,&out)==1 && !source.condition && !memcmp(&before,&source.palette8[3],sizeof(out)));
    }
    cases++;
    source.state=4;source.condition=22;before=source.palette8[3];
    assert(tw_source_entry(&source,&foreign_app,2,TWC_PALETTE8,TWC_GET,&out)==1 && source.condition==22 && !memcmp(&before,&source.palette8[3],sizeof(out)));cases++;
    assert(entry(TWC_GET,NULL)==1 && source.condition==10);assert_conversion(&source.palette8[3],&input,0x37);cases++;
    /* Preview snapshot is independent of held/uncertain acquisition storage. */
    source.held=1;source.uncertain=1;assert(!entry(TWC_GET,&out));assert_conversion(&out,&input,0x37);
    assert(tw_source_palette8_store(&source,0,&input)==11 && tw_source_palette8_preview(&source,0,0,NULL)==11 && tw_source_palette8_selector(&source,1002)==11);
    source.held=source.uncertain=0;cases++;
    source.condition=22;struct tw_source saved=source;
    input.count=255;assert(tw_source_palette8_store(&source,0,&input)==10);assert(tw_source_palette8_preview(&source,1,8,&input)==10);input.count=256;
    assert(tw_source_palette8_store(&source,3,&input)==10 && tw_source_palette8_store(&source,0,NULL)==10);
    assert(tw_source_palette8_store(&source,0,&source.preview_palette)==10 && tw_source_palette8_preview(&source,1,8,&source.preview_palette)==10);
    assert(tw_source_palette8_preview(&source,2,8,&input)==10 && tw_source_palette8_preview(&source,1,8,NULL)==10);
    assert(!memcmp(&saved,&source,sizeof(source)));cases++;
    assert(tw_source_palette8_store(NULL,0,&input)==10 && tw_source_palette8_preview(NULL,1,8,&input)==10 && tw_source_palette8_selector(NULL,1002)==10);
    for(unsigned state=0;state<=9;state++) {
        source.state=(uint16_t)state;source.acquiring=1;saved=source;
        assert(tw_source_palette8_store(&source,0,&input)==11 && tw_source_palette8_preview(&source,1,8,&input)==11 && tw_source_palette8_selector(&source,1002)==11);
        assert(!memcmp(&saved,&source,sizeof(source)));source.acquiring=0;
    }
    source.state=4;source.configurable=0;assert(tw_source_palette8_selector(&source,1002)==13);source.configurable=1;cases++;
    /* Close/reopen does not reset process-lifetime caches or selector. */
    assert(!tw_source_palette8_preview(&source,1,8,&input));assert(!tw_source_palette8_selector(&source,1004));
    assert(!entry(TWC_GET,&out));before=out;assert(!tw_source_entry(&source,&app,1,3,TWC_CLOSEDS,NULL));
    assert(source.palette_selector==1004 && source.preview_allocated==1 && !memcmp(&source.palette8[3],&before,sizeof(before)));
    assert(!tw_source_entry(&source,&app,1,3,TWC_OPENDS,(void *)&identity));assert(!entry(TWC_GET,&out) && !memcmp(&before,&out,sizeof(out)));cases++;
    assert(!callbacks && cases==15);puts("15 TWAIN palette8 cache and dispatch cases passed; synthetic metadata only");return 0;
}
#endif
