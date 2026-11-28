/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic GDI/resource backend. */
#include "print_ddi_internal.h"
#include "test_print_ddi_cases.h"
#define T(x) do {if(!(x))td_panic(__LINE__);} while(0)
struct allocation {unsigned char *raw,*p;uint32_t n;};
struct resource {uint32_t live,palette;struct pd_size size;int32_t stride;uint32_t format,flags;void *bits;};
struct fake {
    struct allocation memory[16];struct resource resources[16];
    uint32_t flags,alloc_calls,bitmap_calls,palette_calls,associate_calls,delete_calls;
    uint32_t fail_alloc,fail_bitmap,fail_palette,fail_associate,fail_delete,fail_delete_palette;
    void *last_hdev;uint32_t last_hooks;
};
static struct fake a,b;static struct pd_services selected;static struct td_result result;
static _Alignas(struct pd_gdiinfo) unsigned char caps_store[512];
static _Alignas(struct pd_devinfo) unsigned char info_store[512];
static unsigned char mode[4096];
static uint16_t port[32];
static void zero(void *p,uint32_t n) {unsigned char *b_=p;for(uint32_t i=0;i<n;i++)b_[i]=0;}
static void fill(void *p,uint32_t n,unsigned char value) {unsigned char *b_=p;for(uint32_t i=0;i<n;i++)b_[i]=value;}
static void copy(void *d,const void *s,uint32_t n) {unsigned char *a_=d;const unsigned char *b_=s;for(uint32_t i=0;i<n;i++)a_[i]=b_[i];}
static int same(const void *a_,const void *b_,uint32_t n) {const unsigned char *x=a_,*y=b_;for(uint32_t i=0;i<n;i++)if(x[i]!=y[i])return 0;return 1;}
static uint32_t word(const unsigned char *p) {return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static void put(unsigned char *p,uint32_t n) {p[0]=(unsigned char)n;p[1]=(unsigned char)(n>>8);p[2]=(unsigned char)(n>>16);p[3]=(unsigned char)(n>>24);}
static uint32_t min(uint32_t x,uint32_t y) {return x<y?x:y;}
static void guards(struct allocation *m) {
    for(uint32_t i=0;i<32;i++)T(m->raw[i]==0xa5&&m->p[m->n+i]==0x5a);
    result.guard_checks++;
}
static void *allocate(void *context,uint32_t n) {
    struct fake *f=context;f->alloc_calls++;if(f->fail_alloc==f->alloc_calls)return NULL;
    for(unsigned i=0;i<16;i++)if(!f->memory[i].raw) {
        unsigned char *raw=td_heap_alloc(n+64);T(raw);f->memory[i]=(struct allocation){raw,raw+32,n};
        fill(raw,32,0xa5);fill(raw+32,n,0xcd);fill(raw+32+n,32,0x5a);result.allocations++;return raw+32;
    }
    td_panic(__LINE__);
}
static void release(void *context,void *p) {
    struct fake *f=context;
    for(unsigned i=0;i<16;i++)if(f->memory[i].p==p&&f->memory[i].raw) {
        guards(&f->memory[i]);fill(p,f->memory[i].n,0xee);td_heap_free(f->memory[i].raw);zero(&f->memory[i],sizeof(f->memory[i]));return;
    }
    td_panic(__LINE__);
}
static struct resource *resource(struct fake *f,void *p) {
    for(unsigned i=0;i<16;i++)if(p==&f->resources[i]) {T(f->resources[i].live);return &f->resources[i];}
    td_panic(__LINE__);
}
static struct resource *new_resource(struct fake *f) {
    for(unsigned i=0;i<16;i++)if(!f->resources[i].live) {zero(&f->resources[i],sizeof(f->resources[i]));f->resources[i].live=1;return &f->resources[i];}
    td_panic(__LINE__);
}
static uint32_t query(void *context,void *printer) {T(printer==(void *)(uintptr_t)0x1136);return ((struct fake *)context)->flags;}
static void *palette(void *context) {
    struct fake *f=context;f->palette_calls++;if(f->fail_palette)return NULL;
    struct resource *r=new_resource(f);r->palette=1;result.palettes++;return r;
}
static uint32_t delete_palette(void *context,void *p) {
    struct fake *f=context;struct resource *r=resource(f,p);T(r->palette);if(f->fail_delete_palette)return 0;r->live=0;return 1;
}
static void *bitmap(void *context,struct pd_size size,int32_t stride,uint32_t format,uint32_t flags,void *bits) {
    struct fake *f=context;f->bitmap_calls++;if(f->bitmap_calls==f->fail_bitmap)return NULL;
    struct resource *r=new_resource(f);r->size=size;r->stride=stride;r->format=format;r->flags=flags;r->bits=bits;result.bitmaps++;return r;
}
static uint32_t associate(void *context,void *p,void *hdev,uint32_t flags) {
    struct fake *f=context;T(!resource(f,p)->palette);f->associate_calls++;f->last_hdev=hdev;f->last_hooks=flags;return !f->fail_associate;
}
static uint32_t delete_surface(void *context,void *p) {
    struct fake *f=context;struct resource *r=resource(f,p);T(!r->palette);f->delete_calls++;if(f->fail_delete)return 0;r->live=0;return 1;
}
static void select_fake(struct fake *f) {selected=(struct pd_services){f,allocate,release,query,palette,delete_palette,bitmap,associate,delete_surface};}
const struct pd_services *pd_default_services(void) {return &selected;}
static void empty(struct fake *f) {
    for(unsigned i=0;i<16;i++) {T(!f->memory[i].raw);T(!f->resources[i].live);}
}
static void reset_fake(struct fake *f) {empty(f);zero(f,sizeof(*f));select_fake(f);}
static void buffers(void) {fill(caps_store,sizeof(caps_store),0xa5);fill(info_store,sizeof(info_store),0xa5);}
static void *enable(const unsigned char *dm,const uint16_t *address,uint32_t patterns,void **handles,uint32_t cb,uint32_t ib) {
    return DrvEnablePDEV(dm,address,patterns,handles,cb,(struct pd_gdiinfo *)(caps_store+16),ib,(struct pd_devinfo *)(info_store+16),NULL,NULL,(void *)(uintptr_t)0x1136);
}
static void output_guards(uint32_t cb,uint32_t ib) {
    for(uint32_t i=0;i<16;i++)T(caps_store[i]==0xa5&&info_store[i]==0xa5);
    for(uint32_t i=16+min(cb,sizeof(struct pd_gdiinfo));i<sizeof(caps_store);i++)T(caps_store[i]==0xa5);
    for(uint32_t i=16+min(ib,sizeof(struct pd_devinfo));i<sizeof(info_store);i++)T(info_store[i]==0xa5);
}
static void pattern_check(struct fake *f,void *handle,uint32_t index) {
    struct resource *r=resource(f,handle);T(r->size.cx==8&&r->size.cy==8&&r->stride==4&&r->format==1&&r->flags==1&&r->bits);
    const unsigned char *p=r->bits;
    for(uint32_t y=0;y<8;y++) {
        for(uint32_t x=0;x<8;x++) {
            uint32_t line=index==0?y==0:index==1?x==0:index==2?x+y==7:index==3?x==y:index==4?x==0||y==0:x==y||x+y==7;
            T(((p[y*4]>>(7-x))&1)==!line);
        }
        T(!p[y*4+1]&&!p[y*4+2]&&!p[y*4+3]);
    }
}
static void oracle_case(const unsigned char *dm,uint32_t flags,const unsigned char *caps,const unsigned char *info) {
    reset_fake(&a);a.flags=flags;buffers();void *patterns[8];fill(patterns,sizeof(patterns),0xa5);
    void *d=enable(dm,port,8,patterns,sizeof(struct pd_gdiinfo),sizeof(struct pd_devinfo));T(d);
    for(unsigned n=0;n<280;n++)if(caps_store[16+n]!=caps[n]) {td_mismatch(0,n,caps_store[16+n],caps[n]);td_panic(__LINE__);}
    for(unsigned n=0;n<292;n++)if(info_store[16+n]!=info[n]) {td_mismatch(1,n,info_store[16+n],info[n]);td_panic(__LINE__);}
    struct pd_devinfo *i=(struct pd_devinfo *)(info_store+16);T(i->hpalDefault==&a.resources[0]&&i->flGraphicsCaps2==0);
    for(uint32_t n=280;n<sizeof(struct pd_gdiinfo);n++)T(caps_store[16+n]==0);
    T(!patterns[6]&&!patterns[7]);for(unsigned n=0;n<6;n++)pattern_check(&a,patterns[n],n);
    struct pd_config config;T(pd_read_config(d,&config));T(config.width==word(caps+16)&&config.height==word(caps+20));
    output_guards(sizeof(struct pd_gdiinfo),sizeof(struct pd_devinfo));T(!DrvEnableSurface(d));
    DrvCompletePDEV(d,(void *)(uintptr_t)0x1234);void *h=DrvEnableSurface(d);T(h);
    struct resource *r=resource(&a,h);T(r->format==5&&r->flags==1&&!r->bits&&r->size.cx==(int32_t)config.width&&r->size.cy==(int32_t)config.height);
    T(r->stride==(int32_t)((config.width*24+31)/32*4));T(a.last_hdev==(void *)(uintptr_t)0x1234&&!a.last_hooks);
    uint32_t calls=a.bitmap_calls;T(DrvEnableSurface(d)==h&&a.bitmap_calls==calls);
    DrvCompletePDEV(d,(void *)(uintptr_t)0x4321);T(DrvEnableSurface(d)==h&&a.associate_calls==1);
    DrvDisableSurface(d);DrvCompletePDEV(d,(void *)(uintptr_t)0x4321);T(DrvEnableSurface(d));T(a.last_hdev==(void *)(uintptr_t)0x4321);
    T(pd_dispose(d));empty(&a);result.oracle_cases++;
}
static void failures(const unsigned char *dm) {
    for(uint32_t n=1;n<=3;n++) {
        reset_fake(&a);a.fail_alloc=n;buffers();T(!enable(dm,port,0,NULL,sizeof(struct pd_gdiinfo),sizeof(struct pd_devinfo)));
        empty(&a);for(unsigned i=0;i<sizeof(caps_store);i++)T(caps_store[i]==0xa5);result.scenarios++;
    }
    reset_fake(&a);a.fail_palette=1;buffers();T(!enable(dm,port,0,NULL,sizeof(struct pd_gdiinfo),sizeof(struct pd_devinfo)));empty(&a);result.scenarios++;
    for(uint32_t n=1;n<=6;n++) {
        reset_fake(&a);a.fail_bitmap=n;void *handles[6];fill(handles,sizeof(handles),0xa5);buffers();
        T(!enable(dm,port,6,handles,sizeof(struct pd_gdiinfo),sizeof(struct pd_devinfo)));empty(&a);
        for(unsigned i=0;i<sizeof(handles);i++)T(((unsigned char *)handles)[i]==0xa5);
        result.scenarios++;
    }
    for(unsigned test=0;test<5;test++) {
        reset_fake(&a);buffers();void *d=enable(dm,port,0,NULL,sizeof(struct pd_gdiinfo),sizeof(struct pd_devinfo));T(d);DrvCompletePDEV(d,(void *)(uintptr_t)0x1234);
        if(test==0) {a.fail_bitmap=1;T(!DrvEnableSurface(d));a.fail_bitmap=0;T(DrvEnableSurface(d));}
        if(test==1) {a.fail_associate=1;T(!DrvEnableSurface(d));T(a.delete_calls==1);a.fail_associate=0;T(DrvEnableSurface(d));}
        if(test==2) {a.fail_associate=a.fail_delete=1;T(!DrvEnableSurface(d));uint32_t calls=a.bitmap_calls;T(!DrvEnableSurface(d)&&a.bitmap_calls==calls);a.fail_associate=a.fail_delete=0;DrvDisableSurface(d);T(DrvEnableSurface(d));}
        if(test==3) {T(DrvEnableSurface(d));a.fail_delete=1;T(!pd_dispose(d));T(!pd_read_config(d,&(struct pd_config){0})&&!DrvEnableSurface(d));a.fail_delete=0;}
        if(test==4) {a.fail_delete_palette=1;T(!pd_dispose(d));a.fail_delete_palette=0;}
        T(pd_dispose(d));empty(&a);result.scenarios++;
    }
}
static void boundaries(const unsigned char *dm,uint32_t n) {
    for(uint32_t length=0;length<72;length++) {struct pd_config c;fill(&c,sizeof(c),0xa5);T(!pd_parse_devmode(dm,length,0,&c));for(unsigned i=0;i<sizeof(c);i++)T(((unsigned char *)&c)[i]==0xa5);result.scenarios++;}
    const uint32_t positions[]={68,70,220+0x174,220+0x200,220+0x200+0x104,220+0x200+0x108,220+0x200+0x11c,220+0x200+0x120};
    for(unsigned i=0;i<sizeof(positions)/sizeof(positions[0]);i++) {
        copy(mode,dm,n);put(mode+positions[i],0);struct pd_config c;T(!pd_parse_devmode(mode,n,0,&c));result.scenarios++;
    }
    for(unsigned i=0;i<2;i++) {
        copy(mode,dm,n);mode[86]=mode[87]=i?255:0;struct pd_config c;T(pd_parse_devmode(mode,n,0,&c)&&c.copies==(i?-1:0));
        reset_fake(&a);buffers();void *d=enable(mode,NULL,0,NULL,0,0);T(d);T(pd_dispose(d));empty(&a);result.scenarios++;
    }
    reset_fake(&a);buffers();T(!DrvEnablePDEV(dm,port,0,NULL,sizeof(struct pd_gdiinfo),(struct pd_gdiinfo *)(caps_store+16),sizeof(struct pd_devinfo),(struct pd_devinfo *)(caps_store+16),NULL,NULL,(void *)(uintptr_t)0x1136));T(!a.alloc_calls);result.scenarios++;
    const uint32_t sizes[]={0,1,7,100,279,299,300,304,312,320,333};
    for(unsigned j=0;j<sizeof(sizes)/sizeof(sizes[0]);j++) {
        reset_fake(&a);buffers();void *d=enable(dm,NULL,0,NULL,sizes[j],sizes[j]);T(d);output_guards(sizes[j],sizes[j]);T(pd_dispose(d));empty(&a);result.scenarios++;
    }
}
static void ownership(const unsigned char *dm,uint32_t n) {
    reset_fake(&a);buffers();copy(mode,dm,n);port[0]='A';void *old=enable(mode,port,0,NULL,0,0);T(old);
    T(same(a.memory[1].p,dm,n)&&a.memory[2].p[0]=='A');fill(mode,n,0);port[0]='Z';T(same(a.memory[1].p,dm,n)&&a.memory[2].p[0]=='A');
    reset_fake(&b);uint16_t blank[1]={0};void *next=enable(dm,blank,0,NULL,0,0);T(next);
    T(DrvResetPDEV(old,old));b.fail_alloc=b.alloc_calls+1;T(!DrvResetPDEV(old,next));b.fail_alloc=0;T(DrvResetPDEV(old,next));
    uint32_t cloned=0;for(unsigned i=0;i<16;i++)if(b.memory[i].raw&&b.memory[i].n==4&&b.memory[i].p[0]=='A')cloned=1;T(cloned);
    T(pd_dispose(old));empty(&a);DrvCompletePDEV(next,(void *)(uintptr_t)0x5678);T(DrvEnableSurface(next));T(pd_dispose(next));empty(&b);port[0]='p';result.scenarios+=4;
}
void td_run(const unsigned char *fixture,uint32_t bytes,struct td_result *out) {
    zero(&result,sizeof(result));zero(&a,sizeof(a));zero(&b,sizeof(b));port[0]='p';port[1]=0;
    T(bytes>=12&&same(fixture,"PDDI01\0\0",8));uint32_t count=word(fixture+8),offset=12;T(count==160);
    const unsigned char *first=NULL;uint32_t first_n=0;
    for(uint32_t index=0;index<count;index++) {
        T(bytes-offset>=12);uint32_t actual=word(fixture+offset),flags=word(fixture+offset+4),n=word(fixture+offset+8);offset+=12;
        T(actual==index&&n<=sizeof(mode)&&bytes-offset>=n+604);const unsigned char *dm=fixture+offset;offset+=n;
        oracle_case(dm,flags,fixture+offset,fixture+offset+304);offset+=604;if(!index){first=dm;first_n=n;}
    }
    T(offset==bytes);failures(first);boundaries(first,first_n);ownership(first,first_n);
    struct pd_enable_data table;T(!DrvEnableDriver(0,sizeof(table)-1,&table));T(DrvEnableDriver(0,sizeof(table),&table));T(table.c==6&&table.iDriverVersion==0x30000);
    const uint32_t indices[]={0,2,1,7,3,4};for(unsigned i=0;i<6;i++)T(table.pdrvfn[i].iFunc==indices[i]);
    T(table.pdrvfn[0].pfn.enable_pdev==DrvEnablePDEV&&table.pdrvfn[4].pfn.enable_surface==DrvEnableSurface);
    for(uint32_t size=0;size<8;size++) {uint32_t value=0x55555555,needed=0;T(DrvQueryDriverInfo(1,&value,size,&needed)==(size>=4));T(needed==4&&value==(size>=4?1:0x55555555));}
    uint32_t value=7;T(!DrvQueryDriverInfo(9,&value,4,&value)&&value==7);DrvDisableDriver();empty(&a);empty(&b);*out=result;
}
