/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TEST_STDLIB_H
#define M1136_TEST_STDLIB_H

#include <stddef.h>

void *malloc(size_t size);
void *calloc(size_t count, size_t size);
void free(void *data);
_Noreturn void abort(void);

#endif
