/* SPDX-License-Identifier: GPL-2.0-or-later. Independent SD parameter leaves. */
#include "print_parameters.h"
#include <limits.h>
_Static_assert(sizeof(struct pp_dimensions) == 52, "dimension wire layout");
static uint32_t u16(const unsigned char *p) { return p[0] | (uint32_t)p[1] << 8; }
static uint32_t u32(const unsigned char *p) { return u16(p) | u16(p + 2) << 16; }
static void put16(unsigned char *p, uint32_t n) {
  p[0] = (unsigned char)n;
  p[1] = (unsigned char)(n >> 8);
}
static void put32(unsigned char *p, uint32_t n) {
  put16(p, n);
  put16(p + 2, n >> 16);
}
static int32_t i32(uint32_t n) {
  return n <= INT32_MAX ? (int32_t)n : (int32_t)((int64_t)n - INT64_C(4294967296));
}
static int32_t i16(uint32_t n) { return n < 32768 ? (int32_t)n : (int32_t)n - 65536; }
static int range(const void *p, uint32_t n) { return p && (uintptr_t)p <= UINTPTR_MAX - n; }
static int overlap(const void *a, uint32_t an, const void *b, uint32_t bn) {
  return an && bn && (uintptr_t)a < (uintptr_t)b + bn && (uintptr_t)b < (uintptr_t)a + an;
}
static unsigned char *private_mode(unsigned char *dm, uint32_t n, uint32_t layout,
                                   uint32_t required, uint32_t *delta) {
  if (layout > PP_UNICODE || !range(dm, n) || n < (layout ? 72u : 40u))
    return NULL;
  *delta = layout ? 32 : 0;
  uint32_t size = u16(dm + 36 + *delta), extra = u16(dm + 38 + *delta);
  if (size < (layout ? 100u : 68u) || size > n || extra > n - size || extra < required)
    return NULL;
  return dm + size;
}
static int profile(const struct pp_profile *p) {
  return p && p->bin_count <= 50 && p->paper_count <= 128 && p->resolution_count <= 21 &&
         (!p->bin_count || p->bins) && (!p->paper_count || p->papers) &&
         (!p->resolution_count || p->resolutions);
}
static int contains(const int32_t *p, uint32_t n, int32_t value) {
  for (uint32_t i = 0; i < n; i++)
    if (p[i] == value)
      return 1;
  return 0;
}
uint32_t pp_defaults(unsigned char *dm, uint32_t n, uint32_t layout, const struct pp_profile *p) {
  uint32_t delta;
  unsigned char *priv = private_mode(dm, n, layout, 0x182, &delta);
  (void)delta;
  if (!priv || !profile(p))
    return 0;
  put32(priv + 0x144, u32(priv + 0x144) | 0x8000);
  put32(priv + 8, 0x600);
  uint32_t flags = u16(priv + 0x180) | 4;
  if (p->measure_available && p->measure == 0)
    flags |= 0x8000;
  put16(priv + 0x180, flags);
  if (p->country_available && p->has_paper)
    for (uint32_t i = 0; i < 16; i++)
      put32(priv + 0x50 + i * 4, (uint32_t)p->paper);
  return 1;
}
uint32_t pp_validate(unsigned char *dm, uint32_t n, uint32_t layout, const struct pp_profile *p) {
  uint32_t d;
  unsigned char *priv = private_mode(dm, n, layout, 0x158, &d);
  if (!priv || !profile(p))
    return 0;
  uint32_t paper = u16(dm + 46 + d), fields = u32(dm + 40 + d);
  if (u32(priv + 0x140) != 2 || (paper != 1 && paper != 9))
    put32(priv + 0x154, u32(priv + 0x154) & ~2u);
  if ((fields & 0x200) && p->bin_count) {
    uint32_t source = u16(dm + 56 + d);
    for (uint32_t shift = 0; shift < 15; shift += 3) {
      uint32_t bin = (source >> shift) & 7;
      if ((!shift || bin) && !contains(p->bins, p->bin_count, (int32_t)bin))
        source |= 7u << shift;
    }
    put16(dm + 56 + d, source);
  }
  if (paper != 256 || i16(u16(dm + 48 + d)) <= 0 || i16(u16(dm + 50 + d)) <= 0) {
    if (p->paper_count && !contains(p->papers, p->paper_count, i16(paper))) {
      int32_t selected = p->measure_available && p->measure == 0 ? 9 : 1;
      if (p->country_available && p->has_paper)
        selected = p->paper;
      struct pp_paper size;
      if (!p->paper_size || !p->paper_size(p->context, selected, &size))
        return 0;
      put16(dm + 46 + d, (uint32_t)size.id);
      int32_t width = size.width, height = size.height;
      if (size.unit == 4) {
        width = i32((uint32_t)width * 254u) / 100;
        height = i32((uint32_t)height * 254u) / 100;
      }
      put16(dm + 50 + d, (uint32_t)width);
      put16(dm + 48 + d, (uint32_t)height);
    }
  }
  if (p->resolution_count) {
    int found = 0;
    for (uint32_t i = 0; i < p->resolution_count; i++)
      if (p->resolutions[i].x == i16(u16(dm + 58 + d)) &&
          (!(fields & 0x2000) || p->resolutions[i].y == i16(u16(dm + 64 + d))))
        found = 1;
    if (!found) {
      uint32_t x = (uint32_t)(p->has_x ? p->x : p->fallback_x);
      put16(dm + 58 + d, x);
      if (fields & 0x2000)
        put16(dm + 64 + d, (uint32_t)(p->has_y ? p->y : i16(x & 65535)));
    }
  }
  return 1;
}
static int32_t muldiv(int32_t a, int32_t b, int32_t c) {
  if (!c)
    return -1;
  int64_t product = (int64_t)a * b, denominator = c;
  int negative = (product < 0) != (denominator < 0);
  uint64_t p = product < 0 ? (uint64_t)-product : (uint64_t)product,
           q = denominator < 0 ? (uint64_t)-denominator : (uint64_t)denominator;
  uint64_t magnitude = (p + q / 2) / q;
  if (magnitude > (negative ? UINT64_C(2147483648) : INT32_MAX))
    return -1;
  return negative ? (int32_t)-(int64_t)magnitude : (int32_t)magnitude;
}
static int32_t aspect(int32_t x, int32_t y) {
  int32_t value = x > y ? x : y;
  uint32_t square = (uint32_t)x * (uint32_t)x + (uint32_t)y * (uint32_t)y;
  int32_t step = i32((uint32_t)value * 19u) / 13;
  step = i32((uint32_t)step - (uint32_t)value) / 2;
  while (step) {
    int32_t s = i32((uint32_t)value * (uint32_t)value);
    if (s == i32(square))
      break;
    value =
        i32(s < i32(square) ? (uint32_t)value + (uint32_t)step : (uint32_t)value - (uint32_t)step);
    step /= 2;
  }
  return value;
}
uint32_t pp_dimensions(struct pp_dimensions *out, int32_t x, int32_t y, int32_t unit,
                       const struct pp_paper *paper, const int32_t *area, int32_t alignment) {
  if (!out || !paper || !area || !x || !y)
    return 0;
  if (!unit)
    unit = paper->unit == 1 ? x : paper->unit == 2 ? 254 : 100;
  struct pp_dimensions d;
  d.pixels_x = muldiv(i32((uint32_t)area[4] - (uint32_t)area[2]), x, unit);
  d.pixels_y = muldiv(i32((uint32_t)area[5] - (uint32_t)area[3]), y, unit);
  if (alignment > 0) {
    uint32_t a = (alignment > 32 ? 32u : (uint32_t)alignment) * 8;
    d.pixels_x = i32((uint32_t)d.pixels_x / a * a);
    d.pixels_y = i32((uint32_t)d.pixels_y / a * a);
  }
  d.mm_x = muldiv(d.pixels_x, 254, i32((uint32_t)x * 10));
  d.mm_y = muldiv(d.pixels_y, 254, i32((uint32_t)y * 10));
  d.dpi_x = x;
  d.dpi_y = y;
  d.aspect_x = x == y ? 100 : y;
  d.aspect_y = x == y ? 100 : x;
  d.aspect_diagonal = x == y ? 141 : aspect(x, y);
  d.offset_x = muldiv(area[2], x, unit);
  d.offset_y = muldiv(area[3], y, unit);
  d.physical_x = muldiv(paper->width, x, unit);
  d.physical_y = muldiv(paper->height, y, unit);
  *out = d;
  return 1;
}
uint32_t pp_apply_dimensions(unsigned char *dm, uint32_t n, const struct pp_dimensions *d) {
  uint32_t delta;
  unsigned char *priv = private_mode(dm, n, PP_UNICODE, 0x178, &delta);
  if (!priv || !d || !range(d, sizeof(*d)) || overlap(dm, n, d, sizeof(*d)))
    return 0;
  uint32_t extra = u16(dm + 70), offset = u32(priv + 0x174);
  if (offset < 0x178 || offset > extra || extra - offset < 0x130 || u32(priv + offset) < 0x400 ||
      u32(priv + offset) >= 0x799 || d->pixels_x <= 0 || d->pixels_y <= 0 || d->dpi_x <= 0 ||
      d->dpi_x > 65535 || d->dpi_y <= 0 || d->dpi_y > 65535)
    return 0;
  uint64_t row = ((uint64_t)(uint32_t)d->pixels_x * 3 + 3) & ~UINT64_C(3);
  if (row > INT32_MAX || row * (uint32_t)d->pixels_y > UINT32_MAX)
    return 0;
  const unsigned char *src = (const unsigned char *)d;
  for (uint32_t i = 0; i < 13; i++) {
    int32_t value;
    unsigned char *v = (unsigned char *)&value;
    for (uint32_t j = 0; j < 4; j++)
      v[j] = src[i * 4 + j];
    put32(priv + offset + 0xfc + i * 4, (uint32_t)value);
  }
  return 1;
}
