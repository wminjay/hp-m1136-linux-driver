/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wia_formats.h"
const struct wa_guid wf_format_undefined={0xb96b3ca9,0x0728,0x11d3,{0x9d,0x7b,0,0,0xf8,0x1e,0xf3,0x2e}};
_Static_assert(sizeof(struct wf_info)==20 && offsetof(struct wf_info,tymed)==16,"WIA_FORMAT_INFO ABI");
static int valid(const struct wf_state *s) {return s && s->services.allocate && s->services.release && s->services.item_type;}
static int release_formats(struct wf_state *s) {
    if(s->formats && s->services.release(s->services.context,s->formats)) {s->blocked=1;return 1;}
    s->formats=NULL;s->count=0;return 0;
}
int wf_close(struct wf_state *s) {
    if(!valid(s) || s->blocked)return 1;
    return release_formats(s);
}
int32_t wf_get(struct wf_state *s,void *item,int32_t flags,int32_t *count,void **out,int32_t *error) {
    (void)flags;
    if(!valid(s) || !count || !out || !error)return WA_INVALIDARG;
    if(s->blocked || release_formats(s)) {*count=0;*out=NULL;*error=0;return WA_UNEXPECTED;}
    int32_t type=0;uint32_t n=0;
    int eligible=!item || s->services.item_type(s->services.context,item,&type)>=0;
    if(eligible) {
        /* The original grows its temporary GUID array by ten entries. Failure
         * to append is ignored, followed by a real zero-byte result allocation.
         */
        s->temporary=s->services.allocate(s->services.context,10u*sizeof(struct wa_guid));
        if(s->temporary) {
            s->temporary[0]=!item || (type&1)?wa_format_bmp:wf_format_undefined;n=1;
            if(item && (type&1) && !(type&8) && s->services.category) {
                struct wa_guid category={0};
                if(s->services.category(s->services.context,item,&category)>=0 &&
                   wa_guid_equal(&category,&wa_category_flatbed))s->temporary[n++]=wa_format_raw;
            }
        }
    }
    s->formats=s->services.allocate(s->services.context,n*sizeof(struct wf_info));
    s->count=s->formats?n:0;
    if(s->formats)for(uint32_t i=0;i<n;i++) {s->formats[i].format=s->temporary[i];s->formats[i].tymed=2;}
    if(s->temporary) {
        if(s->services.release(s->services.context,s->temporary)) {s->blocked=1;*count=0;*out=NULL;*error=0;return WA_UNEXPECTED;}
        s->temporary=NULL;
    }
    *count=(int32_t)s->count;*out=s->formats;*error=0;
    return s->formats?0:WA_OUTOFMEMORY;
}
