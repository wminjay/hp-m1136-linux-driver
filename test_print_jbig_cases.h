/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic fixture adapter only. */
#ifndef M1136_TEST_PRINT_JBIG_CASES_H
#define M1136_TEST_PRINT_JBIG_CASES_H
#include "print_jbig_abi.h"
struct jb_test_api {
    void *(JB_CALL *start)(const unsigned char *,int32_t,jb_output,void *);
    void *(JB_CALL *extended)(const unsigned char *,int32_t,jb_output,void *);
    uint32_t(JB_CALL *write)(void *,const unsigned char *,uint32_t,uint32_t);
    uint32_t(JB_CALL *end)(void *);
    int (*read)(void *,uint32_t);
    void *(*allocate)(uint32_t);
    int (*release)(void *);
};
struct jb_test_result {uint32_t cases,writes,callbacks,output_bytes,rejected;};
uint32_t jb_test_cases(const struct jb_test_api *,struct jb_test_result *);
#endif
