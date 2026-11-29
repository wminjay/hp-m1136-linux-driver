/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_IMAGE_FILTER_COM_H
#define M1136_IMAGE_FILTER_COM_H
#include "image_filter_win32.h"
#define IFC_POINTER ((int32_t)0x80004003u)
#define IFC_NOINTERFACE ((int32_t)0x80004002u)
#define IFC_NOTIMPL ((int32_t)0x80004001u)
#define IFC_NOCLASS ((int32_t)0x80040111u)
#define IFC_NOAGGREGATION ((int32_t)0x80040110u)
#define IFC_SKIP_ITEM ((int32_t)0x00210009)
struct ifc_guid {uint32_t a;uint16_t b,c;unsigned char d[8];};
struct ifc_unknown {const struct ifc_unknown_vtable *vt;};
struct ifc_unknown_vtable {
    int32_t (IMF_CALL *query)(void *,const struct ifc_guid *,void **);
    uint32_t (IMF_CALL *add_ref)(void *);
    uint32_t (IMF_CALL *release)(void *);
};
struct ifc_params {int32_t message,percent;uint64_t transferred;int32_t error;};
struct ifc_callback {const struct ifc_callback_vtable *vt;};
struct ifc_callback_vtable {
    struct ifc_unknown_vtable unknown;
    int32_t (IMF_CALL *message)(void *,int32_t,struct ifc_params *);
    int32_t (IMF_CALL *next)(void *,int32_t,const uint16_t *,const uint16_t *,struct imf_stream **);
};
struct ifc_rect {int32_t left,top,right,bottom;};
struct ifc_filter {const struct ifc_filter_vtable *vt;};
struct ifc_filter_vtable {
    struct ifc_unknown_vtable unknown;
    int32_t (IMF_CALL *initialize)(void *,void *,struct ifc_callback *);
    int32_t (IMF_CALL *set_callback)(void *,struct ifc_callback *);
    int32_t (IMF_CALL *preview)(void *,int32_t,void *,struct ifc_rect,struct imf_stream *);
    int32_t (IMF_CALL *apply)(void *,void *);
};
struct ifc_factory {const struct ifc_factory_vtable *vt;const struct ifc_services *services;};
struct ifc_factory_vtable {
    struct ifc_unknown_vtable unknown;
    int32_t (IMF_CALL *create)(void *,void *,const struct ifc_guid *,void **);
    int32_t (IMF_CALL *lock)(void *,int32_t);
};
struct ifc_variant {
    uint16_t type,reserved[3];
    union {int32_t integer;double real;void *pointer;struct {uint32_t count;void *data;} vector;} value;
};
struct ifc_hold {void *property,*unknown;struct ifc_variant value;uint32_t blocked;};
struct ifc_job {
    struct imf_state engine;struct imf_stream *temporary_input,*temporary_output;
    void *buffer;uint64_t written;uint32_t blocked,output_uncertain;
    struct imf_stream *input,*output;uint32_t busy,input_temporary_owned,output_temporary_owned;
};
/* All successful interface outputs carry one owned reference. On a failure
 * with nonnull output, ownership is unresolved: the caller retains and blocks.
 * Allocator release failure likewise preserves the allocation. Backends and
 * method calls are serialized/non-reentrant; AddRef/Release are atomic.
 */
struct ifc_services {
    void *context;uint32_t max_bytes;
    void *(*allocate)(void *,uint32_t);
    int (*deallocate)(void *,void *);
    int32_t (*new_stream)(void *,struct imf_stream **);
    int32_t (*category)(void *,void *,struct ifc_guid *);
    int32_t (*find)(void *,void *,const uint16_t *,void **);
    int32_t (*read_long)(void *,struct ifc_hold *,void *,uint32_t,int32_t *);
    int32_t (*read_guid)(void *,struct ifc_hold *,void *,uint32_t,struct ifc_guid *);
    int32_t (*read_string)(void *,struct ifc_hold *,void *,uint32_t,uint16_t **);
    void (*free_string)(void *,uint16_t *);
    int32_t (*apply)(void *,void *);
    int32_t (*filter)(void *,struct ifc_job *,const struct imf_request *,const struct ifc_guid *,struct imf_stream *,struct imf_stream *);
    /* Optional preview driver: prepares RAW before requesting application output. */
    int32_t (*preview)(void *,struct ifc_job *,const struct imf_request *,const struct ifc_guid *,struct imf_stream *,struct ifc_callback *,const uint16_t *,const uint16_t *);
    uint32_t scan_formats;
};
extern const struct ifc_guid ifc_clsid,ifc_scan_clsid,ifc_iid_unknown,ifc_iid_factory,ifc_iid_filter,ifc_iid_callback,ifc_iid_stream,ifc_iid_properties;
extern const struct ifc_guid ifc_category_file,ifc_category_folder,ifc_category_root,ifc_format_raw,ifc_format_bmp;
void ifc_factory_initialize(struct ifc_factory *,const struct ifc_services *);
int32_t ifc_get_class_object(struct ifc_factory *,const struct ifc_guid *,const struct ifc_guid *,void **);
int32_t ifc_can_unload(void);
/* A blocked processing job must remain resident with its enclosing COM object. */
_Static_assert(sizeof(struct ifc_guid)==16 && sizeof(struct ifc_params)==24 && offsetof(struct ifc_params,transferred)==8,"Filter fixed ABI");
_Static_assert(sizeof(struct ifc_rect)==16 && sizeof(struct ifc_variant)==(sizeof(void *)==4?16:24),"Filter property/RECT ABI");
_Static_assert(sizeof(struct ifc_filter_vtable)==7*sizeof(void *) && offsetof(struct ifc_filter_vtable,preview)==5*sizeof(void *),"IWiaImageFilter ABI");
_Static_assert(sizeof(struct ifc_callback_vtable)==5*sizeof(void *) && offsetof(struct ifc_callback_vtable,next)==4*sizeof(void *),"Application callback ABI");
#endif
