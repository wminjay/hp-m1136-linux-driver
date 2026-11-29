/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TEST_STRING_H
#define M1136_TEST_STRING_H

#include <stddef.h>

void *memcpy(void *destination, const void *source, size_t size);
void *memset(void *destination, int value, size_t size);
int memcmp(const void *left, const void *right, size_t size);

#endif
