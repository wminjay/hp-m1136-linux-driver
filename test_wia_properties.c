/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic WIA service only. */
#include "wia_services_win32.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define FAILED_HR ((int32_t)0x80004005u)
enum { ITEM,GUID,LONG,CREATE,FREE,CHANGED,WRITE,PAIR,MARK,LIST,FORMAT,RECT,STRING,STRING_WRITE,VALIDATE,LAYOUT };
struct record {unsigned kind;uint32_t id;int32_t a,b;};
static struct {
    struct wa_guid category,format;int32_t item_type,select,select_hr,dpi,y_dpi,width,height,intent,type,depth;
    int32_t intent_changed,type_changed,depth_changed,components,bits,old_type;
    int32_t x_extent,y_extent,rotation,row_bytes,datatype_list[3],datatype_nominal,depth_list[3],depth_nominal;
    uint32_t depth_count;
    unsigned steps,fail_at,alloc_fail,dirty_create,null_string,live_pc,pc_created,pc_freed,live_string,strings_created,strings_freed;
    struct record records[96];unsigned records_count;
    uint16_t extension[16],written_extension[16];uint32_t *retained_ids;int32_t *retained_flags;
} f;
static unsigned requests;
static struct wa_propspec specification={1,{.id=0x1802}};
static int32_t step(unsigned kind,uint32_t id,int32_t a,int32_t b) {
    assert(f.records_count<96);f.records[f.records_count++]=(struct record){kind,id,a,b};
    f.steps++;return f.steps==f.fail_at?FAILED_HR:0;
}
static void check_item(void *item) {assert(item==(void *)10);}
static void check_pc(struct wa_property_context *pc) {assert(pc && pc->count==5 && pc->ids && pc->changed && f.live_pc==1);}
static void string_value(uint16_t *out,const char *s) {unsigned i=0;for(;s[i];i++)out[i]=(unsigned char)s[i];out[i]=0;}
static uint16_t *duplicate(const uint16_t *s) {unsigned n=0;while(s[n])n++;uint16_t *p=malloc((n+1)*2);assert(p);memcpy(p,s,(n+1)*2);f.live_string++;f.strings_created++;return p;}
static void initialize(const struct wa_guid *category) {
    assert(!f.live_pc && !f.live_string);memset(&f,0,sizeof(f));f.category=*category;f.format=wa_format_raw;
    f.dpi=150;f.y_dpi=600;f.width=8500;f.height=11690;f.type=2;f.depth=8;f.select=1;f.x_extent=637;f.y_extent=876;
    string_value(f.extension,"RAW");
}
int32_t wiasGetItemType(void *item,int32_t *v) {check_item(item);int32_t hr=step(ITEM,0,0,0);if(!hr)*v=f.item_type;return hr;}
int32_t wiasReadPropGuid(void *item,uint32_t id,struct wa_guid *v,struct wa_property_context *pc,int32_t required) {
    check_item(item);assert(!pc && required==1 && (id==0x101d || id==0x100a));int32_t hr=step(GUID,id,0,0);if(!hr)*v=id==0x101d?f.category:f.format;return hr;
}
int32_t wiasReadPropLong(void *item,uint32_t id,int32_t *v,struct wa_property_context *pc,int32_t required) {
    check_item(item);assert(!pc && required==(id==0xc10?0:1));int32_t hr=step(LONG,id,required,0);if(hr)return hr;
    if(id==0x1815)*v=f.width;else if(id==0x1816)*v=f.height;else if(id==0x1803)*v=f.dpi;
    else if(id==0x1807)*v=f.x_extent;else if(id==0x1808)*v=f.y_extent;else if(id==0x180d)*v=f.rotation;
    else {assert(id==0xc10);*v=f.select;return f.select_hr;}return 0;
}
int32_t wiasCreatePropContext(uint32_t n,const struct wa_propspec *spec,uint32_t extra,const uint32_t *ids,struct wa_property_context *pc) {
    assert(n==1 && spec==&specification && !extra && !ids && !pc->count && !pc->ids && !pc->changed && !f.live_pc);
    int32_t hr=step(CREATE,0,0,0);if(hr && !f.dirty_create)return hr;
    pc->count=5;pc->ids=malloc(20);pc->changed=calloc(5,4);assert(pc->ids && pc->changed);
    const uint32_t fields[5]={0x1802,0x1007,0x1008,0x1803,0x1804};memcpy(pc->ids,fields,20);
    f.retained_ids=pc->ids;f.retained_flags=pc->changed;f.live_pc++;f.pc_created++;return hr;
}
int32_t wiasFreePropContext(struct wa_property_context *pc) {
    check_pc(pc);int32_t hr=step(FREE,0,0,0);if(hr)return hr;
    free(pc->ids);free(pc->changed);memset(pc,0,sizeof(*pc));f.live_pc--;f.pc_freed++;f.retained_ids=NULL;f.retained_flags=NULL;return 0;
}
int32_t wiasGetChangedValueLong(void *item,struct wa_property_context *pc,int32_t skip,uint32_t id,struct wa_changed *v) {
    check_item(item);check_pc(pc);
    assert(skip==(id==0x1802?0:wa_guid_equal(&f.category,&wa_category_flatbed)?1:id==0x1008?f.type_changed:0));
    int32_t hr=step(CHANGED,id,skip,0);if(hr)return hr;
    v->type=3;
    if(id==0x1802) {v->changed=f.intent_changed;v->current.integer=f.intent;}
    else if(id==0x1007) {v->changed=f.type_changed;v->current.integer=f.type;v->old.integer=f.old_type;}
    else {assert(id==0x1008);v->changed=f.depth_changed;v->current.integer=f.depth;}
    return 0;
}
int32_t wiasWritePropLong(void *item,uint32_t id,int32_t value) {
    check_item(item);int32_t hr=step(WRITE,id,value,0);if(hr)return hr;
    if(id==0x1007)f.type=value;else if(id==0x1008)f.depth=value;
    else if(id==0x1803)f.dpi=value;else {assert(id==0x1804);f.y_dpi=value;}
    return 0;
}
int32_t wiasWriteMultiple(void *item,uint32_t n,const struct wa_propspec *spec,const struct wa_variant *v) {
    check_item(item);
    if(n==8) {
        const uint32_t ids[]={0x1007,0x1008,0x100d,0x100e,0x1011,0x1014,0x1020,0x101b};
        for(unsigned i=0;i<n;i++) {
            assert(spec[i].kind==1 && spec[i].value.id==ids[i] && !v[i].reserved[0] && !v[i].reserved[1] && !v[i].reserved[2]);
            assert(v[i].type==(i<6?3:i==6?0x1011:8));
        }
        int32_t channels=v[2].value.integer,bits=v[3].value.integer;
        assert(!v[5].value.integer && (channels==1 || channels==3) && bits*channels==v[1].value.integer && v[6].value.array.count==(uint32_t)channels);
        for(int32_t i=0;i<channels;i++)assert(((unsigned char *)v[6].value.array.data)[i]==bits);
        const uint16_t *suffix=v[7].value.string;
        assert(suffix && (!*suffix || (*suffix=='B' && suffix[1]=='M' && suffix[2]=='P' && !suffix[3])));
        int32_t hr=step(LAYOUT,0,v[0].value.integer,v[1].value.integer);
        if(!hr) {
            f.type=v[0].value.integer;f.depth=v[1].value.integer;f.components=channels;f.bits=bits;
            f.row_bytes=v[4].value.integer;string_value(f.written_extension,*suffix?"BMP":"");
        }
        return hr;
    }
    assert(n==2 && spec[0].kind==1 && spec[1].kind==1 && spec[0].value.id==0x100d && spec[1].value.id==0x100e);
    for(unsigned i=0;i<2;i++) {
        assert(v[i].type==3 && !v[i].reserved[0] && !v[i].reserved[1] && !v[i].reserved[2]);
        const unsigned char *bytes=(const void *)&v[i].value;for(size_t j=4;j<sizeof(v[i].value);j++)assert(!bytes[j]);
    }
    int32_t hr=step(PAIR,0,v[0].value.integer,v[1].value.integer);if(!hr) {f.components=v[0].value.integer;f.bits=v[1].value.integer;}return hr;
}
int32_t wiasSetPropChanged(uint32_t id,struct wa_property_context *pc,int32_t changed) {check_pc(pc);assert(changed==1 && (id==0x1803 || id==0x1804));return step(MARK,id,changed,0);}
int32_t wiasSetValidListLong(void *item,uint32_t id,uint32_t n,int32_t nominal,const int32_t *values) {
    check_item(item);
    if(id==0x1007) {
        assert(n==3);int32_t hr=step(LIST,id,nominal,0);
        if(!hr) {memcpy(f.datatype_list,values,sizeof(f.datatype_list));f.datatype_nominal=nominal;}
        return hr;
    }
    if(id==0x1008) {
        assert(n && n<=3);int32_t hr=step(LIST,id,nominal,0);
        if(!hr) {memcpy(f.depth_list,values,n*sizeof(*values));f.depth_nominal=nominal;f.depth_count=n;}
        return hr;
    }
    const int32_t expected[]={75,100,150,200,300,600,1200};assert(n==7 && !memcmp(values,expected,sizeof(expected)) && (id==0x1803 || id==0x1804));return step(LIST,id,nominal,0);
}
int32_t wiasUpdateValidFormat(void *item,struct wa_property_context *pc,void *driver) {check_item(item);check_pc(pc);assert(driver==(void *)20);return step(FORMAT,0,0,0);}
int32_t wiasUpdateScanRect(void *item,struct wa_property_context *pc,int32_t width,int32_t height) {check_item(item);check_pc(pc);assert(width==f.width && height==f.height);return step(RECT,0,width,height);}
int32_t wiasReadPropStr(void *item,uint32_t id,uint16_t **v,struct wa_property_context *pc,int32_t required) {
    check_item(item);assert(id==0x101b && !pc && required==1 && !*v);int32_t hr=step(STRING,id,0,0);if(!hr && !f.null_string)*v=duplicate(f.extension);return hr;
}
int32_t wiasWritePropStr(void *item,uint32_t id,const uint16_t *v) {check_item(item);assert(id==0x101b && v);int32_t hr=step(STRING_WRITE,id,0,0);if(!hr)memcpy(f.written_extension,v,8);return hr;}
uint16_t *SysAllocString(const uint16_t *s) {return f.alloc_fail?NULL:duplicate(s);}
void SysFreeString(uint16_t *s) {if(s) {assert(f.live_string);free(s);f.live_string--;f.strings_freed++;}}
int32_t wiasValidateItemProperties(void *item,uint32_t n,const struct wa_propspec *spec) {check_item(item);assert(n==1 && spec==&specification);return step(VALIDATE,0,0,0);}
static int32_t run(struct wa_state *s) {
    int32_t error=0x13579bdf;requests++;int32_t hr=M1136WiaValidate(s,(void *)20,(void *)10,0x1234,1,&specification,&error);
    assert(error==0x13579bdf && !f.live_string);if(!s->blocked)assert(!f.live_pc && f.pc_created==f.pc_freed);return hr;
}
static unsigned find(unsigned kind,uint32_t id) {unsigned result=0;for(unsigned i=0;i<f.records_count;i++)if(f.records[i].kind==kind && (!id || f.records[i].id==id))result++;return result;}
static void discard_known_fixture_resources(void) {if(f.live_pc) {free(f.retained_ids);free(f.retained_flags);f.retained_ids=NULL;f.retained_flags=NULL;f.live_pc=0;}}
int main(void) {
    unsigned groups=0;struct wa_state s={0};int32_t error=123;
    initialize(&wa_category_flatbed);
    assert(M1136WiaValidate(NULL,(void *)20,(void *)10,0,1,&specification,&error)==WA_INVALIDARG);
    assert(M1136WiaValidate(&s,NULL,NULL,0,1,&specification,&error)==WA_INVALIDARG);
    assert(M1136WiaValidate(&s,NULL,(void *)10,0,0,&specification,&error)==WA_INVALIDARG);
    assert(M1136WiaValidate(&s,NULL,(void *)10,0,1,NULL,&error)==WA_INVALIDARG);
    assert(M1136WiaValidate(&s,NULL,(void *)10,0,1,&specification,NULL)==WA_INVALIDARG && !f.steps && error==123);groups++;
    initialize(&wa_category_flatbed);f.item_type=8|2;s.feeder=1;assert(run(&s)==0 && f.steps==2 && f.records[0].kind==ITEM && f.records[1].kind==VALIDATE && s.feeder==1);groups++;
    for(unsigned category=0;category<2;category++) {
        initialize(category?&wa_category_auto:&wa_category_flatbed);memset(&s,0,sizeof(s));s.feeder=1;assert(run(&s)==0 && !s.feeder && find(LIST,0)==(category?2u:4u) && find(FORMAT,0)==1 && find(RECT,0)==1);
        for(unsigned i=0;i<f.records_count;i++)if(f.records[i].kind==LIST && (f.records[i].id==0x1803 || f.records[i].id==0x1804))assert(f.records[i].a==150);
    }
    groups++;
    for(unsigned changed=0;changed<2;changed++)for(unsigned mask=0;mask<16;mask++) {
        initialize(&wa_category_auto);memset(&s,0,sizeof(s));f.intent_changed=(int32_t)changed;f.intent=(int32_t)(0x400|mask);
        int valid=!changed || mask==0 || mask==1 || mask==2 || mask==4;assert(run(&s)==(valid?0:WA_INVALIDARG));
        if(changed && (mask==1 || mask==2 || mask==4))assert(f.type==(mask==1?3:mask==2?2:0) && f.depth==(mask==1?24:mask==2?8:1));
        if(!valid)assert(!find(FORMAT,0) && !find(VALIDATE,0));
    }
    groups++;
    const int32_t types[]={-1,0,1,2,3,4,65535};
    for(unsigned type=0;type<7;type++)for(unsigned changed=0;changed<2;changed++)for(unsigned depth=0;depth<2;depth++) {
        initialize(&wa_category_auto);memset(&s,0,sizeof(s));f.type=types[type];f.type_changed=(int32_t)changed;f.depth_changed=(int32_t)depth;f.depth=32;
        int valid=!changed || f.type==0 || f.type==2 || f.type==3;assert(run(&s)==(valid?0:WA_INVALIDARG));
        if(valid && (changed || depth))assert(f.components==(f.type==3?3:1) && f.bits==(f.type==0?1:8));
        if(changed && valid && !depth)assert(f.depth==(f.type==0?1:f.type==2?8:24));
        if(depth)assert(f.depth==32);
    }
    groups++;
    for(unsigned folder=0;folder<2;folder++) {
        initialize(folder?&wa_category_folder:&wa_category_file);memset(&s,0,sizeof(s));s.feeder=1;f.type_changed=1;f.type=3;
        assert(run(&s)==0 && s.feeder==1 && f.pc_created==1 && f.components==3 && f.bits==8 && !find(FORMAT,0) && !find(RECT,0) && !find(STRING,0) && !find(LIST,0));
    }
    groups++;
    const struct wa_guid unknown={0x12345678,1,2,{3}};const char *extensions[]={"RAW","raw","BMP","bmp","","abc"};
    for(unsigned format=0;format<3;format++)for(unsigned ext=0;ext<6;ext++) {
        initialize(&unknown);memset(&s,0,sizeof(s));f.format=format==0?wa_format_raw:format==1?wa_format_bmp:unknown;string_value(f.extension,extensions[ext]);
        assert(run(&s)==0 && !f.pc_created && !find(FORMAT,0));const char *expected=format==0?"RAW":"BMP";
        int rewrite=format<2 && strcmp(extensions[ext],expected);assert(find(STRING_WRITE,0)==(rewrite?1u:0));
        if(rewrite)for(unsigned i=0;i<4;i++)assert(f.written_extension[i]==(unsigned char)expected[i]);
        assert(f.strings_created==f.strings_freed);
    }
    groups++;
    const int32_t selections[]={1,2,32,7};const int32_t resolutions[]={75,100,150,200,300,600,1200,999};
    for(unsigned prior=0;prior<2;prior++)for(unsigned select=0;select<4;select++)for(unsigned dpi=0;dpi<8;dpi++) {
        initialize(&wa_category_feeder);memset(&s,0,sizeof(s));s.feeder=prior;f.select=selections[select];f.dpi=resolutions[dpi];
        unsigned expected=f.select==1 || f.select==32?1:f.select==2?0:prior;assert(run(&s)==0 && s.feeder==expected && f.pc_created==2 && !find(LIST,0));
        int coerce=expected && dpi!=4 && dpi!=7;assert(find(MARK,0)==(coerce?2u:0));if(coerce)assert(f.dpi==300 && f.y_dpi==300);
    }
    groups++;
    for(unsigned prior=0;prior<2;prior++)for(unsigned result=0;result<2;result++) {
        initialize(&wa_category_feeder);memset(&s,0,sizeof(s));s.feeder=prior;f.select_hr=result?FAILED_HR:1;
        assert(run(&s)==0 && s.feeder==(result?prior:0));
    }
    groups++;
    initialize(&wa_category_flatbed);memset(&s,0,sizeof(s));f.intent_changed=1;f.intent=1;f.type_changed=1;string_value(f.extension,"wrong");
    assert(run(&s)==0);unsigned total=f.steps;struct record baseline[96];memcpy(baseline,f.records,sizeof(baseline));
    for(unsigned fail=1;fail<=total;fail++) {
        initialize(&wa_category_flatbed);memset(&s,0,sizeof(s));f.intent_changed=1;f.intent=1;f.type_changed=1;string_value(f.extension,"wrong");f.fail_at=fail;
        struct record r=baseline[fail-1];int ignored=(r.kind==LIST && (r.id==0x1803 || r.id==0x1804)) || (r.kind==LONG && r.id==0x1803);
        assert(run(&s)==(ignored?0:FAILED_HR));
        if(s.blocked) {unsigned before=f.steps;assert(run(&s)==WA_UNEXPECTED && f.steps==before && s.retained.ids==f.retained_ids);discard_known_fixture_resources();}
    }
    groups++;
    initialize(&wa_category_feeder);memset(&s,0,sizeof(s));f.fail_at=3;f.dirty_create=1;
    assert(run(&s)==FAILED_HR && s.blocked && f.live_pc==1 && !f.pc_freed);unsigned before=f.steps;
    assert(run(&s)==WA_UNEXPECTED && f.steps==before);discard_known_fixture_resources();groups++;
    initialize(&wa_category_flatbed);memset(&s,0,sizeof(s));f.alloc_fail=1;string_value(f.extension,"bmp");assert(run(&s)==WA_OUTOFMEMORY && !f.live_pc && f.strings_created==f.strings_freed && !find(VALIDATE,0));
    initialize(&unknown);memset(&s,0,sizeof(s));f.null_string=1;f.format=unknown;assert(run(&s)==0);
    initialize(&wa_category_auto);memset(&s,0,sizeof(s));f.null_string=1;assert(run(&s)==WA_INVALIDARG && !f.live_pc);groups++;
    static const struct {
        int raw,type,depth,type_changed,old_type,depth_changed,intent,rotation;
        int expected_type,expected_depth,channels,row_bytes;
    } pixels[]={
        {1,3,24,0,0,0,0,0, 6,24,3,52},
        {1,7, 8,1,2,0,0,1, 7,24,3,28},
        {1,2,24,1,6,0,0,0, 2, 8,1,20},
        {1,0, 1,0,0,0,0,0, 2, 1,1,4},
        {1,2, 1,0,2,1,0,1, 2, 1,1,4},
        {1,7,24,0,0,0,4,0, 2, 1,1,4},
        {1,2, 8,0,0,0,1,0, 6,24,3,52},
        {1,7,24,0,0,0,2,0, 2, 8,1,20},
        {0,6,24,0,0,0,0,0, 3,24,3,52},
        {0,7,24,0,0,0,0,3, 3,24,3,28},
        {0,2, 1,0,0,0,0,0, 0, 1,1,4},
        {0,2, 8,0,0,0,0,2, 2, 8,1,20},
        {1,3,24,1,2,0,0,0, -1,0,0,0},
        {1,6, 8,1,2,1,0,0, -1,0,0,0},
        {1,2, 4,0,2,1,0,0, -1,0,0,0},
        {0,7,24,1,3,0,0,0, -1,0,0,0},
    };
    for(unsigned i=0;i<sizeof(pixels)/sizeof(*pixels);i++) {
        initialize(&wa_category_flatbed);memset(&s,0,sizeof(s));
        f.format=pixels[i].raw?wa_format_raw:wa_format_bmp;
        f.type=pixels[i].type;f.depth=pixels[i].depth;f.type_changed=pixels[i].type_changed;
        f.old_type=pixels[i].old_type;f.depth_changed=pixels[i].depth_changed;
        f.intent=pixels[i].intent;f.intent_changed=f.intent!=0;f.rotation=pixels[i].rotation;
        f.x_extent=17;f.y_extent=9;string_value(f.written_extension,"unset");
        if(pixels[i].expected_type<0) {
            assert(run(&s)==WA_INVALIDARG && !find(LAYOUT,0) && !find(VALIDATE,0));
            continue;
        }
        const int32_t bmp[]={0,2,3},raw[]={2,6,7};
        assert(run(&s)==0 && f.type==pixels[i].expected_type && f.depth==pixels[i].expected_depth);
        assert(f.components==pixels[i].channels && f.row_bytes==pixels[i].row_bytes);
        assert(!memcmp(f.datatype_list,pixels[i].raw?raw:bmp,sizeof(raw)) && f.datatype_nominal==(pixels[i].raw?6:3));
        const int32_t bmp_depths[]={1,8,24},raw_gray_depths[]={1,8},raw_color_depths[]={24};
        assert(f.depth_count==(!pixels[i].raw?3u:pixels[i].channels==3?1u:2u));
        assert(f.depth_nominal==(!pixels[i].raw || pixels[i].channels==3?24:8));
        assert(!memcmp(f.depth_list,!pixels[i].raw?bmp_depths:pixels[i].channels==3?raw_color_depths:raw_gray_depths,f.depth_count*4));
        assert(f.written_extension[0]==(pixels[i].raw?0:'B'));
    }
    initialize(&wa_category_flatbed);memset(&s,0,sizeof(s));f.format=unknown;
    assert(run(&s)==WA_INVALIDARG && !find(LAYOUT,0));
    initialize(&wa_category_flatbed);f.x_extent=0;
    assert(run(&s)==WA_INVALIDARG && !find(LAYOUT,0));
    initialize(&wa_category_flatbed);f.rotation=4;
    assert(run(&s)==WA_INVALIDARG && !find(LAYOUT,0));
    groups++;
    assert(groups==13 && !f.live_pc && !f.live_string);printf("13 WIA property groups passed; %u requests; synthetic services only\n",requests);return 0;
}
