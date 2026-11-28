/* SPDX-License-Identifier: GPL-2.0-or-later
 * Synthetic GDI, original fixed-tail behavior and EnableDS ordering.
 */
#include "twain_palette_win32.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static struct tw_source source;
static struct {uint32_t reserved;int dc,palette,total,short_read,release_error;unsigned gets,releases,caps,reads,acquires;} f;
static const struct tw_identity app={.id=42},other={.id=43},identity={.id=77};
static void reset(void) {memset(&f,0,sizeof(f));f.dc=f.palette=1;f.total=256;}
void *GetDC(void *window) {assert(!window);f.gets++;return f.dc?(void *)(uintptr_t)0x50000001:NULL;}
int ReleaseDC(void *window,void *dc) {assert(!window && dc==(void *)(uintptr_t)0x50000001);f.releases++;return !f.release_error;}
int GetDeviceCaps(void *dc,int kind) {
    assert(dc==(void *)(uintptr_t)0x50000001);f.caps++;
    if(kind==38)return f.palette?256:0;
    if(kind==106)return (int32_t)f.reserved;
    assert(kind==104);return f.total;
}
unsigned GetSystemPaletteEntries(void *dc,unsigned start,unsigned count,struct tw_win32_palette_entry *out) {
    assert(dc==(void *)(uintptr_t)0x50000001 && start+count<=(unsigned)f.total);f.reads++;
    for(unsigned i=0;i<count;i++) {
        unsigned char *raw=(unsigned char *)&out[i];
        for(unsigned c=0;c<4;c++)raw[c]=(unsigned char)((start+i)*(17+c*26)+c*39+13);
    }
    return (int)f.reads==f.short_read?(count?count-1:1):count;
}
static uint16_t acquire(void *context,struct tw_page *page) {(void)context;(void)page;f.acquires++;return TWC_CC_NODS;}
static void initialize(int with_system) {
    const struct tw_backend backend={.acquire=acquire};tw_source_initialize(&source,&backend,(struct tw_profile){2,150,150});
    assert(tw_source_enable_scan_settings(&source));
    if(with_system)assert(tw_source_enable_palette8_system(&source,tw_palette_win32_backend()));
}
uint16_t palette_init_reference(uint32_t reserved,uint32_t dc,uint32_t device,uint32_t seed,unsigned char *out) {
    reset();f.reserved=reserved;f.dc=(int)dc;f.palette=(int)device;initialize(1);
    for(unsigned slot=0;slot<4;slot++)for(unsigned i=0;i<1028;i++)((unsigned char *)&source.palette8[slot])[i]=(unsigned char)(seed+slot*71+i*19);
    source.condition=22;uint16_t cc=tw_source_palette8_initialize(&source);assert(source.condition==22 && !cc && !f.acquires);
    assert(f.gets==1 && f.releases==dc && f.reads==(dc && device?2u:0u));
    memcpy(out,source.palette8,sizeof(source.palette8));return cc;
}
static uint16_t custom(void *context,struct tw_palette_system *out) {out->reserved=257;return context?TWC_CC_OPERATIONERROR:0;}
static void fixed(const struct tw_palette8 *palette) {
    assert(palette->count==256 && !palette->type);
    for(unsigned i=0;i<256;i++)assert(palette->colors[i].blue==(i&3)*85 && palette->colors[i].green==(255*((i>>2)&7)+3)/7 && palette->colors[i].red==(255*((i>>5)&7)+3)/7);
}
int main(void) {
    unsigned cases=0;assert(sizeof(struct tw_palette8)==1028 && sizeof(struct tw_win32_palette_entry)==4);
    cases++;
    reset();initialize(0);assert(!tw_source_palette8_initialize(&source) && !f.gets);fixed(&source.palette8[0]);fixed(&source.palette8[1]);
    for(unsigned i=216;i<256;i++)assert(!source.palette8[2].colors[i].red && !source.palette8[2].colors[i].green && !source.palette8[2].colors[i].blue);
    cases++;
    unsigned char out[4112];assert(!palette_init_reference(20,1,1,197,out));
    assert(source.palette8[1].colors[0].red==13 && source.palette8[1].colors[0].green==52 && source.palette8[1].colors[0].blue==91);
    for(unsigned i=10;i<21;i++)assert(!source.palette8[1].colors[i].red && !source.palette8[1].colors[i].green && !source.palette8[1].colors[i].blue);
    for(unsigned i=21;i<256;i++)assert(source.palette8[1].colors[i].red==source.palette8[0].colors[i].red && source.palette8[1].colors[i].green==source.palette8[0].colors[i].green && source.palette8[1].colors[i].blue==source.palette8[0].colors[i].blue);
    for(unsigned slot=0;slot<4;slot++)for(unsigned i=0;i<256;i++)assert(source.palette8[slot].colors[i].index==(unsigned char)(197+slot*71+(4+4*i)*19));
    cases++;
    initialize(0);assert(!tw_source_enable_palette8_system(NULL,tw_palette_win32_backend()));assert(!tw_source_enable_palette8_system(&source,NULL));assert(tw_source_palette8_initialize(NULL)==10);
    source.acquiring=1;assert(!tw_source_enable_palette8_system(&source,tw_palette_win32_backend()) && tw_source_palette8_initialize(&source)==11);source.acquiring=0;
    assert(tw_source_enable_palette8_system(&source,tw_palette_win32_backend()) && !tw_source_enable_palette8_system(&source,tw_palette_win32_backend()));
    cases++;
    for(unsigned state=0;state<=9;state++)if(state!=4) {
        reset();initialize(1);source.owner=42;source.state=(uint16_t)state;struct tw_ui ui={0};
        assert(tw_source_entry(&source,&app,1,9,TWC_ENABLEDS,&ui)==1 && source.condition==11 && f.gets==1 && f.releases==1 && !f.acquires);fixed(&source.palette8[0]);
    }
    cases++;
    reset();initialize(1);source.owner=42;source.state=4;source.condition=22;struct tw_palette8 before=source.palette8[0];struct tw_ui ui={0};
    assert(tw_source_entry(&source,&other,1,9,TWC_ENABLEDS,&ui)==1 && source.condition==22 && !f.gets && !memcmp(&before,&source.palette8[0],sizeof(before)));
    cases++;
    reset();initialize(1);assert(!tw_source_entry(&source,&app,1,3,TWC_OPENDS,(void *)&identity));
    assert(tw_source_entry(&source,&app,1,9,TWC_ENABLEDS,&ui)==1 && source.condition==3 && f.gets==1 && f.releases==1 && f.acquires==1);fixed(&source.palette8[1]);
    cases++;
    reset();initialize(0);struct tw_palette_system_backend b={(void *)(uintptr_t)1,custom};assert(tw_source_enable_palette8_system(&source,&b));memset(&source.palette8[1],0x73,sizeof(before));before=source.palette8[1];
    assert(tw_source_palette8_initialize(&source)==5 && source.palette8_error==5 && !memcmp(&before,&source.palette8[1],sizeof(before)));fixed(&source.palette8[0]);
    source.state=4;source.owner=42;assert(tw_source_entry(&source,&app,1,9,TWC_ENABLEDS,&ui)==1 && source.condition==3 && f.acquires==1 && source.palette8_error==5);
    cases++;
    initialize(0);b.context=NULL;assert(tw_source_enable_palette8_system(&source,&b));before=source.palette8[1];source.condition=22;
    assert(tw_source_palette8_initialize(&source)==10 && source.condition==22 && !memcmp(&before,&source.palette8[1],sizeof(before)));
    cases++;
    assert(!palette_init_reference(20,0,1,0,out));assert(!f.releases && !f.caps && !f.reads);fixed(&source.palette8[1]);
    cases++;
    assert(!palette_init_reference(20,1,0,0,out));assert(f.releases==1 && f.caps==1 && !f.reads);fixed(&source.palette8[1]);
    cases++;
    reset();initialize(1);f.reserved=300;assert(!tw_source_palette8_initialize(&source) && source.palette8_system.reserved==256 && f.reads==2 && f.releases==1);
    cases++;
    reset();initialize(1);f.reserved=0xffffffffu;assert(!tw_source_palette8_initialize(&source) && source.palette8_system.reserved==256 && f.reads==2 && f.releases==1);
    cases++;
    for(int failure=0;failure<3;failure++) {
        reset();initialize(1);f.reserved=20;if(!failure)f.total=0;else f.short_read=failure;
        before=source.palette8[1];assert(tw_source_palette8_initialize(&source)==5 && source.palette8_error==5 && f.releases==1 && !memcmp(&before,&source.palette8[1],sizeof(before)));
    }
    cases++;
    reset();initialize(1);f.reserved=20;f.release_error=1;before=source.palette8[1];assert(tw_source_palette8_initialize(&source)==5 && f.gets==1 && f.releases==1 && !memcmp(&before,&source.palette8[1],sizeof(before)));
    assert(tw_source_palette8_initialize(&source)==5 && f.gets==1 && f.releases==1);
    cases++;
    assert(cases==15);puts("15 TWAIN palette initialization and GDI ownership cases passed; synthetic only");return 0;
}
