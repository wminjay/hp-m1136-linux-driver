/* SPDX-License-Identifier: GPL-2.0-or-later. Test fixture adapter only. */
#ifndef M1136_PRINT_JOB_CASES_H
#define M1136_PRINT_JOB_CASES_H
#include "print_job.h"
struct pj_test_api {
    uint32_t (*workspace)(uint32_t,uint32_t,uint32_t *);
    uint32_t (*jbig)(const struct pj_bitmap *,unsigned char *,uint32_t,uint32_t *,void *,uint32_t);
    uint32_t (*job)(const struct pj_page *,uint32_t,uint32_t,unsigned char *,uint32_t,uint32_t *,void *,uint32_t);
    int (*read)(void *,uint32_t);
    void *(*allocate)(uint32_t);
    int (*release)(void *);
};
struct pj_test_result {uint32_t cases,jbig,jobs,rejected,output_bytes,guards;};
/* Returns0 only after every complete reference byte stream and guard passes.
 * Fixtures contain generated pixels and exact expected bytes, no file paths,
 * native pointers, code, device commands to execute or external callbacks. */
uint32_t pj_test_cases(const struct pj_test_api *,struct pj_test_result *);
#endif
