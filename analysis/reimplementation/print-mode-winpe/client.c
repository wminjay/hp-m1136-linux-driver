/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <stdarg.h>
#include <stdio.h>

int main(int argc, char **argv);
int vprintf(const char *format, va_list arguments);
_Noreturn void exit(int status);

/* The shared harness writes errors only to stderr. The Windows runner
 * captures both channels together, so emit those diagnostics via vprintf. */
FILE *stderr;

int fprintf(FILE *stream, const char *format, ...) {
    (void)stream;
    va_list arguments;
    va_start(arguments, format);
    int result = vprintf(format, arguments);
    va_end(arguments);
    return result;
}

void packaging_test_start(void) {
    char name[] = "packaging-test";
    char fixture[] = "cases.bin";
    char *arguments[] = {name, fixture, NULL};
    exit(main(2, arguments));
}
