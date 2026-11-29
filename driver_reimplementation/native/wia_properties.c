/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_properties.h"
const struct wa_guid wa_category_flatbed={0xfb607b1f,0x43f3,0x488b,{0x85,0x5b,0xfb,0x70,0x3e,0xc3,0x42,0xa6}};
const struct wa_guid wa_category_feeder={0xfe131934,0xf84c,0x42ad,{0x8d,0xa4,0x61,0x29,0xcd,0xdd,0x72,0x88}};
const struct wa_guid wa_category_auto={0xfcf65be7,0x3ce3,0x4473,{0xaf,0x85,0xf5,0xd3,0x7d,0x21,0xb6,0x8a}};
const struct wa_guid wa_category_file={0xff2b77ca,0xcf84,0x432b,{0xa7,0x35,0x3a,0x13,0x0d,0xde,0x2a,0x88}};
const struct wa_guid wa_category_folder={0xc692a446,0x6f5a,0x481d,{0x85,0xbb,0x92,0xe2,0xe8,0x6f,0xd3,0x0a}};
const struct wa_guid wa_format_bmp={0xb96b3cab,0x0728,0x11d3,{0x9d,0x7b,0x00,0x00,0xf8,0x1e,0xf3,0x2e}};
const struct wa_guid wa_format_raw={0x6f120719,0xf1a8,0x4e07,{0x9a,0xde,0x9b,0x64,0xc6,0x3a,0x3d,0xcc}};
_Static_assert(sizeof(struct wa_guid)==16 && sizeof(struct wa_changed)==40,"WIA fixed public layouts");
static void zero(void *p,size_t n) {unsigned char *d=p;for(size_t i=0;i<n;i++)d[i]=0;}
static int services_valid(const struct wa_services *b) {
    return b && b->item_type && b->read_guid && b->read_long && b->create && b->release && b->get_changed &&
        b->write_long && b->write_pair && b->mark && b->valid_list && b->update_format && b->update_rect &&
        b->read_string && b->write_string && b->allocate_string && b->release_string && b->validate && b->write_layout;
}
static int32_t create(struct wa_state *s,const struct wa_services *b,uint32_t count,const struct wa_propspec *spec,struct wa_property_context *p) {
    zero(p,sizeof(*p));int32_t hr=b->create(b->context,count,spec,p);
    if(hr<0 && (p->count || p->ids || p->changed)) {s->retained=*p;s->blocked=1;s->cleanup_error=hr;}
    return hr;
}
static int32_t release(struct wa_state *s,const struct wa_services *b,struct wa_property_context *p,int32_t primary) {
    int32_t hr=b->release(b->context,p);
    if(hr<0) {s->retained=*p;s->blocked=1;s->cleanup_error=hr;return primary<0?primary:hr;}
    return primary;
}
static int32_t intent_mode(const struct wa_services *b,void *item,struct wa_property_context *pc,int32_t *type,int32_t *bits) {
    struct wa_changed value;zero(&value,sizeof(value));
    int32_t hr=b->get_changed(b->context,item,pc,0,0x1802,&value);
    *type=-1;
    if(hr==0 && value.changed) {
        uint32_t image_type=(uint32_t)value.current.integer&15;
        if(!image_type)return hr;
        if(image_type==1) {*type=3;*bits=24;}
        else if(image_type==2) {*type=2;*bits=8;}
        else if(image_type==4) {*type=0;*bits=1;}
        else return WA_INVALIDARG;
    }
    return hr;
}
static int32_t intent(const struct wa_services *b,void *item,struct wa_property_context *pc) {
    int32_t type,bits=0;
    int32_t hr=intent_mode(b,item,pc,&type,&bits);
    if(hr==0 && type>=0) {
        hr=b->write_long(b->context,item,0x1007,type);
        if(hr==0)hr=b->write_long(b->context,item,0x1008,bits);
    }
    return hr;
}
static int32_t color(const struct wa_services *b,void *item,struct wa_property_context *pc) {
    struct wa_changed type,depth;zero(&type,sizeof(type));zero(&depth,sizeof(depth));
    int32_t hr=b->get_changed(b->context,item,pc,0,0x1007,&type);if(hr<0)return hr;
    hr=b->get_changed(b->context,item,pc,type.changed,0x1008,&depth);if(hr<0)return hr;
    if(type.changed) {
        int32_t bits;
        if(type.current.integer==0)bits=1;
        else if(type.current.integer==2)bits=8;
        else if(type.current.integer==3)bits=24;
        else return WA_INVALIDARG;
        hr=0;if(!depth.changed)hr=b->write_long(b->context,item,0x1008,bits);
    }
    if((!type.changed && !depth.changed) || hr!=0)return hr;
    const uint32_t ids[2]={0x100d,0x100e};
    const int32_t values[2]={type.current.integer==3?3:1,type.current.integer==0?1:8};
    return b->write_pair(b->context,item,ids,values);
}
static int32_t flatbed_pixels(const struct wa_services *b,void *item,struct wa_property_context *pc,int raw) {
    static const int32_t bmp_types[]={0,2,3},raw_types[]={2,6,7};
    static const int32_t bmp_depths[]={1,8,24},raw_gray_depths[]={1,8},raw_color_depths[]={24};
    int32_t mode,mode_bits=0;
    int32_t hr=intent_mode(b,item,pc,&mode,&mode_bits);if(hr<0)return hr;
    struct wa_changed type={0},depth={0};
    /* The previous format's lists do not describe the proposed combination. */
    hr=b->get_changed(b->context,item,pc,1,0x1007,&type);if(hr<0)return hr;
    hr=b->get_changed(b->context,item,pc,1,0x1008,&depth);if(hr<0)return hr;
    int32_t datatype=type.current.integer,bits=depth.current.integer;
    if(mode>=0) {datatype=mode;bits=mode_bits;}
    int explicit_type=type.changed && mode<0,explicit_depth=depth.changed && mode<0;
    if(raw) {
        if(!explicit_type && datatype==3)datatype=6;
        if(!explicit_type && datatype==0) {datatype=2;if(!explicit_depth)bits=1;}
        if(datatype!=2 && datatype!=6 && datatype!=7)return WA_INVALIDARG;
    } else {
        if(!explicit_type && (datatype==6 || datatype==7))datatype=3;
        if(!explicit_type && datatype==2 && bits==1)datatype=0;
        if(datatype!=0 && datatype!=2 && datatype!=3)return WA_INVALIDARG;
    }
    int color_image=datatype==3 || datatype==6 || datatype==7;
    int32_t nominal_depth=color_image?24:datatype==0?1:8;
    if(explicit_type && !explicit_depth && mode<0 && datatype!=type.old.integer)bits=nominal_depth;
    if(bits!=nominal_depth && !(raw && datatype==2 && bits==1)) {
        if(explicit_depth)return WA_INVALIDARG;
        bits=nominal_depth;
    }
    int32_t rotation=0,extent=0;
    hr=b->read_long(b->context,item,0x180d,&rotation,1);if(hr<0)return hr;
    if(rotation<0 || rotation>3)return WA_INVALIDARG;
    hr=b->read_long(b->context,item,rotation&1?0x1808:0x1807,&extent,1);if(hr<0)return hr;
    if(extent<=0 || extent>20000)return WA_INVALIDARG;
    struct wa_pixel_layout layout={datatype,bits,color_image?3:1,color_image?8:bits,
        (int32_t)wa_pixel_stride((uint32_t)extent,(uint32_t)bits)};
    hr=b->valid_list(b->context,item,0x1007,3,raw?6:3,raw?raw_types:bmp_types);
    if(hr<0)return hr;
    hr=b->valid_list(b->context,item,0x1008,raw?(color_image?1:2):3,raw?nominal_depth:24,
        raw?(color_image?raw_color_depths:raw_gray_depths):bmp_depths);
    return hr<0?hr:b->write_layout(b->context,item,&layout,raw);
}
static int32_t extension(const struct wa_services *b,void *item) {
    struct wa_guid format;zero(&format,sizeof(format));
    int32_t hr=b->read_guid(b->context,item,0x100a,&format);if(hr<0)return hr;
    uint16_t *value=NULL;hr=b->read_string(b->context,item,0x101b,&value);if(hr<0)return hr;
    const uint16_t raw[]={'R','A','W',0},bmp[]={'B','M','P',0};const uint16_t *expected=NULL;
    if(wa_guid_equal(&format,&wa_format_raw))expected=raw;
    else if(wa_guid_equal(&format,&wa_format_bmp))expected=bmp;
    if(expected && !value)return WA_INVALIDARG;
    int equal=1;if(expected)for(unsigned i=0;i<4;i++)if(value[i]!=expected[i]) {equal=0;break;}
    b->release_string(b->context,value);
    if(expected && !equal) {
        value=b->allocate_string(b->context,expected);if(!value)return WA_OUTOFMEMORY;
        hr=b->write_string(b->context,item,0x101b,value);b->release_string(b->context,value);
    }
    return hr;
}
int32_t wa_validate(struct wa_state *s,const struct wa_services *b,void *driver,void *item,int32_t flags,
    uint32_t count,const struct wa_propspec *spec,int32_t *device_error) {
    (void)flags;
    if(!s || !services_valid(b) || !item || !count || !spec || !device_error)return WA_INVALIDARG;
    if(s->blocked)return WA_UNEXPECTED;
    int32_t item_type=0;int32_t hr=b->item_type(b->context,item,&item_type);if(hr<0)return hr;
    if((uint32_t)item_type&8)return b->validate(b->context,item,count,spec);
    struct wa_guid category;zero(&category,sizeof(category));
    hr=b->read_guid(b->context,item,0x101d,&category);if(hr<0)return hr;
    int file=wa_guid_equal(&category,&wa_category_file) || wa_guid_equal(&category,&wa_category_folder);
    int scanner=wa_guid_equal(&category,&wa_category_flatbed);
    int flatbed=scanner || wa_guid_equal(&category,&wa_category_auto);
    int feeder=wa_guid_equal(&category,&wa_category_feeder);int32_t width=0,height=0;
    static const int32_t dpi[]={75,100,150,200,300,600,1200};
    if(flatbed) {
        s->feeder=0;hr=b->read_long(b->context,item,0x1815,&width,1);
        if(hr>=0)hr=b->read_long(b->context,item,0x1816,&height,1);
        int32_t current=0;(void)b->read_long(b->context,item,0x1803,&current,1);
        (void)b->valid_list(b->context,item,0x1803,7,current,dpi);
        (void)b->valid_list(b->context,item,0x1804,7,current,dpi);
        if(hr<0)return hr;
    } else if(feeder) {
        struct wa_property_context pc;hr=create(s,b,count,spec,&pc);if(hr<0)return hr;
        int32_t select=0;hr=b->read_long(b->context,item,0xc10,&select,0);
        if(hr==1)select=2;
        if(hr>=0) {if(select==1 || select==32)s->feeder=1;else if(select==2)s->feeder=0;}
        if(s->feeder) {
            int32_t current=0;(void)b->read_long(b->context,item,0x1803,&current,1);int supported=0;
            for(unsigned i=0;i<7;i++)if(current==dpi[i])supported=1;
            if(supported && current!=300) {
                (void)b->mark(b->context,0x1803,&pc,1);(void)b->mark(b->context,0x1804,&pc,1);
                (void)b->write_long(b->context,item,0x1803,300);(void)b->write_long(b->context,item,0x1804,300);
            }
        }
        hr=release(s,b,&pc,0);if(hr<0)return hr;
        hr=b->read_long(b->context,item,0x1815,&width,1);if(hr<0)return hr;
        hr=b->read_long(b->context,item,0x1816,&height,1);if(hr<0)return hr;
    }
    if(flatbed || feeder || file) {
        struct wa_property_context pc;hr=create(s,b,count,spec,&pc);if(hr<0)return hr;
        if(!scanner && hr>=0) {hr=intent(b,item,&pc);if(hr>=0)hr=color(b,item,&pc);}
        if(!file && hr>=0) {
            hr=b->update_format(b->context,item,&pc,driver);
            if(hr>=0)hr=b->update_rect(b->context,item,&pc,width,height);
        }
        if(scanner && hr>=0) {
            struct wa_guid format={0};
            hr=b->read_guid(b->context,item,0x100a,&format);
            if(hr>=0) {
                int raw=wa_guid_equal(&format,&wa_format_raw);
                hr=raw || wa_guid_equal(&format,&wa_format_bmp)?flatbed_pixels(b,item,&pc,raw):WA_INVALIDARG;
            }
        }
        hr=release(s,b,&pc,hr);if(hr<0)return hr;
    }
    if(!file && !scanner) {hr=extension(b,item);if(hr<0)return hr;}
    return b->validate(b->context,item,count,spec);
}
