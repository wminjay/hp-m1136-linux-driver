/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TEST_STDIO_H
#define M1136_TEST_STDIO_H

#include <stddef.h>

typedef struct m1136_test_file FILE;
enum { SEEK_END = 2 };

FILE *fopen(const char *path, const char *mode);
int fseek(FILE *file, long offset, int origin);
long ftell(FILE *file);
void rewind(FILE *file);
size_t fread(void *data, size_t size, size_t count, FILE *file);
int fclose(FILE *file);
int printf(const char *format, ...);
int fprintf(FILE *stream, const char *format, ...);
extern FILE *stderr;

#endif
