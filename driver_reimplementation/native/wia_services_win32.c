/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_services_win32.h"
_Static_assert(sizeof(struct wa_propspec)==(sizeof(void *)==4?8:16),"PROPSPEC target ABI");
_Static_assert(sizeof(struct wa_property_context)==(sizeof(void *)==4?12:24),"WIA_PROPERTY_CONTEXT target ABI");
_Static_assert(sizeof(struct wa_variant)==(sizeof(void *)==4?16:24) && offsetof(struct wa_variant,value)==8,"PROPVARIANT target ABI");
_Static_assert(offsetof(struct wa_changed,current)==24,"WIAS_CHANGED_VALUE_INFO current union");
static int32_t item_type(void *c,void *item,int32_t *v) {(void)c;return wiasGetItemType(item,v);}
static int32_t read_guid(void *c,void *item,uint32_t id,struct wa_guid *v) {(void)c;return wiasReadPropGuid(item,id,v,NULL,1);}
static int32_t read_long(void *c,void *item,uint32_t id,int32_t *v,int32_t required) {(void)c;return wiasReadPropLong(item,id,v,NULL,required);}
static int32_t create(void *c,uint32_t n,const struct wa_propspec *spec,struct wa_property_context *pc) {(void)c;return wiasCreatePropContext(n,spec,0,NULL,pc);}
static int32_t release(void *c,struct wa_property_context *pc) {(void)c;return wiasFreePropContext(pc);}
static int32_t get_changed(void *c,void *item,struct wa_property_context *pc,int32_t skip,uint32_t id,struct wa_changed *v) {(void)c;return wiasGetChangedValueLong(item,pc,skip,id,v);}
static int32_t write_long(void *c,void *item,uint32_t id,int32_t v) {(void)c;return wiasWritePropLong(item,id,v);}
static int32_t write_pair(void *c,void *item,const uint32_t *ids,const int32_t *values) {
    (void)c;struct wa_propspec specs[2];struct wa_variant variants[2];
    unsigned char *p=(void *)specs;for(size_t i=0;i<sizeof(specs);i++)p[i]=0;
    p=(void *)variants;for(size_t i=0;i<sizeof(variants);i++)p[i]=0;
    for(unsigned i=0;i<2;i++) {specs[i].kind=1;specs[i].value.id=ids[i];variants[i].type=3;variants[i].value.integer=values[i];}
    return wiasWriteMultiple(item,2,specs,variants);
}
static int32_t mark(void *c,uint32_t id,struct wa_property_context *pc,int32_t value) {(void)c;return wiasSetPropChanged(id,pc,value);}
static int32_t valid_list(void *c,void *item,uint32_t id,uint32_t count,int32_t nominal,const int32_t *values) {(void)c;return wiasSetValidListLong(item,id,count,nominal,values);}
static int32_t update_format(void *c,void *item,struct wa_property_context *pc,void *driver) {(void)c;return wiasUpdateValidFormat(item,pc,driver);}
static int32_t update_rect(void *c,void *item,struct wa_property_context *pc,int32_t width,int32_t height) {(void)c;return wiasUpdateScanRect(item,pc,width,height);}
static int32_t read_string(void *c,void *item,uint32_t id,uint16_t **v) {(void)c;return wiasReadPropStr(item,id,v,NULL,1);}
static int32_t write_string(void *c,void *item,uint32_t id,const uint16_t *v) {(void)c;return wiasWritePropStr(item,id,v);}
static uint16_t *allocate_string(void *c,const uint16_t *v) {(void)c;return SysAllocString(v);}
static void release_string(void *c,uint16_t *v) {(void)c;SysFreeString(v);}
static int32_t validate(void *c,void *item,uint32_t n,const struct wa_propspec *spec) {(void)c;return wiasValidateItemProperties(item,n,spec);}
int32_t WA_CALL M1136WiaValidate(struct wa_state *s,void *driver,void *item,int32_t flags,uint32_t count,const struct wa_propspec *spec,int32_t *error) {
    static const struct wa_services services={NULL,item_type,read_guid,read_long,create,release,get_changed,write_long,write_pair,
        mark,valid_list,update_format,update_rect,read_string,write_string,allocate_string,release_string,validate};
    return wa_validate(s,&services,driver,item,flags,count,spec,error);
}
