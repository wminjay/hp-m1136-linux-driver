/* SPDX-License-Identifier: GPL-2.0-or-later. Independent SD DevParams core. */
#include "print_devparams.h"
#include <limits.h>
_Static_assert(sizeof(struct dp_state) == 108, "portable device parameter state");
static uint32_t get16(const unsigned char *p) { return p[0] | (uint32_t)p[1] << 8; }
static uint32_t get32(const unsigned char *p) { return get16(p) | get16(p + 2) << 16; }
static void put16(unsigned char *p, uint32_t n) {
  p[0] = (unsigned char)n;
  p[1] = (unsigned char)(n >> 8);
}
static void put32(unsigned char *p, uint32_t n) {
  put16(p, n);
  put16(p + 2, n >> 16);
}
static int32_t i16(uint32_t n) { return n < 32768 ? (int32_t)n : (int32_t)n - 65536; }
static int32_t i32(uint32_t n) {
  return n <= INT32_MAX ? (int32_t)n : (int32_t)((int64_t)n - INT64_C(4294967296));
}
static void bits(unsigned char *p, uint32_t add) { put32(p, get32(p) | add); }
static int readable(const void *p, uint32_t n) { return p && (uintptr_t)p <= UINTPTR_MAX - n; }
static int overlaps(const void *a, uint32_t an, const void *b, uint32_t bn) {
  return an && bn && (uintptr_t)a < (uintptr_t)b + bn && (uintptr_t)b < (uintptr_t)a + an;
}
static int32_t muldiv(int32_t a, int32_t b, int32_t c) {
  if (!c)
    return -1;
  int64_t product = (int64_t)a * b, denominator = c;
  int negative = (product < 0) != (denominator < 0);
  uint64_t p = product < 0 ? (uint64_t)-product : (uint64_t)product,
           d = denominator < 0 ? (uint64_t)-denominator : (uint64_t)denominator;
  uint64_t value = (p + d / 2) / d;
  if (value > (negative ? UINT64_C(2147483648) : INT32_MAX))
    return -1;
  return negative ? (int32_t)-(int64_t)value : (int32_t)value;
}
uint32_t dp_run(unsigned char *dm, uint32_t bytes, uint32_t layout, struct dp_state *state,
                const struct dp_source *source) {
  if (layout > PP_UNICODE || !readable(dm, bytes) || bytes < (layout ? 72u : 40u) ||
      !readable(state, sizeof(*state)) || !source || overlaps(dm, bytes, state, sizeof(*state)))
    return 0;
  uint32_t d = layout ? 32 : 0, size = get16(dm + 36 + d), extra = get16(dm + 38 + d);
  if (size < (layout ? 188u : 124u) || size > bytes || extra > bytes - size || extra < 0x2a4 ||
      !source->validation)
    return 0;
  if (!source->printer_present)
    return 0;
  if (!pp_validate(dm, bytes, layout, source->validation))
    return 0;
  unsigned char *priv = dm + size;
  uint32_t fields = get32(dm + 40 + d), flags = get32(priv + 0x180);
  int32_t dpi = source->default_dpi, quality = i16(get16(dm + 58 + d));
  if (quality >= 75) {
    dpi = quality;
    if (!get16(dm + 64 + d))
      put16(dm + 64 + d, (uint32_t)quality);
  }
  struct pp_paper paper;
  int32_t area[6] = {0, 0, 0, 0, 0, 0};
  if (get16(dm + 46 + d) != 256) {
    if (!source->validation->paper_size ||
        !source->validation->paper_size(source->validation->context, i16(get16(dm + 46 + d)),
                                        &paper))
      return 0;
    state->resolved_paper = (uint32_t)paper.id;
    if (get32(priv + 0x148)) {
      if (!source->validation->paper_size(source->validation->context, i32(get32(priv + 0x148)),
                                          &paper))
        return 0;
      state->alternate_paper = (uint32_t)paper.id;
    }
    if (!source->paper_area ||
        !source->paper_area(
            source->context,
            i32(state->alternate_paper ? state->alternate_paper : state->resolved_paper), 1, area,
            &paper))
      return 0;
  } else {
    paper = (struct pp_paper){256, i16(get16(dm + 50 + d)), i16(get16(dm + 48 + d)), 2};
    for (uint32_t i = 0; i < 4; i++)
      area[i + 2] = source->margin_units && source->margin_units != 100
                        ? muldiv(source->margins[i], 100, source->margin_units)
                        : source->margins[i];
    area[4] = i32((uint32_t)paper.width - (uint32_t)area[4]);
    area[5] = i32((uint32_t)paper.height - (uint32_t)area[5]);
  }
  state->geometry_mode = 1;
  uint32_t ok = pp_dimensions(&state->dimensions, dpi, dpi, 0, &paper, area, 0);
  state->dimensions.pixels_x = i32(((uint32_t)state->dimensions.pixels_x + 31u) & ~31u);
  state->rotate = source->rotate_able == 1;
  state->copy = source->copy_able == 1;
  state->kind = 2;
  state->field_4c = 0;
  put32(priv + 0x48, 0);
  state->enabled = 1;
  state->field_70 = 4;
  state->field_6c = 0;
  state->field_68 = 0;
  if (source->printer_flags & 1)
    state->flags_94 |= 0x4000;
  state->flags_b8 |= 0x2004;
  if (source->sspr == 1)
    state->flags_b8 |= 2;
  if (flags & 2)
    state->flags_b8 ^= 8;
  if (get32(dm + 0x78 + (layout ? 64u : 0u)) || (get16(dm + 56 + d) & 0xff00) ||
      (flags & (0x2000 | 0x800)))
    state->flags_b4 |= 0x10;
  uint32_t duplex = get16(dm + 62 + d);
  if (duplex != 0 && duplex != 1) {
    int32_t mode = source->data_present & 1 ? source->duplex_mode : 0;
    int32_t automatic = source->data_present & 2 ? source->auto_duplex : 1;
    int32_t manual = source->data_present & 4 ? source->manual_duplex : 1;
    if (!automatic)
      mode = 1;
    if (source->context_1ac && source->duplex_record_present) {
      if (!mode) {
        if (duplex == 2 && !(source->context_1b8 & 1))
          state->flags_b8 ^= 8;
      } else if (manual == 1 && !source->duplex_record_18 && duplex == 2)
        state->flags_b8 ^= 8;
    }
    if (!mode) {
      bits(priv + 0x154, 0x24);
      state->copy = 1;
    }
    if (mode == 1 && manual == 1) {
      bits(priv + 0x154, 0xd);
      state->flags_b4 |= 0x10;
    }
  }
  if (flags & 0x10) {
    put32(priv + 0xa0, get32(priv + 0xa0) & ~8u);
    bits(priv + 0xa0, 0x80);
  }
  if (get32(priv + 0x2a0) || (flags & 1))
    state->flags_b4 |= 8;
  if (flags & 0x100)
    state->flags_b8 |= 0x80;
  if ((fields & 0x100) && i16(get16(dm + 54 + d)) > 1) {
    if (state->copy)
      bits(priv + 0x154, 0x80);
    if ((fields & 0x8000) && get16(dm + 68 + d) == 1) {
      bits(priv + 0x154, 0x100);
      state->copy = 1;
    } else
      bits(priv + 0x154, 0x200);
  }
  if (state->alternate_paper)
    bits(priv + 0x144, 0xa0);
  if ((source->data_present & 8) && (uint32_t)source->courier_dark)
    bits(priv + 0xa0, 0x404000);
  else
    put32(priv + 0xa0, get32(priv + 0xa0) & ~0x400000u);
  return ok;
}
