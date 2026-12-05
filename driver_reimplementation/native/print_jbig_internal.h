/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Private validated-stripe interface. */
#ifndef M1136_PRINT_JBIG_INTERNAL_H
#define M1136_PRINT_JBIG_INTERNAL_H
#include "print_job.h"
struct pj_codec_state {unsigned char states[1024];uint32_t ltp,tx,two_line,typical;};
/* Internal callers validate dimensions, output capacity and storage ownership.
 * data points at rows complete compact rows; the two previous rows must be
 * accessible when first>0. State remains private to one image. Fixed TX works
 * with either template; adaptive selects the existing two-line
 * public immediate-AT profile. No BIH or allocation occurs here. */
uint32_t pj_encode_stripe(const struct pj_bitmap *,const unsigned char *data,uint32_t first,uint32_t rows,
    struct pj_codec_state *,uint32_t adaptive,unsigned char *output,uint32_t capacity,uint32_t *used);
/* Private job assembly. The workspace has twice capacity bytes and is
 * disjoint from the page bitmap and position. Only after finishing may the
 * caller copy the staged position bytes into a publication buffer. */
uint32_t pj_stage_begin(unsigned char *,uint32_t,uint32_t *);
uint32_t pj_stage_page(unsigned char *,uint32_t,uint32_t *,const struct pj_page *,uint32_t,uint32_t);
uint32_t pj_stage_end(unsigned char *,uint32_t,uint32_t *,uint32_t,uint32_t);
#endif
