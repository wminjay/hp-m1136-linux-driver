/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_IMAGE_FILTER_WIN32_H
#define M1136_IMAGE_FILTER_WIN32_H
#include "image_filter.h"
#if defined(IMF_TEST_API)
#define IMF_CALL
#define IMF_IMPORT
#elif defined(_WIN32) && (defined(_M_IX86) || defined(_M_X64))
#define IMF_CALL __stdcall
#define IMF_IMPORT __declspec(dllimport)
#else
#error "Windows x86/x64 or synthetic API tests required"
#endif
struct imf_stream;
struct imf_stream_vtable {
    int32_t (IMF_CALL *query)(struct imf_stream *,const void *,void **);
    uint32_t (IMF_CALL *add_ref)(struct imf_stream *);
    uint32_t (IMF_CALL *release)(struct imf_stream *);
    int32_t (IMF_CALL *read)(struct imf_stream *,void *,uint32_t,uint32_t *);
    int32_t (IMF_CALL *write)(struct imf_stream *,const void *,uint32_t,uint32_t *);
    int32_t (IMF_CALL *seek)(struct imf_stream *,int64_t,uint32_t,uint64_t *);
    int32_t (IMF_CALL *set_size)(struct imf_stream *,uint64_t);
    int32_t (IMF_CALL *copy_to)(struct imf_stream *,struct imf_stream *,uint64_t,uint64_t *,uint64_t *);
    int32_t (IMF_CALL *commit)(struct imf_stream *,uint32_t);
    int32_t (IMF_CALL *revert)(struct imf_stream *);
    int32_t (IMF_CALL *lock_region)(struct imf_stream *,uint64_t,uint64_t,uint32_t);
    int32_t (IMF_CALL *unlock_region)(struct imf_stream *,uint64_t,uint64_t,uint32_t);
    int32_t (IMF_CALL *stat)(struct imf_stream *,void *,uint32_t);
    int32_t (IMF_CALL *clone)(struct imf_stream *,struct imf_stream **);
};
struct imf_stream {const struct imf_stream_vtable *vt;};
struct imf_bitmap_data {uint32_t width,height;int32_t stride,pixel_format;void *scan0;uintptr_t reserved;};
struct imf_state {
    struct imf_stream *input,*output;uintptr_t token;void *source,*target,*graphics,*attributes,*codecs,*heap;
    struct imf_bitmap_data bitmap;uint64_t written;
    uint32_t started,source_owned,target_owned,graphics_owned,attributes_owned,locked,busy,blocked,output_uncertain;
};
/* Fresh zeroed state; serialized synchronous calls. The processor takes and
 * releases one reference on each valid stream. On unresolved resource cleanup
 * it retains those references/state and blocks; do not reinitialize or unload
 * the module. Ordinary output errors are not retried; written reports only
 * confirmed bytes, output_uncertain distinguishes an unknown failed write.
 * The separate COM/stream adapter owns the enclosing filter lifecycle.
 */
int32_t IMF_CALL imf_process(struct imf_state *,const struct imf_request *,struct imf_stream *,struct imf_stream *,uint64_t *);
int32_t IMF_CALL imf_close(struct imf_state *);
#endif
