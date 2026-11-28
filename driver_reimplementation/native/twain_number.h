/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_NUMBER_H
#define M1136_TWAIN_NUMBER_H
#include "twain_core.h"
/* Default-C legacy Size-field numeric conversion, length0..65535 UTF16 units.
 * Stop at NUL; accept numeric prefixes, dot, e/E/d/D exponent and signed zero.
 * Non-numeric text returns positive zero, as the original _wtof does. Legacy
 *24-digit accumulation, initial64-bit truncation,80-bit power products and
 * final halfway-down53-bit conversion and legacy subnormal shift/round/drop
 * behavior are preserved. No FP/CRT/libm needed.
 *
 * Leading chars>=256, except the WEOF sentinel0xffff, require the caller's
 * OS C1_SPACE classification; this
 * mirrors the original CRT's GetStringTypeW delegation. Missing classifier
 * returns BADVALUE only if such a leading char is encountered. The callback
 * receives a caller context and one UTF16 unit, returning nonzero for space.
 * ASCII/default-C table classification is internal. All other UTF16 input
 * is treated as a token delimiter. The callback must not mutate the input.
 *
 * Structural errors leave output unchanged. Syntax/range outcomes publish
 * zero, finite binary64 or signed infinity; the Size validator decides which
 * values are admissible. No allocation, I/O, retained state or FP changes.
 */
typedef uint32_t (*tn_space_fn)(void *,uint16_t);
uint16_t tn_parse(const uint16_t *,uint32_t,tn_space_fn,void *,double *);
#endif
