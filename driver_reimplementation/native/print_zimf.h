/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_ZIMF_H
#define M1136_PRINT_ZIMF_H
#include <stdint.h>
#include <stddef.h>
enum {PZ_OK=0,PZ_ARGUMENT=1,PZ_LIMIT=2,PZ_MEMORY=3,PZ_FORMAT=4,PZ_CALLBACK=5,
    PZ_STATE=6,PZ_TRUNCATED=7,PZ_ABORTED=8,PZ_BUSY=9,PZ_END=10,PZ_UNSUPPORTED=11};
struct pz_allocator {void *context;void *(*allocate)(void *,uint32_t);void (*release)(void *,void *);};
struct pz_record {
    const unsigned char *metadata;
    uint32_t metadata_bytes,size,external,previous,kind,flags,vector_count;
};
struct pz_callbacks {
    void *context;
    uint32_t (*begin)(void *,const struct pz_record *);
    uint32_t (*data)(void *,uint32_t,const unsigned char *,uint32_t);
    uint32_t (*end)(void *);
};
struct pz_limits {uint32_t metadata,external;};
struct pz_decoder;
/* One job per decoder. Metadata is bounded by caller limits; external pixels
 * stream without a payload allocation. Unknown record kinds are preserved for
 * the required callbacks to handle/reject. Input may split at any byte.
 * A record begins only after its complete metadata and vector table validate.
 * Callbacks borrow buffers until return and must not destroy/re-enter decoder.
 * On stream error, consumed counts this call's accepted input and the error is
 * sticky. Argument/BUSY/STATE errors do not poison the stream;
 * no callback replay or implicit recovery occurs. Callback rejection cannot
 * undo already observed records/pixel chunks. Commit a job only after finish.
 * Caller provides accessible, disjoint input/control storage and serializes
 * use. Allocator/callback contexts outlive decoder. No renderer, quantizer,
 * printer, spooler, default settings or original Imf export ABI is supplied.
 */
struct pz_decoder *pz_create(const struct pz_allocator *,const struct pz_callbacks *,struct pz_limits);
void pz_destroy(struct pz_decoder *);
uint32_t pz_write(struct pz_decoder *,const unsigned char *,uint32_t,uint32_t *);
uint32_t pz_finish(struct pz_decoder *);
uint32_t pz_abort(struct pz_decoder *);
uint32_t pz_status(const struct pz_decoder *);
uint32_t pz_vector(const struct pz_record *,uint32_t,const unsigned char **,uint32_t *);
struct pz_tag {
    const unsigned char *data; /* NULL for compact inline values. */
    uint32_t id,type,unit,bytes,inline_value,scalar;
};
/* Offset advances only on PZ_OK; PZ_END means exact end. Extended tags retain
 * the original byte type/unit. Scalar getters support original INT/UINT units
 * 1/2/4 and read the first element of an array. Outputs stay unchanged on error.
 */
uint32_t pz_tag_next(const unsigned char *,uint32_t,uint32_t *,struct pz_tag *);
uint32_t pz_tag_find(const unsigned char *,uint32_t,uint32_t,struct pz_tag *);
uint32_t pz_tag_uint(const struct pz_tag *,uint32_t *);
uint32_t pz_tag_int(const struct pz_tag *,int32_t *);
struct pz_raster {
    int32_t x,y;
    uint32_t width,height,source_x,source_y,source_width,source_height,flags,rop,
        row_bytes,pixel_bytes,byte_offset,bitmap_width,bitmap_height,stride;
};
/* Decode original raw 24bpp bitmap command9 fields. Source bytes and operation
 * flags are preserved; no clipping/scaling/ROP/color conversion is performed.
 * Other bitmap codecs/commands remain available through the generic record.
 */
uint32_t pz_raster24(const struct pz_record *,struct pz_raster *);
#endif
