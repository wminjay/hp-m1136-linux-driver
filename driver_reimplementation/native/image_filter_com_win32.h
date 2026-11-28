/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_IMAGE_FILTER_COM_WIN32_H
#define M1136_IMAGE_FILTER_COM_WIN32_H
#include "image_filter_raw.h"
struct ifw_spec {uint32_t kind;union {uint32_t id;const uint16_t *name;} value;};
struct ifw_property_vtable {
    struct ifc_unknown_vtable unknown;
    int32_t (IMF_CALL *read)(void *,uint32_t,const struct ifw_spec *,struct ifc_variant *);
    int32_t (IMF_CALL *write)(void *,uint32_t,const struct ifw_spec *,const struct ifc_variant *,uint32_t);
};
struct ifw_property {const struct ifw_property_vtable *vt;};
struct ifw_item_vtable {
    struct ifc_unknown_vtable unknown;void *unused[3];
    int32_t (IMF_CALL *find)(void *,int32_t,const uint16_t *,void **);
    int32_t (IMF_CALL *category)(void *,struct ifc_guid *);
};
struct ifw_item {const struct ifw_item_vtable *vt;};
IMF_IMPORT int32_t IMF_CALL CreateStreamOnHGlobal(void *,int32_t,struct imf_stream **);
IMF_IMPORT int32_t IMF_CALL PropVariantClear(struct ifc_variant *);
IMF_IMPORT uint16_t *IMF_CALL SysAllocString(const uint16_t *);
IMF_IMPORT void IMF_CALL SysFreeString(uint16_t *);
extern const struct ifc_services ifc_default_services;
int32_t IMF_CALL DllCanUnloadNow(void);
int32_t IMF_CALL DllGetClassObject(const struct ifc_guid *,const struct ifc_guid *,void **);
int32_t IMF_CALL DllRegisterServer(void);
int32_t IMF_CALL DllUnregisterServer(void);
_Static_assert(sizeof(struct ifw_spec)==(sizeof(void *)==4?8:16),"PROPSPEC ABI");
_Static_assert(offsetof(struct ifw_item_vtable,find)==6*sizeof(void *) && offsetof(struct ifw_item_vtable,category)==7*sizeof(void *),"IWiaItem2 prefix ABI");
_Static_assert(offsetof(struct ifw_property_vtable,write)==4*sizeof(void *),"IWiaPropertyStorage prefix ABI");
#endif
