/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_init.h"
#include "wia_formats.h"
#define WI_MAX 64
const struct wa_guid wi_category_root={0xf193526f,0x59b8,0x4a26,{0x98,0x88,0xe1,0x6e,0x4f,0x97,0xce,0x10}};
const struct wa_guid wi_category_film={0xfcf65be7,0x3ce3,0x4473,{0xaf,0x85,0xf5,0xd3,0x7d,0x21,0xb6,0x8a}};
struct wi_entry {struct wa_guid guids[2];int32_t list[7];unsigned char bytes[3];};
struct wi_work {
    uint32_t count,ids[WI_MAX];const uint16_t *names[WI_MAX];struct wa_propspec specs[WI_MAX];
    struct wa_variant values[WI_MAX];struct wi_info info[WI_MAX];struct wi_entry entries[WI_MAX];
    uint16_t *temporary;
};
_Static_assert(sizeof(struct wi_info)==40 && offsetof(struct wi_info,valid)==8,"WIA_PROPERTY_INFO ABI");
static void zero(void *p,size_t n) {unsigned char *d=p;for(size_t i=0;i<n;i++)d[i]=0;}
static int same(const struct wa_guid *a,const struct wa_guid *b) {const unsigned char *x=(const void *)a,*y=(const void *)b;for(unsigned i=0;i<16;i++)if(x[i]!=y[i])return 0;return 1;}
static int text(const uint16_t *a,const uint16_t *b) {if(!a || !b)return 0;while(*a && *a==*b) {a++;b++;}return *a==*b;}
static int valid(const struct wi_state *s) {
    return s && s->services.allocate && s->services.release && s->services.duplicate && s->services.free_string && s->services.read_long && s->services.item_type && s->services.private_context && s->services.derived_context && s->services.read_guid && s->services.read_string && s->services.uppercase && s->services.names && s->services.values && s->services.attributes;
}
static unsigned entry(struct wi_work *w,uint32_t id,const uint16_t *name,uint16_t type,uint32_t flags) {
    /* Every contract table is bounded below64 and has unique IDs. */
    unsigned n=w->count++;w->ids[n]=id;w->names[n]=name;w->specs[n].kind=1;w->specs[n].value.id=id;w->values[n].type=type;w->info[n].type=type;w->info[n].flags=flags;return n;
}
static void scalar(struct wi_work *w,uint32_t id,const uint16_t *name,int32_t value) {unsigned n=entry(w,id,name,3,9);w->values[n].value.integer=value;}
static void flag(struct wi_work *w,uint32_t id,const uint16_t *name,uint32_t access,int32_t value,int32_t bits) {unsigned n=entry(w,id,name,3,access);w->values[n].value.integer=value;w->info[n].valid.flag.nominal=value;w->info[n].valid.flag.bits=bits;}
static int32_t range(struct wi_work *w,uint32_t id,const uint16_t *name,uint32_t access,int32_t value,int32_t min,int32_t max,int32_t step) {
    if(min>max || value<min || value>max)return WA_INVALIDARG;
    unsigned n=entry(w,id,name,3,access);w->values[n].value.integer=value;w->info[n].valid.range.min=min;w->info[n].valid.range.nominal=value;w->info[n].valid.range.max=max;w->info[n].valid.range.step=step;return 0;
}
static void list(struct wi_work *w,uint32_t id,const uint16_t *name,uint32_t access,int32_t value,const int32_t *values,uint32_t count) {
    unsigned n=entry(w,id,name,3,access);w->values[n].value.integer=value;
    for(uint32_t i=0;i<count;i++)w->entries[n].list[i]=values[i];
    w->info[n].valid.list.count=(int32_t)count;w->info[n].valid.list.nominal=value;w->info[n].valid.list.values=w->entries[n].list;
}
static void guid(struct wi_work *w,uint32_t id,const uint16_t *name,const struct wa_guid *value,int is_list) {
    unsigned n=entry(w,id,name,72,is_list?0x23:9);
    w->entries[n].guids[0]=*value;w->values[n].value.guid=w->entries[n].guids;
    if(is_list) {
        w->info[n].valid.guids.count=1;w->info[n].valid.guids.nominal=*value;w->info[n].valid.guids.values=w->entries[n].guids;
    }
}
static void image_format(struct wi_work *w,int flatbed) {
    unsigned n=w->count;
    guid(w,0x100a,u"Format",&wa_format_bmp,1);
    if(flatbed) {
        w->entries[n].guids[1]=wa_format_raw;
        w->info[n].valid.guids.count=2;
    }
}
static int32_t string(struct wi_state *s,uint32_t id,const uint16_t *name,const uint16_t *value) {
    unsigned n=entry(s->pending,id,name,8,9);s->pending->values[n].value.string=s->services.duplicate(s->services.context,value);return s->pending->values[n].value.string?0:WA_OUTOFMEMORY;
}
static int32_t root(struct wi_state *s) {
    struct wi_work *w=s->pending;guid(w,0x101d,u"Item Category",&wi_category_root,0);scalar(w,0xc0e,u"Document Handling Capabilities",2);scalar(w,0xc0f,u"Document Handling Status",3);return string(s,0x402,u"Firmware Version",u"N/A");
}
static int32_t image(struct wi_state *s,void *item,int mode,int module_ready) {
    if(!module_ready)return WA_INVALIDARG;
    struct wt_item_context *ctx=NULL;void *c=s->services.context;int32_t hr=s->services.private_context(c,item,&ctx);
    if(hr<0)return hr;
    if(!ctx)return WA_UNEXPECTED;
    ctx->initialized=0;struct wi_work *w=s->pending;int32_t x=0,y=0,width=637,height=876;int unknown_frame=0;
    if(mode==102) {
        hr=s->services.read_string(c,item,0x1002,&w->temporary);
        if(hr==0 && w->temporary) {
            const uint16_t *names[]={u"Frame1",u"Frame2",u"Frame3",u"Frame4"};const int32_t frames[4][4]={{36,27,222,167},{36,221,222,167},{37,418,222,167},{37,614,221,172}};unsigned i=0;
            for(;i<4;i++)if(text(w->temporary,names[i]))break;
            if(i<4) {x=frames[i][0];y=frames[i][1];width=frames[i][2];height=frames[i][3];}else unknown_frame=1;
        }
        if(w->temporary) {s->services.free_string(c,w->temporary);w->temporary=NULL;}
    }
    int32_t ignored=0;(void)s->services.item_type(c,item,&ignored);
    flag(w,0x1006,u"Access Rights",0x41,1,1);int32_t create=0;
    if(mode==100) {int32_t flags=0;if(s->services.read_long(c,item,0x1005,&flags)==0 && (flags&4))create=1;}
    scalar(w,0xc24,u"Supports Child Item Creation",create);
    scalar(w,0x1815,u"Maximum Horizontal Scan Size",8500);scalar(w,0x1816,u"Maximum Vertical Scan Size",mode==101?14000:11690);
    scalar(w,0x1817,u"Minimum Horizontal Scan Size",1);scalar(w,0x1818,u"Minimum Vertical Scan Size",1);
    const int32_t binary[]={0,1},rotations[]={0,1,2,3},dpi[]={75,100,150,200,300,600,1200},dpi300[]={300};
    if(mode==101) {
        scalar(w,0xc06,u"Sheet Feeder Registration",1);
        flag(w,0xc10,u"Document Handling Select",0x43,32,32);(void)range(w,0xc18,u"Pages",0x13,0,0,0,0);
        const int32_t pages[]={100};list(w,0xc19,u"Page Size",0x23,100,pages,1);scalar(w,0xc1a,u"Page Width",8500);scalar(w,0xc1b,u"Page Height",14000);list(w,0x180c,u"Orientation",0x23,0,rotations,4);
        list(w,0x1803,u"Horizontal Resolution",0x10023,300,dpi300,1);list(w,0x1804,u"Vertical Resolution",0x10023,300,dpi300,1);
        width=2550;height=4200;
    } else {
        if(mode==102 && unknown_frame)scalar(w,0xc20,u"Film Scan Mode",0);
        list(w,0xc1c,u"Preview",0x10023,0,binary,2);list(w,0x1803,u"Horizontal Resolution",0x10023,75,dpi,7);list(w,0x1804,u"Vertical Resolution",0x10023,75,dpi,7);scalar(w,0xc1f,u"Show preview control",0);
    }
    int32_t max_x=mode==101?2550:637,max_y=mode==101?4200:876;
    hr=range(w,0x1805,u"Horizontal Start Position",0x10013,x,0,max_x-1,1);if(hr<0)return hr;
    hr=range(w,0x1806,u"Vertical Start Position",0x10013,y,0,max_y-1,1);if(hr<0)return hr;
    hr=range(w,0x1807,u"Horizontal Extent",0x10013,width,1,max_x-x,1);if(hr<0)return hr;
    hr=range(w,0x1808,u"Vertical Extent",0x10013,height,1,max_y-y,1);if(hr<0)return hr;
    if(mode==101) {const int32_t no_preview[]={0};list(w,0xc1c,u"Preview",0x10023,0,no_preview,1);}
    scalar(w,0xc12,u"Horizontal Optical Resolution",mode==101?300:75);scalar(w,0xc13,u"Vertical Optical Resolution",mode==101?300:75);
    (void)range(w,0x1812,u"DeskewX",0x10013,0,0,width,1);(void)range(w,0x1813,u"DeskewY",0x10013,0,0,height,1);
    flag(w,0x1802,u"Current Intent",0x43,1,0x30007);guid(w,0x101d,u"Item Category",mode==100?&wa_category_flatbed:mode==101?&wa_category_feeder:&wi_category_film,0);
    list(w,0x180d,u"Rotation",0x10023,0,rotations,4);(void)range(w,0x180a,u"Brightness",0x10013,0,-1000,1000,1);(void)range(w,0x180b,u"Contrast",0x10013,0,-1000,1000,1);
    list(w,0x11803,u"My test filter property",0x10023,0,binary,2);scalar(w,0x1014,u"Item Size",0);
    const int32_t types[]={0,2,3},depths[]={1,8,24},zero_list[]={0},media[]={2},channels[]={1,1,3},bits[]={1,8,8};
    list(w,0x1007,u"Data Type",0x23,3,types,3);list(w,0x1008,u"Bits Per Pixel",0x10023,24,depths,3);guid(w,0x1009,u"Preferred Format",&wa_format_bmp,0);image_format(w,mode==100);
    list(w,0x100b,u"Compression",0x23,0,zero_list,1);list(w,0x100c,u"Media Type",0x23,2,media,1);list(w,0x100d,u"Channels Per Pixel",9,3,channels,3);list(w,0x100e,u"Bits Per Channel",9,8,bits,3);
    if(mode==100)scalar(w,0x1011,u"Bytes Per Line",(int32_t)wa_pixel_stride((uint32_t)width,24));
    unsigned n=entry(w,0x1020,u"Raw Bits Per Channel",0x1011,9);for(unsigned i=0;i<3;i++)w->entries[n].bytes[i]=8;w->values[n].value.array.count=3;w->values[n].value.array.data=w->entries[n].bytes;
    list(w,0x1809,u"Photometric Interpretation",0x23,0,zero_list,1);(void)range(w,0x180f,u"Threshold",0x10013,128,0,255,1);scalar(w,0x1016,u"Buffer Size",0x100000);return string(s,0x101b,u"Filename extension",u"BMP");
}
static int32_t file(struct wi_state *s,void *item,int folder) {
    struct wi_work *w=s->pending;void *c=s->services.context;int32_t type=0;int32_t hr=s->services.item_type(c,item,&type);if(hr<0)return hr;
    guid(w,0x101d,u"Item Category",folder?&wa_category_folder:&wa_category_file,0);
    if(type&0x4000) {if(folder)scalar(w,0xc24,u"Supports Child Item Creation",1);return 0;}
    struct wt_item_context *ctx=NULL;hr=s->services.private_context(c,item,&ctx);if(hr<0)return hr;if(!ctx)return WA_UNEXPECTED;
    if(type&0x1000) {flag(w,0x1006,u"Access Rights",0x41,1,1);scalar(w,0x101f,u"Items Stored",(int32_t)ctx->reserved);scalar(w,0xc24,u"Supports Child Item Creation",1);return 0;}
    flag(w,0x1006,u"Access Rights",0x41,129,129);scalar(w,0x1014,u"Item Size",0);guid(w,0x1009,u"Preferred Format",&wf_format_undefined,0);guid(w,0x100a,u"Format",&wf_format_undefined,1);
    const int32_t media[]={2},types[]={0,2,3},depths[]={1,8,24};list(w,0x100c,u"Media Type",0x23,2,media,1);scalar(w,0x1016,u"Buffer Size",0x100000);
    const uint16_t *extension=u"UNDEFINED";
    if(ctx->filename) {uint32_t at=0,last=0;while(ctx->filename[at]) {if(ctx->filename[at]=='.')last=at;at++;}extension=last?ctx->filename+last+1:u"";}
    hr=string(s,0x101b,u"Filename extension",extension);if(hr<0)return hr;
    uint16_t *value=w->values[w->count-1].value.string;uint32_t n=0;while(value[n])n++;s->services.uppercase(c,value,n);
    if(folder)scalar(w,0xc24,u"Supports Child Item Creation",1);
    else {list(w,0x1007,u"Data Type",0x23,3,types,3);list(w,0x1008,u"Bits Per Pixel",0x10023,24,depths,3);}
    return 0;
}
static int clean(struct wi_state *s) {
    struct wi_work *w=s->pending;if(!w)return 0;
    if(s->services.release(s->services.context,w)) {s->blocked=1;return 1;}
    s->pending=NULL;return 0;
}
static void free_values(struct wi_state *s) {
    struct wi_work *w=s->pending;for(uint32_t i=0;i<w->count;i++)if(w->values[i].type==8 && w->values[i].value.string) {s->services.free_string(s->services.context,w->values[i].value.string);w->values[i].value.string=NULL;}
    if(w->temporary) {s->services.free_string(s->services.context,w->temporary);w->temporary=NULL;}
}
int wi_close(struct wi_state *s) {if(!valid(s) || s->blocked)return 1;return clean(s);}
int32_t wi_initialize(struct wi_state *s,void *item,int32_t flags,int32_t *error,int module_ready) {
    (void)flags;int32_t hr=WA_INVALIDARG;
    if(!valid(s) || !item || !error)goto done;
    if(s->blocked) {hr=WA_UNEXPECTED;goto done;}
    int32_t type=0;void *c=s->services.context;hr=s->services.read_long(c,item,0x1005,&type);if(hr<0)goto done;
    int mode=0;struct wa_guid category={0};
    if(type&8)mode=1;
    else {
        if(type&0x4000) {void *derived=NULL;hr=s->services.derived_context(c,item,&derived);if(hr<0)goto done;(void)s->services.read_guid(c,derived,0x101d,&category);}
        else {struct wt_item_context *ctx=NULL;hr=s->services.private_context(c,item,&ctx);if(hr>=0 && ctx)category=ctx->category;}
        if(same(&category,&wa_category_flatbed)) {mode=100;int32_t again=0;hr=s->services.read_long(c,item,0x1005,&again);if(hr<0)goto done;if((again&0x4004)==0x4004) {hr=WA_INVALIDARG;goto done;}}
        else if(same(&category,&wa_category_feeder))mode=101;
        else if(same(&category,&wi_category_film))mode=102;
        else if(same(&category,&wa_category_file) || same(&category,&wa_category_folder))mode=same(&category,&wa_category_folder) && (type&4)?201:200;
        else {hr=0;goto done;}
    }
    if(mode>=100 && mode<200 && !module_ready) {hr=WA_INVALIDARG;goto done;}
    s->pending=s->services.allocate(c,sizeof(*s->pending));if(!s->pending) {hr=WA_OUTOFMEMORY;goto done;}zero(s->pending,sizeof(*s->pending));
    hr=mode==1?root(s):mode>=200?file(s,item,mode==201):image(s,item,mode,module_ready);
    struct wi_work *w=s->pending;
    if(hr>=0)hr=s->services.names(c,item,w->count,w->ids,w->names);
    if(hr>=0)hr=s->services.values(c,item,w->count,w->specs,w->values);
    if(hr>=0)hr=s->services.attributes(c,item,w->count,w->specs,w->info);
    free_values(s);if(clean(s))hr=WA_UNEXPECTED;
done:
    if(hr<0 && error)*error=hr==WA_INVALIDARG?(int32_t)0x8021000bu:(int32_t)0x80210001u;
    return hr;
}
