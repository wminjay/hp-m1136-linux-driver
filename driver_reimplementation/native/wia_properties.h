/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WIA_PROPERTIES_H
#define M1136_WIA_PROPERTIES_H
#include <stddef.h>
#include <stdint.h>
#define WA_INVALIDARG ((int32_t)0x80070057u)
#define WA_OUTOFMEMORY ((int32_t)0x8007000eu)
#define WA_UNEXPECTED ((int32_t)0x8000ffffu)
struct wa_guid {uint32_t a;uint16_t b,c;unsigned char d[8];};
static inline int wa_guid_equal(const struct wa_guid *a,const struct wa_guid *b) {
    const unsigned char *x=(const void *)a,*y=(const void *)b;
    for(unsigned i=0;i<sizeof(*a);i++)if(x[i]!=y[i])return 0;
    return 1;
}
struct wa_propspec {uint32_t kind;union {uint32_t id;const uint16_t *name;} value;};
struct wa_property_context {uint32_t count;uint32_t *ids;int32_t *changed;};
union wa_value {int32_t integer;float real;uint16_t *string;struct wa_guid guid;};
struct wa_changed {int32_t changed,type;union wa_value old,current;};
/* The retained context is used only after an unresolved service allocation or
 * release. Fresh zero-initialized storage, serialized calls, no callback reentry.
 * Never reinitialize a state containing retained/blocked resources.
 */
struct wa_state {uint32_t feeder,blocked;struct wa_property_context retained;int32_t cleanup_error;};
struct wa_pixel_layout {
    int32_t datatype,depth,channels,channel_bits,row_bytes;
};
/* Scanner extents are bounded before calling this with a supported depth. */
static inline uint32_t wa_pixel_stride(uint32_t width,uint32_t depth) {
    return ((width*depth+31)/32)*4;
}
struct wa_services {
    void *context;
    int32_t (*item_type)(void *,void *,int32_t *);
    int32_t (*read_guid)(void *,void *,uint32_t,struct wa_guid *);
    int32_t (*read_long)(void *,void *,uint32_t,int32_t *,int32_t);
    int32_t (*create)(void *,uint32_t,const struct wa_propspec *,struct wa_property_context *);
    int32_t (*release)(void *,struct wa_property_context *);
    int32_t (*get_changed)(void *,void *,struct wa_property_context *,int32_t,uint32_t,struct wa_changed *);
    int32_t (*write_long)(void *,void *,uint32_t,int32_t);
    int32_t (*write_pair)(void *,void *,const uint32_t *,const int32_t *);
    int32_t (*mark)(void *,uint32_t,struct wa_property_context *,int32_t);
    int32_t (*valid_list)(void *,void *,uint32_t,uint32_t,int32_t,const int32_t *);
    int32_t (*update_format)(void *,void *,struct wa_property_context *,void *);
    int32_t (*update_rect)(void *,void *,struct wa_property_context *,int32_t,int32_t);
    int32_t (*read_string)(void *,void *,uint32_t,uint16_t **);
    int32_t (*write_string)(void *,void *,uint32_t,const uint16_t *);
    uint16_t *(*allocate_string)(void *,const uint16_t *);
    void (*release_string)(void *,uint16_t *);
    int32_t (*validate)(void *,void *,uint32_t,const struct wa_propspec *);
    int32_t (*write_layout)(void *,void *,const struct wa_pixel_layout *,int);
};
/* Historical identifier wa_category_auto has the WIA_CATEGORY_FILM GUID. */
extern const struct wa_guid wa_category_flatbed,wa_category_feeder,wa_category_auto,wa_category_file,wa_category_folder,wa_format_bmp,wa_format_raw;
/* Native WIA2 validation policy, reconstructed from both original architectures.
 * flags and device_error are retained for the future COM adapter. The studied
 * method ignores flags and leaves *device_error unchanged even on success.
 * This function is not a COM server, item-tree builder or acquisition provider.
 * Callback outputs must obey normal WIA allocation/BSTR ownership contracts.
 */
int32_t wa_validate(struct wa_state *,const struct wa_services *,void *,void *,int32_t,uint32_t,const struct wa_propspec *,int32_t *);
#endif
