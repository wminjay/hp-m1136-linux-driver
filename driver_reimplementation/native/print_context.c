/* SPDX-License-Identifier: GPL-2.0-or-later. Independent GC context
 * computation. */
#include "print_context.h"
#include <limits.h>
_Static_assert(sizeof(struct pp_dimensions) == 52, "geometry layout");
_Static_assert(sizeof(struct dp_state) == 108, "parameter state layout");
static uint32_t g16(const unsigned char *p) {
  return p[0] | (uint32_t)p[1] << 8;
}
static uint32_t g32(const unsigned char *p) {
  return g16(p) | g16(p + 2) << 16;
}
static void p16(unsigned char *p, uint32_t n) {
  p[0] = (unsigned char)n;
  p[1] = (unsigned char)(n >> 8);
}
static void p32(unsigned char *p, uint32_t n) {
  p16(p, n);
  p16(p + 2, n >> 16);
}
static int32_t s16(uint32_t n) {
  return n < 32768 ? (int32_t)n : (int32_t)n - 65536;
}
static int32_t s32(uint32_t n) {
  return n <= INT32_MAX ? (int32_t)n
                        : (int32_t)((int64_t)n - INT64_C(4294967296));
}
static void copy(void *a, const void *b, size_t n) {
  unsigned char *d = a;
  const unsigned char *s = b;
  for (size_t i = 0; i < n; i++)
    d[i] = s[i];
}
static void bits(unsigned char *p, uint32_t n) { p32(p, g32(p) | n); }
static int32_t md(int32_t a, int32_t b, int32_t c) {
  if (!c)
    return -1;
  int64_t product = (int64_t)a * b, denominator = c;
  int negative = (product < 0) != (denominator < 0);
  uint64_t p = product < 0 ? (uint64_t)-product : (uint64_t)product;
  uint64_t d = denominator < 0 ? (uint64_t)-denominator : (uint64_t)denominator;
  uint64_t value = (p + d / 2) / d;
  if (value > (negative ? UINT64_C(2147483648) : INT32_MAX))
    return -1;
  return negative ? (int32_t)-(int64_t)value : (int32_t)value;
}
static uint32_t minimum(uint32_t a, uint32_t b) { return a < b ? a : b; }
static void read_dims(int32_t *d, const unsigned char *c) {
  for (uint32_t i = 0; i < 13; i++)
    d[i] = s32(g32(c + i * 4));
}
static void write_dims(unsigned char *c, const int32_t *d) {
  for (uint32_t i = 0; i < 13; i++)
    p32(c + i * 4, (uint32_t)d[i]);
}
static void swap_dims(int32_t *d) {
  for (uint32_t i = 0; i < 12; i += 2) {
    int32_t t = d[i];
    d[i] = d[i + 1];
    d[i + 1] = t;
  }
}
static uint32_t report(int32_t *d, int32_t x, int32_t y, int32_t unit,
                       const struct pp_paper *paper, const int32_t *area) {
  struct pp_dimensions result;
  copy(&result, d, sizeof(result));
  uint32_t ok = pp_dimensions(&result, x, y, unit, paper, area, 0);
  copy(d, &result, sizeof(result));
  return ok;
}
static const uint32_t state_offsets[27] = {
    0xc,  0x10, 0x14, 0x18, 0x1c, 0x20, 0x24, 0x28, 0x2c,
    0x30, 0x34, 0x38, 0x3c, 0x40, 0x44, 0x4c, 0x50, 0x54,
    0x58, 0x60, 0x68, 0x6c, 0x70, 0x88, 0x94, 0xb4, 0xb8};
static uint32_t parameters(unsigned char *dm, uint32_t bytes, unsigned char *c,
                           const struct dp_source *source) {
  if (!source)
    return 0;
  uint32_t v[27];
  struct dp_state state;
  struct dp_source resolved = *source;
  for (uint32_t i = 0; i < 27; i++)
    v[i] = g32(c + state_offsets[i]);
  copy(&state, v, sizeof(state));
  resolved.context_1ac = g32(c + 0x1ac);
  resolved.context_1b8 = g32(c + 0x1b8);
  resolved.duplex_record_present = g32(c + 0x1e8) != 0;
  uint32_t ok = dp_run(dm, bytes, PP_ANSI, &state, &resolved);
  copy(v, &state, sizeof(state));
  for (uint32_t i = 0; i < 27; i++)
    p32(c + state_offsets[i], v[i]);
  return ok;
}
static int area(const struct pc_source *s, const unsigned char *c,
                struct pp_paper *paper, int32_t *a) {
  return s->paper_area &&
         s->paper_area(s->context, s32(g32(c + 0x88)), g32(c + 0x60), a, paper);
}
static int32_t public_scale(const unsigned char *dm) {
  uint32_t scale = g16(dm + 52);
  return scale && scale != 100 && (g32(dm + 40) & 0x10) ? s16(scale) : 0;
}
static int32_t selected_scale(const unsigned char *dm, const unsigned char *p) {
  int32_t scale = public_scale(dm);
  return scale ? scale : s32(g32(p + 0x14c));
}
static uint32_t transform(const unsigned char *dm, const unsigned char *p,
                          const unsigned char *c) {
  if (g32(p + 0x140) > 1)
    return 1;
  if (g32(c + 0x58))
    return 2;
  int32_t scale = selected_scale(dm, p);
  if (scale > 0 && scale != 100)
    return 3;
  if (!(g32(p + 0x154) & 0xfffff8ffu) && (uint32_t)p[0x15c] * p[0x15d] > 1)
    return 4;
  return 0;
}
static int scale_dims(unsigned char *dm, unsigned char *c, int32_t *d,
                      int32_t dpi, int32_t scale, uint32_t keep_paper,
                      const struct pc_source *s) {
  struct pp_paper paper;
  int32_t a[6];
  if (!area(s, c, &paper, a))
    return 0;
  if (!scale)
    scale = 100;
  if (!keep_paper) {
    paper.width = md(paper.width, 100, scale);
    paper.height = md(paper.height, 100, scale);
    for (uint32_t i = 2; i < 6; i++)
      a[i] = md(a[i], 100, scale);
  }
  int32_t adjusted = scale != 100 ? md(dpi, scale, 100) : dpi;
  uint32_t ok = report(d, adjusted, adjusted, public_scale(dm), &paper, a);
  if (ok && g32(c + 0x5c) != g32(c + 0x60))
    swap_dims(d);
  return 1;
}
static int nup(unsigned char *dm, unsigned char *p, unsigned char *c,
               int32_t *d, uint32_t columns, uint32_t rows, uint32_t flip,
               const struct pc_source *s) {
  if (columns <= 1 && rows <= 1)
    return 1;
  struct pp_paper paper;
  int32_t a[6], old[13];
  copy(old, d, sizeof(old));
  if (!area(s, c, &paper, a))
    return 0;
  uint32_t dpi = (uint32_t)old[8];
  if (flip) {
    dpi = minimum((uint32_t)md(old[8], old[3], s32((uint32_t)old[2] * columns)),
                  (uint32_t)md(old[8], old[2], s32((uint32_t)old[3] * rows)));
  } else if (columns > 1)
    dpi /= columns;
  uint32_t limit = minimum(p[0x15f], 75);
  dpi = (dpi * (100u - limit)) / 100u;
  if (report(d, s32(dpi), s32(dpi), 0, &paper, a)) {
    if (flip == (g32(c + 0x5c) == g32(c + 0x60))) {
      d[2] = s32(minimum((uint32_t)d[2], (uint32_t)old[3] / columns));
      d[3] = s32(minimum((uint32_t)d[3], (uint32_t)old[2] / rows));
      swap_dims(d);
    } else {
      d[2] = s32(minimum((uint32_t)d[2], (uint32_t)old[2] / rows));
      d[3] = s32(minimum((uint32_t)d[3], (uint32_t)old[3] / columns));
    }
    p32(c + 0xf8, columns * rows);
    p32(c + 0x130, g32(p + 0x144) & 4 ? columns : rows);
  }
  uint32_t flags = g32(p + 0x144);
  p32(c + 0x140,
      flags & 8 ? (uint32_t)d[2] : (uint32_t)(old[2] / (int32_t)rows));
  p32(c + 0x144,
      flags & 8 ? (uint32_t)d[3] : (uint32_t)(old[3] / (int32_t)columns));
  if (flip) {
    p16(dm + 44, 3u - g16(dm + 44));
    if (flags & 8) {
      p32(c + 0x134,
          (uint32_t)(s32((uint32_t)old[2] - (uint32_t)d[2] * rows) / 2));
      p32(c + 0x138,
          (uint32_t)(s32((uint32_t)old[3] - (uint32_t)d[3] * columns) / 2));
    } else {
      p32(c + 0x134, (g32(c + 0x140) - (uint32_t)d[2]) >> 1);
      p32(c + 0x138, (g32(c + 0x144) - (uint32_t)d[3]) >> 1);
    }
  }
  p16(c + 0x1c6, g16(dm + 44));
  if (flags & 1)
    p32(c + 0x134, g32(c + 0x134) + (rows - 1) * g32(c + 0x140));
  if (flags & 2)
    p32(c + 0x138, g32(c + 0x138) + (columns - 1) * g32(c + 0x144));
  return 1;
}
static int alternate(unsigned char *dm, unsigned char *p, unsigned char *c,
                     int32_t *d, const int32_t *base, int32_t dpi,
                     const struct pc_source *s) {
  uint32_t scale = 100;
  if (g32(c + 0x58) != g32(c + 0x88)) {
    struct pp_paper paper;
    int32_t a[6], temp[13];
    copy(temp, d, sizeof(temp));
    if (!area(s, c, &paper, a))
      return 0;
    (void)report(temp, dpi, dpi, 0, &paper, a);
    if (g32(c + 0x5c) != g32(c + 0x60))
      swap_dims(temp);
    if ((g32(p + 0x144) & 0x8000) && temp[2] && temp[3])
      scale = minimum(((uint32_t)base[2] * 100u) / (uint32_t)temp[2],
                      ((uint32_t)base[3] * 100u) / (uint32_t)temp[3]);
  }
  return scale_dims(dm, c, d, dpi, s32(scale), g32(p + 0x144) & 0x8000, s);
}
static int poster(unsigned char *dm, unsigned char *p, unsigned char *c,
                  int32_t *d, const int32_t *base, int32_t dpi,
                  const struct pc_source *s) {
  int32_t x = p[0x15c], y = p[0x15d], overlap = p[0x15e];
  int32_t sx = (x * 1000 - (x - 1) * overlap) / 10;
  int32_t sy = (y * 1000 - (y - 1) * overlap) / 10;
  if (x == y)
    return scale_dims(dm, c, d, dpi, sx, 1, s);
  int32_t dx[13], dy[13];
  copy(dx, d, sizeof(dx));
  copy(dy, d, sizeof(dy));
  if (!scale_dims(dm, c, dx, dpi, sx, 1, s) ||
      !scale_dims(dm, c, dy, dpi, sy, 1, s))
    return 0;
  copy(d, x > y ? dx : dy, sizeof(dx));
  uint32_t axis = x > y ? 0 : 1, other = (uint32_t)(x > y ? y : x);
  const int32_t *from = x > y ? dy : dx;
  if (other == 1 && !base[8 + axis])
    return 0;
  for (uint32_t i = axis; i < 8; i += 2)
    d[i] = other == 1 ? s32(((uint32_t)base[i] * (uint32_t)dpi) /
                            (uint32_t)base[8 + axis])
                      : from[i];
  return 1;
}
static int convert_paper(const struct pp_paper *paper, const unsigned char *dm,
                         int32_t *v) {
  v[0] = paper->width;
  v[1] = paper->height;
  static const int32_t num[6] = {0, 2540, 10, 1, 2540, 254},
                       den[6] = {0, 0, 1, 1, 100, 100};
  if (paper->unit > 0 && paper->unit < 6)
    for (uint32_t i = 0; i < 2; i++) {
      int32_t divisor =
          paper->unit == 1 ? s16(g16(dm + (i ? 64 : 58))) : den[paper->unit];
      if (divisor)
        v[i] = md(v[i], num[paper->unit], divisor);
    }
  return 1;
}
uint32_t pc_build(unsigned char *dm, uint32_t bytes,
                  const struct pc_source *s) {
  if (!dm || bytes < 40 || (uintptr_t)dm > UINTPTR_MAX - bytes || !s ||
      !s->validation || !s->validation->base)
    return 0;
  uint32_t size = g16(dm + 36), extra = g16(dm + 38);
  if (size < 136 || size > bytes || extra > bytes - size || extra < 0x2a4 ||
      bytes - size - extra < PC_IMAGE_BYTES ||
      s->mode_token > UINT32_MAX - size)
    return 0;
  unsigned char *p = dm + size, *c = p + extra;
  uint32_t orientation = g16(dm + 44), columns = 1, rows = 1, flip = 0,
           changed = 0;
  p32(c, g32(p + 4) ? g32(p + 4) : 0x503);
  p32(c + 4, PC_IMAGE_BYTES);
  p32(c + 8, 2);
  p32(c + 0x98, 0x400);
  p32(c + 0x16c, s->printer[3]);
  for (uint32_t i = 0; i < 9; i++)
    p32(c + 0x148 + i * 4, s->printer[i]);
  if (s->version_present)
    for (uint32_t i = 0; i < 4; i++)
      p32(c + 0xc8 + i * 4, s->version[i]);
  p32(c + 0x1bc, s->process_id);
  p32(c + 0x48, UINT32_MAX);
  const struct pp_profile *b = s->validation->base;
  if (g16(dm + 46) == 256) {
    if (b->paper_count > 128 || (b->paper_count && !b->papers))
      return 0;
    for (uint32_t i = 0; i < b->paper_count; i++) {
      int32_t id = b->papers[i];
      if (id < 256)
        continue;
      if (id == 256)
        break;
      struct pp_paper paper;
      int32_t v[2];
      if (!b->paper_size || !b->paper_size(b->context, id, &paper))
        return 0;
      convert_paper(&paper, dm, v);
      if (v[0] / 10 == s16(g16(dm + 50)) && v[1] / 10 == s16(g16(dm + 48))) {
        p16(dm + 46, (uint32_t)id);
        break;
      }
    }
  }
  p32(c + 0x88, (uint32_t)s16(g16(dm + 46)));
  p32(c + 0x58, g32(p + 0x148));
  p32(c + 0x170, s->mode_token);
  p32(c + 0x174, s->mode_token + size);
  (void)gm_validate(dm, size + extra, PP_ANSI, s->validation);
  if (s->object_rotation)
    bits(c + 0xb8, 0x2000);
  uint32_t n = g32(p + 0x140);
  if (n > 65535)
    return 0;
  if (n > 1) {
    if (g16(c + 0x1c6))
      p16(dm + 44, g16(c + 0x1c6));
    else
      p16(c + 0x1c6, g16(dm + 44));
    changed = g16(dm + 44) != orientation;
    uint32_t root = 1;
    while (root * root < n)
      root++;
    if (root * root > n)
      root--;
    columns = rows = root;
    if (root * root != n) {
      flip = 1;
      p16(dm + 44, 3u - g16(dm + 44));
      if (g16(dm + 44) == 1)
        columns = root == 1 ? n : root + 1;
      else
        rows = root == 1 ? n : root + 1;
    }
  }
  if (((g32(c + 0x1d8) & 1) || ((g32(c + 0x1dc) & 0x100) && n <= 1)) &&
      !(g32(p + 0xa0) & 0x2000))
    p16(dm + 60, 1);
  uint32_t result = parameters(dm, size + extra, c, s->parameters);
  if (g32(c + 0x48) == UINT32_MAX)
    p32(c + 0x48, g32(c + 0x44) > 1);
  uint32_t flags = g32(p + 0x154);
  if (flags && (flags != 0x100 || g16(dm + 54) > 1))
    bits(c + 0x1d8, 0x100);
  uint32_t portrait = g16(dm + 44) == 1, mismatch = portrait != g32(c + 0x60);
  p32(c + 0x5c, portrait);
  p32(c + 0x64, mismatch && !g32(c + 0x50));
  if (g32(c + 0xb8) & 0x2000) {
    if (g32(c + 0x64) != changed)
      bits(c + 0x9c, 0x2000);
    if (changed)
      bits(c + 0x9c, 0x4000);
  }
  int32_t d[13], render[13];
  read_dims(d, c + 0xc);
  if (!g32(c + 0xbc)) {
    p32(c + 0xbc, (uint32_t)d[8]);
    p32(c + 0xc0, (uint32_t)d[9]);
  }
  uint32_t anisotropic = g32(p + 0x150) && d[8] != d[9];
  static const uint32_t profile_offsets[6] = {0x84, 0xec, 0xf0,
                                              0xf4, 0xdc, 0xe4};
  for (uint32_t i = 0; i < 6; i++)
    if (!g32(c + profile_offsets[i]))
      p32(c + profile_offsets[i], s->profile_values[i]);
  if (mismatch) {
    int32_t old[13];
    copy(old, d, sizeof(old));
    swap_dims(d);
    if (g32(c + 0xb8) & 8) {
      d[6] = s32((uint32_t)old[5] - (uint32_t)old[3] - (uint32_t)old[7]);
      d[7] = old[6];
    } else {
      d[6] = old[7];
      d[7] = s32((uint32_t)old[4] - (uint32_t)old[2] - (uint32_t)old[6]);
    }
  } else if (g32(c + 0xb8) & 8) {
    d[6] = s32((uint32_t)d[4] - (uint32_t)d[2] - (uint32_t)d[6]);
    d[7] = s32((uint32_t)d[5] - (uint32_t)d[3] - (uint32_t)d[7]);
  }
  if (g32(c + 0xc4) & 2) {
    for (uint32_t i = 2; i < 10; i++)
      d[i] = s32((uint32_t)d[i] * 2u + (i < 6));
  }
  write_dims(c + 0xc, d);
  copy(render, d, sizeof(render));
  if (anisotropic) {
    struct pp_paper paper;
    int32_t a[6];
    int32_t dpi = s32(minimum((uint32_t)d[8], (uint32_t)d[9]));
    if (!area(s, c, &paper, a))
      return 0;
    if (report(render, dpi, dpi, 0, &paper, a)) {
      if (mismatch)
        swap_dims(render);
      render[2] =
          s32(minimum((uint32_t)render[2], (uint32_t)md(d[2], dpi, d[8])));
      render[3] =
          s32(minimum((uint32_t)render[3], (uint32_t)md(d[3], dpi, d[9])));
    }
  }
  int ok = 1;
  switch (transform(dm, p, c)) {
  case 1:
    ok = nup(dm, p, c, render, columns, rows, flip, s);
    p16(dm + 44, orientation);
    if (changed)
      swap_dims(render);
    break;
  case 2:
    ok = alternate(dm, p, c, render, d, render[8], s);
    break;
  case 3:
    ok = scale_dims(dm, c, render, render[8], selected_scale(dm, p),
                    g32(p + 0x144) & 0x8000, s);
    break;
  case 4:
    ok = poster(dm, p, c, render, d, render[8], s);
    break;
  default:
    break;
  }
  write_dims(c + 0xfc, render);
  return ok ? result : 0;
}
