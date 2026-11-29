/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TEST_PRINT_DDI_CASES_H
#define M1136_TEST_PRINT_DDI_CASES_H
#include <stdint.h>
struct td_result {uint32_t oracle_cases,scenarios,allocations,bitmaps,palettes,guard_checks;};
void *td_heap_alloc(uint32_t);
void td_heap_free(void *);
_Noreturn void td_panic(uint32_t);
void td_mismatch(uint32_t,uint32_t,uint32_t,uint32_t);
void td_run(const unsigned char *,uint32_t,struct td_result *);
struct td_document_result {uint32_t oracle_cases,pages,resets,io_failures,allocation_failures,invalid_states,guard_checks;};
void td_document_run(const unsigned char *,uint32_t,struct td_document_result *);
#endif
