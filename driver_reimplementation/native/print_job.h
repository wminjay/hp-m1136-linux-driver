/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_JOB_H
#define M1136_PRINT_JOB_H
#include <stdint.h>
#include <stddef.h>
enum {PJ_OK=0,PJ_ARGUMENT=1,PJ_LIMIT=2,PJ_WORKSPACE=3};
enum {PJ_THREE_LINE=0,PJ_TWO_LINE_TP=1,PJ_TWO_LINE_AT16=2};
enum {PJ_MAX_OUTPUT=16*1024*1024,PJ_MAX_PIXELS=64*1024*1024,PJ_MAX_PAGES=32};
struct pj_bitmap {
    const unsigned char *data;
    uint32_t bytes,width,height,stripe_height,codec;
};
struct pj_page {
    struct pj_bitmap bitmap;
    uint32_t width,resolution_x,resolution_y,paper,source,media,toner_save;
};
/* These portable cdecl APIs perform no allocation, I/O, callbacks or transport.
 * Caller supplies valid accessible storage and serializes changes to inputs.
 * All pixels are explicit MSB-first, top-down. Standalone bitmap stride is
 * ceil(width/8), unused low bits must be zero. Jobs require bitmap.width equal
 * to (page.width+31)/32*32, and one positive int32 device-copy count per page.
 * No halftoning, scaling, cropping or device capability discovery occurs.
 *
 * Output remains unchanged on error. Once argument/storage ranges have been
 * validated, used is zero on error; invalid/aliased control storage is not
 * written. Scratch may be changed on error. Output, used and the required
 * scratch range are mutually disjoint and disjoint from input/descriptors.
 * Read-only input storage may be shared.
 * Scratch need is capacity for JBIG, twice capacity for a complete job.
 * Up to32 pages, aggregate64M pixels/8MiB input and16MiB output; no implicit
 * copies of missing rows, lossy repair, partial job publication or retry.
 * Source settings/profile match the existing public HPLIP framing path, not
 * complete Windows render/DDI compatibility or hardware acceptance.
 */
uint32_t pj_workspace(uint32_t capacity,uint32_t job,uint32_t *needed);
uint32_t pj_jbig_encode(const struct pj_bitmap *,unsigned char *output,uint32_t capacity,
    uint32_t *used,void *scratch,uint32_t scratch_bytes);
uint32_t pj_build_job(const struct pj_page *,uint32_t count,uint32_t copies,
    unsigned char *output,uint32_t capacity,uint32_t *used,void *scratch,uint32_t scratch_bytes);
#endif
