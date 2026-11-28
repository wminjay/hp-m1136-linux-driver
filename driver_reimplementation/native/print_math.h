/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_MATH_H
#define M1136_PRINT_MATH_H
#include <stdint.h>
#if defined(_WIN32) && !defined(_WIN64)
#define NPM_CALL __attribute__((stdcall))
#else
#define NPM_CALL
#endif
enum {
  NPM_DOMAIN = 1,
  NPM_POLE = 2,
  NPM_OVERFLOW = 4,
  NPM_TINY = 8,
  NPM_NAN = 16
};
struct npm_result {
  uint64_t bits;
  uint32_t range, integer;
};
/* Binary64 result with the recovered x87 path's value selection at zeros,
 * infinities and NaNs. range is numeric metadata, NOT hardware status/errno.
 * integer is the exponent class: 0 noninteger, 1 odd, 2 even. Requires IEEE
 * binary64 round-to-nearest, gradual underflow and FP contraction disabled.
 * This API is not _CIpow/ST0 ABI or the original CRT exception machinery.
 * x87 exception delivery, control/status preservation and excess precision
 * remain separate work; this API returns numeric metadata without raising a
 * synthetic hardware exception for its bit-selected special cases.
 */
int NPM_CALL npm_power(uint64_t, uint64_t, struct npm_result *);
/* In-place recovered gamma curve: gamma is thousandths; zero, 1000 or >10000
 * preserves the input. Active curves require 2..65536 entries and each input
 * in 0..entries-1. All inputs are checked before any output is changed.
 * Positive results use truncation after +0.5, then clamp like the original.
 * Return 1 applied, 2 original no-op, 0 invalid input. */
int NPM_CALL npm_gamma(uint32_t *, uint32_t, uint32_t);
/* Private positive-finite numerical kernel. Not exported by the Windows DLL. */
double npm_finite_power(double, double);
_Static_assert(sizeof(struct npm_result) == 16, "power result layout");
#endif
