/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_math.h"
#if defined(_WIN32)
/* MSVC-target compiler marker; no CRT startup or floating environment changes. */
int _fltused = 0x9875;
#endif
#define SIGN UINT64_C(0x8000000000000000)
#define MAG UINT64_C(0x7fffffffffffffff)
#define INF UINT64_C(0x7ff0000000000000)
#define ONE UINT64_C(0x3ff0000000000000)
#define QUIET UINT64_C(0x0008000000000000)
#define INDEFINITE UINT64_C(0xfff8000000000000)
union number {
  uint64_t u;
  double d;
};
static uint32_t integer(uint64_t y) {
  y &= MAG;
  if (!y)
    return 2;
  uint32_t exponent = (uint32_t)(y >> 52);
  if (exponent < 1023 || exponent == 2047)
    return 0;
  if (exponent > 1075)
    return 2;
  uint32_t fraction = 1075 - exponent;
  uint64_t significand =
      (y & UINT64_C(0x000fffffffffffff)) | UINT64_C(0x0010000000000000);
  if (fraction && (significand & ((UINT64_C(1) << fraction) - 1)))
    return 0;
  return ((significand >> fraction) & 1) ? 1 : 2;
}
int NPM_CALL npm_power(uint64_t x, uint64_t y, struct npm_result *out) {
  if (!out)
    return 0;
  uint64_t ax = x & MAG, ay = y & MAG, result = 0;
  uint32_t range = 0, parity = integer(y), negative = (x & SIGN) && parity == 1;
  /* The original examines NaNs before zero exponents: NaN**0 stays NaN.
   * x87 FADD prefers an existing quiet NaN, otherwise the larger significand;
   * equal payloads select the positive sign. No host arithmetic consumes sNaN.
   */
  if (ax > INF || ay > INF) {
    uint64_t selected = ax > INF ? x : y;
    if (ax > INF && ay > INF) {
      if ((x & QUIET) != (y & QUIET))
        selected = x & QUIET ? x : y;
      else if (ax != ay)
        selected = ax > ay ? x : y;
      else
        selected = x < y ? x : y;
    }
    result = selected | QUIET;
    range = NPM_NAN;
    if ((ax > INF && !(x & QUIET)) || (ay > INF && !(y & QUIET)))
      range |= NPM_DOMAIN;
  } else if (ay == INF) {
    /* Recovered helper is asymmetric at |x|==1 for +/-infinity. */
    if (ax == ONE) {
      result = y & SIGN ? INDEFINITE : ONE;
      range = y & SIGN ? NPM_DOMAIN : 0;
    } else if ((ax > ONE) == !(y & SIGN))
      result = INF;
  } else if (!ay)
    result = ONE;
  else if (!ax) {
    result = (y & SIGN) ? INF : 0;
    range = (y & SIGN) ? NPM_POLE : 0;
    if (negative)
      result |= SIGN;
  } else if (ax == INF) {
    result = (y & SIGN) ? 0 : INF;
    if (negative)
      result |= SIGN;
  } else if ((x & SIGN) && !parity) {
    result = INDEFINITE;
    range = NPM_DOMAIN;
  } else {
    double magnitude = npm_finite_power(((union number){.u = ax}).d,
                                        ((union number){.u = y}).d);
    result = ((union number){.d = magnitude}).u;
    if (result == INF)
      range = NPM_OVERFLOW;
    else if ((result & INF) == 0)
      range = NPM_TINY;
    if (negative)
      result |= SIGN;
  }
  out->bits = result;
  out->range = range;
  out->integer = parity;
  return 1;
}
int NPM_CALL npm_gamma(uint32_t *table, uint32_t entries, uint32_t gamma) {
  if (!table || !entries || entries > 65536)
    return 0;
  if (!gamma || gamma == 1000 || gamma > 10000)
    return 2;
  if (entries < 2)
    return 0;
  uint32_t last = entries - 1;
  for (uint32_t i = 0; i < entries; i++)
    if (table[i] > last)
      return 0;
  double exponent = 1000.0 / (double)gamma;
  for (uint32_t i = 0; i < entries; i++) {
    double normalized = (double)table[i] / (double)last;
    double value = normalized == 0 ? 0 : npm_finite_power(normalized, exponent);
    value = value * (double)last + 0.5;
    uint32_t mapped = (uint32_t)value;
    table[i] = mapped > last ? last : mapped;
  }
  return 1;
}
