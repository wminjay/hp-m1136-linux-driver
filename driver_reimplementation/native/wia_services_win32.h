/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WIA_SERVICES_WIN32_H
#define M1136_WIA_SERVICES_WIN32_H
#include "wia_properties.h"
#if defined(WA_TEST_API)
#define WA_IMPORT
#define WA_CALL
#elif defined(_WIN32) && (defined(_M_IX86) || defined(_M_X64))
#define WA_IMPORT __declspec(dllimport)
#if defined(_M_IX86)
#define WA_CALL __stdcall
#else
#define WA_CALL
#endif
#else
#error "Windows x86/x64 or synthetic WIA service tests required"
#endif
/* PROPVARIANT layout for I4, BSTR, CLSID and counted arrays. The largest
 * counted-array member preserves size/alignment; unused bytes stay initialized.
 */
struct wa_variant {
    uint16_t type,reserved[3];
    union {int32_t integer;uint64_t wide;uint16_t *string;struct wa_guid *guid;struct {uint32_t count;void *data;} array;} value;
};
WA_IMPORT int32_t WA_CALL wiasGetItemType(void *,int32_t *);
WA_IMPORT int32_t WA_CALL wiasReadPropGuid(void *,uint32_t,struct wa_guid *,struct wa_property_context *,int32_t);
WA_IMPORT int32_t WA_CALL wiasReadPropLong(void *,uint32_t,int32_t *,struct wa_property_context *,int32_t);
WA_IMPORT int32_t WA_CALL wiasCreatePropContext(uint32_t,const struct wa_propspec *,uint32_t,const uint32_t *,struct wa_property_context *);
WA_IMPORT int32_t WA_CALL wiasFreePropContext(struct wa_property_context *);
WA_IMPORT int32_t WA_CALL wiasGetChangedValueLong(void *,struct wa_property_context *,int32_t,uint32_t,struct wa_changed *);
WA_IMPORT int32_t WA_CALL wiasWritePropLong(void *,uint32_t,int32_t);
WA_IMPORT int32_t WA_CALL wiasWriteMultiple(void *,uint32_t,const struct wa_propspec *,const struct wa_variant *);
WA_IMPORT int32_t WA_CALL wiasSetPropChanged(uint32_t,struct wa_property_context *,int32_t);
WA_IMPORT int32_t WA_CALL wiasSetValidListLong(void *,uint32_t,uint32_t,int32_t,const int32_t *);
WA_IMPORT int32_t WA_CALL wiasUpdateValidFormat(void *,struct wa_property_context *,void *);
WA_IMPORT int32_t WA_CALL wiasUpdateScanRect(void *,struct wa_property_context *,int32_t,int32_t);
WA_IMPORT int32_t WA_CALL wiasReadPropStr(void *,uint32_t,uint16_t **,struct wa_property_context *,int32_t);
WA_IMPORT int32_t WA_CALL wiasWritePropStr(void *,uint32_t,const uint16_t *);
WA_IMPORT uint16_t *WA_CALL SysAllocString(const uint16_t *);
WA_IMPORT void WA_CALL SysFreeString(uint16_t *);
WA_IMPORT int32_t WA_CALL wiasValidateItemProperties(void *,uint32_t,const struct wa_propspec *);
/* Reusable property method helper, not a registered WIA COM server. */
int32_t WA_CALL M1136WiaValidate(struct wa_state *,void *,void *,int32_t,uint32_t,const struct wa_propspec *,int32_t *);
#endif
