/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic source/metadata owners. */
#include "twain_core.h"
#include "twain_dib.h"
#include "twain_bmp.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
struct fixture {
    struct tw_source source;
    struct tw_palette palette,expected;
    unsigned char pixels[32],file[4096];uint32_t used;
    unsigned fail_release,fail_allocate,attach,calls,releases,allocated,freed,bad_page,error_after_attach;
};
static struct fixture fixtures[12];
static const struct tw_identity app={.id=42},identity={.id=77};
static uint16_t call(struct fixture *f,uint32_t dg,uint16_t dat,uint16_t msg,void *p) {
    return tw_source_entry(&f->source,&app,dg,dat,msg,p);
}
static void *allocate(void *ctx,uint32_t bytes) {struct fixture *f=ctx;if(f->fail_allocate)return NULL;f->allocated++;return malloc(bytes);}
static void *lock(void *ctx,void *p) {(void)ctx;return p;}
static void unlock(void *ctx,void *p) {(void)ctx;(void)p;}
static void release_memory(void *ctx,void *p) {struct fixture *f=ctx;f->freed++;free(p);}
static int event(void *ctx,const void *e) {return ctx==e;}
static int release_page(void *ctx,const struct tw_page *p) {
    struct fixture *f=ctx;assert((p==&f->source.page || p==&f->source.reset_page) && p->lease==f);f->releases++;return f->fail_release?-1:0;
}
static uint16_t acquire(void *ctx,struct tw_page *page) {
    struct fixture *f=ctx;struct tw_source *s=&f->source;f->calls++;
    assert(s->acquiring && !s->held && !s->palette.count && !tw_source_page_palette(s,page));
    struct tw_scan_request request;assert(!tw_source_scan_request(s,&request) && request.contrast==s->contrast);
    assert(tw_source_set_scan_contrast(s,0)==11 && s->contrast==request.contrast);
    unsigned pixel=s->profile.pixel_type,stride=pixel==0?4:pixel==1?5:9;
    *page=(struct tw_page){f->pixels,f,2*stride,3,2,stride,150,150,(uint16_t)pixel};
    if(f->attach) {
        struct tw_page alias=*page;assert(tw_source_attach_palette(s,&alias,&f->palette)==11);
        unsigned saved=f->palette.count;f->palette.count=3;assert(tw_source_attach_palette(s,page,&f->palette)==10 && !s->palette.count);f->palette.count=saved;
        assert(!tw_source_attach_palette(s,page,&f->palette));
        assert(!tw_source_attach_palette(s,page,NULL) && !s->palette.count);
        assert(!tw_source_attach_palette(s,page,&f->palette));
        memset(f->palette.colors,0,sizeof(f->palette.colors)); /* Temporary provider storage expires. */
        assert(!memcmp(s->palette.colors,f->expected.colors,s->palette.count*4));
    }
    if(f->bad_page)page->bytes++;
    return f->error_after_attach?5:0;
}
static uint16_t prepare(void *ctx,const char *name,uint16_t *out) {(void)ctx;assert(name[0]=='C');out[0]='C';out[1]=0;return 0;}
static uint16_t temporary(void *ctx,uint16_t *out) {(void)ctx;(void)out;abort();}
static uint16_t sink(void *ctx,const void *data,uint32_t n) {
    struct fixture *f=ctx;assert(n<=sizeof(f->file)-f->used);memcpy(f->file+f->used,data,n);f->used+=n;return 0;
}
static uint16_t write_page(void *ctx,const uint16_t *name,const struct tw_page *page) {
    struct fixture *f=ctx;assert(name[0]=='C');unsigned char row[32];f->used=0;
    return tw_bmp_palette_encode(page,tw_source_page_palette(&f->source,page),row,sizeof(row),f,sink);
}
static uint32_t le32(const void *p) {uint32_t n;memcpy(&n,p,4);return n;}
static void set(struct fixture *f,uint16_t cap,uint32_t item) {
    struct tw_onevalue v={4,item};struct tw_capability c={cap,5,&v};assert(!call(f,1,1,TWC_SET,&c));
}
static void setup(struct fixture *f,unsigned pixel,unsigned transfer) {
    struct tw_backend b={f,acquire,release_page,event,allocate,lock,unlock,release_memory};
    tw_source_initialize(&f->source,&b,(struct tw_profile){(uint16_t)pixel,150,150});
    assert(tw_source_set_scan_contrast(&f->source,0)==13);
    assert(tw_source_enable_scan_settings(&f->source));assert(tw_source_set_scan_contrast(&f->source,0)==11);
    struct tw_file_backend file={f,prepare,temporary,write_page};assert(tw_source_enable_file_transfer(&f->source,&file));
    assert(!call(f,1,3,TWC_OPENDS,(void *)&identity));set(f,0x103,transfer);
    assert(!tw_source_set_scan_contrast(&f->source,-683));
    assert(tw_source_set_scan_contrast(&f->source,1001)==10 && f->source.contrast==-683);
    struct tw_onevalue v={4,500};struct tw_capability c={0x1103,5,&v};assert(call(f,1,1,TWC_SET,&c)==1 && f->source.condition==13 && f->source.contrast==-683);
    for(unsigned i=0;i<32;i++)f->pixels[i]=(unsigned char)(i*17);
    if(pixel==0) {f->pixels[0]=0x60;f->pixels[4]=0x40;}
    if(pixel==1) {const unsigned char p[10]={0,7,255,0xe7,0x77,13,128,200,0xe7,0x77};memcpy(f->pixels,p,10);}
    f->palette.count=pixel==0?2:256;
    for(uint32_t i=0;i<f->palette.count;i++) {
        f->palette.colors[i][0]=(unsigned char)(i*23+32);f->palette.colors[i][1]=(unsigned char)(i*7+33);f->palette.colors[i][2]=(unsigned char)(i*11+34);f->palette.colors[i][3]=(unsigned char)(i^0xe7);
    }
    f->expected=f->palette;f->attach=pixel<=1;
    assert(tw_source_attach_palette(&f->source,&f->source.page,&f->palette)==11);
    if(transfer==1) {struct tw_setup_file file_setup={0};memcpy(file_setup.name,"C:\\image.bmp",13);file_setup.format=2;assert(!call(f,1,TWC_SETUP_FILE,TWC_SET,&file_setup));}
}
static void enable(struct fixture *f,struct tw_ui *ui) {
    assert(!call(f,1,9,TWC_ENABLEDS,ui) && !f->source.acquiring && f->source.held);
    const struct tw_palette *palette=tw_source_page_palette(&f->source,&f->source.page);
    assert((palette!=NULL)==(f->attach!=0));
    if(palette)assert(palette!=&f->palette && palette->count==f->expected.count && !memcmp(palette->colors,f->expected.colors,palette->count*4));
    assert(tw_source_set_scan_contrast(&f->source,0)==11);
    struct tw_event e={f,0};assert(call(f,1,2,TWC_PROCESSEVENT,&e)==4 && e.message==TWC_XFERREADY);
}
int main(void) {
    _Static_assert(sizeof(struct tw_scan_request)==48 && offsetof(struct tw_scan_request,contrast)==44,"private request snapshot");
    unsigned cases=0;
    for(unsigned pixel=0;pixel<3;pixel++)for(unsigned transfer=0;transfer<3;transfer++) {
        struct fixture *f=&fixtures[cases++];setup(f,pixel,transfer);struct tw_ui ui={0};enable(f,&ui);
        void *dib=NULL;
        if(transfer==0) {
            f->fail_allocate=1;assert(call(f,2,TWC_IMAGE_NATIVE,TWC_GET,&dib)==1 && !dib && f->source.held && !f->source.done);f->fail_allocate=0;
            assert(call(f,2,TWC_IMAGE_NATIVE,TWC_GET,&dib)==6 && dib);
            if(f->attach)assert(!memcmp((unsigned char *)dib+40,f->expected.colors,f->expected.count*4));
        } else if(transfer==1) {
            assert(call(f,2,TWC_IMAGE_FILE,TWC_GET,NULL)==6 && f->file[0]=='B' && f->used==78);
            if(f->attach)for(unsigned y=0;y<2;y++)for(unsigned x=0;x<3;x++) {
                uint32_t index=pixel==0?((f->pixels[y*4]&(128u>>x))?1u:0u):f->pixels[y*5+x];
                assert(!memcmp(f->file+54+(1-y)*12+3*x,f->expected.colors[index],3));
            }
        } else {
            unsigned char out[16384];memset(out,0xa5,sizeof(out));struct tw_image_memory m={0};m.memory=(struct tw_memory){9,sizeof(out),out};
            unsigned logical=pixel==0?4:pixel==1?3:9,stride=(logical+3)&~3u;
            assert(call(f,2,TWC_IMAGE_MEMORY,TWC_GET,&m)==6 && m.bytes_per_row==stride && m.bytes_written==2*stride && out[m.bytes_written]==0xa5);
            for(unsigned y=0;y<2;y++) {assert(!memcmp(out+y*stride,f->pixels+y*f->source.page.stride,logical));for(unsigned i=logical;i<stride;i++)assert(out[y*stride+i]==0xa5);}
        }
        struct tw_pending pending={0};assert(!call(f,1,5,TWC_ENDXFER,&pending) && !f->source.palette.count && !tw_source_page_palette(&f->source,&f->source.page) && f->releases==1);
        if(dib) {assert(le32((unsigned char *)dib+4)==3);if(f->attach)assert(!memcmp((unsigned char *)dib+40,f->expected.colors,f->expected.count*4));release_memory(f,dib);}
        assert(!call(f,1,9,TWC_DISABLEDS,&ui) && !tw_source_set_scan_contrast(&f->source,0));
        /* Next acquire has no metadata, so no stale palette is published. */
        f->attach=0;enable(f,&ui);pending=(struct tw_pending){0};assert(!call(f,1,5,TWC_RESET,&pending));
        assert(!call(f,1,9,TWC_DISABLEDS,&ui) && !call(f,1,3,TWC_CLOSEDS,NULL));
        assert(!call(f,1,3,TWC_OPENDS,(void *)&identity) && !f->source.contrast);assert(!call(f,1,3,TWC_CLOSEDS,NULL));assert(f->allocated==f->freed);
    }
    struct fixture *f=&fixtures[cases++];setup(f,1,0);struct tw_ui ui={0};enable(f,&ui);f->fail_release=1;struct tw_pending p={0};
    assert(!call(f,1,5,TWC_RESET,&p) && !f->source.uncertain && f->source.reset_held && !f->releases && !f->source.palette.count);
    assert(call(f,1,5,TWC_ENDXFER,&p)==1 && f->source.uncertain && f->source.reset_held && f->source.reset_page.data==f->pixels && f->source.reset_page.lease==f);
    assert(!tw_source_page_palette(&f->source,&f->source.page) && f->releases==1 && tw_source_set_scan_contrast(&f->source,0)==11);
    assert(call(f,1,3,TWC_CLOSEDS,NULL)==1 && f->releases==1);
    struct fixture *invalid_page=&fixtures[cases++];setup(invalid_page,1,0);invalid_page->bad_page=1;
    assert(call(invalid_page,1,9,TWC_ENABLEDS,&ui)==1 && invalid_page->source.condition==10 && !invalid_page->source.held && !invalid_page->source.palette.count && !invalid_page->source.acquiring && invalid_page->releases==1);
    assert(!call(invalid_page,1,3,TWC_CLOSEDS,NULL));
    struct fixture *failed_acquire=&fixtures[cases++];setup(failed_acquire,1,0);failed_acquire->error_after_attach=1;
    assert(call(failed_acquire,1,9,TWC_ENABLEDS,&ui)==1 && failed_acquire->source.uncertain && failed_acquire->source.held && failed_acquire->source.palette.count==256 && !failed_acquire->source.acquiring && !failed_acquire->releases);
    assert(!tw_source_page_palette(&failed_acquire->source,&failed_acquire->source.page) && call(failed_acquire,1,3,TWC_CLOSEDS,NULL)==1 && !failed_acquire->releases);
    /* Palette validation/alias failures precede allocation or output writes. */
    struct tw_palette invalid={3,{{0}}};uint32_t size=0xdeadbeef,row=0xdeadbeef;unsigned char out[4096];memset(out,0xa5,sizeof(out));
    assert(tw_dib_palette_size(&f->source.page,&invalid,&size)==10 && size==0xdeadbeef);
    assert(tw_bmp_palette_size(&f->source.page,&invalid,&size,&row)==10 && row==0xdeadbeef);
    assert(tw_dib_palette_encode(&f->source.page,&invalid,out,sizeof(out))==10);
    for(unsigned i=0;i<sizeof(out);i++) {assert(out[i]==0xa5);}
    assert(tw_dib_palette_encode(&f->source.page,&f->expected,&f->expected,4096)==10);
    assert(tw_bmp_palette_encode(&f->source.page,&f->expected,&f->expected,4096,f,sink)==10);
    assert(cases==12);puts("12 TWAIN palette ownership and transfer cases passed; synthetic only");return 0;
}
