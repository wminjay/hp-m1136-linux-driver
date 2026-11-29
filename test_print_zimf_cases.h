/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TEST_PRINT_ZIMF_CASES_H
#define M1136_TEST_PRINT_ZIMF_CASES_H
#include "print_zimf.h"
struct fz_api {
    struct pz_decoder *(*create)(const struct pz_allocator *,const struct pz_callbacks *,struct pz_limits);
    void (*destroy)(struct pz_decoder *);
    uint32_t (*write)(struct pz_decoder *,const unsigned char *,uint32_t,uint32_t *);
    uint32_t (*finish)(struct pz_decoder *);
    uint32_t (*abort)(struct pz_decoder *);
    uint32_t (*status)(const struct pz_decoder *);
    uint32_t (*vector)(const struct pz_record *,uint32_t,const unsigned char **,uint32_t *);
    uint32_t (*next)(const unsigned char *,uint32_t,uint32_t *,struct pz_tag *);
    uint32_t (*find)(const unsigned char *,uint32_t,uint32_t,struct pz_tag *);
    uint32_t (*uint_value)(const struct pz_tag *,uint32_t *);
    uint32_t (*int_value)(const struct pz_tag *,int32_t *);
    uint32_t (*raster)(const struct pz_record *,struct pz_raster *);
    uint32_t (*read)(void *,uint32_t);
    void *(*allocate)(uint32_t);
    void (*release)(void *);
};
struct fz_result {uint32_t documents,streams,records,rasters,tags,bridges,bridge_pages,rejections,contracts,guards;};
uint32_t fz_cases(const struct fz_api *,struct fz_result *);
#endif
