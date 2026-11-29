/* SPDX-License-Identifier: GPL-2.0-or-later. Independent GC DEVMODE rules. */
#include "print_mode.h"
#include <limits.h>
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
static int range(const void *p, uint32_t n) { return !n || (p && (uintptr_t)p <= UINTPTR_MAX - n); }
static int header(const unsigned char *dm, uint32_t bytes, uint32_t layout, uint32_t *size,
                  uint32_t *extra) {
  if (layout > PP_UNICODE || !range(dm, bytes) || bytes < (layout ? 72u : 40u))
    return 0;
  uint32_t delta = layout ? 32 : 0;
  *size = get16(dm + 36 + delta);
  *extra = get16(dm + 38 + delta);
  return *size >= (layout ? 72u : 40u) && *size <= bytes && *extra <= bytes - *size;
}
static uint32_t checksum(const unsigned char *p, uint32_t extra) {
  uint32_t sum = 0, words = extra / 4;
  for (uint32_t i = 0; i < words; i++)
    sum += (i == 0x170 / 4 ? 0 : get32(p + i * 4)) + words - i - 1;
  return sum;
}
uint32_t gm_sign(unsigned char *dm, uint32_t bytes, uint32_t layout) {
  uint32_t size, extra;
  if (!header(dm, bytes, layout, &size, &extra) || extra < 0x178)
    return 0;
  unsigned char *p = dm + size;
  put32(p + 0x174, extra);
  put32(p + 0x170, checksum(p, extra));
  return 1;
}
uint32_t gm_confirm(const unsigned char *dm, uint32_t bytes, uint32_t layout) {
  uint32_t size, extra;
  if (!header(dm, bytes, layout, &size, &extra) || extra < 4)
    return 0;
  const unsigned char *p = dm + size;
  uint32_t version = get16(dm + (layout ? 64 : 32));
  if (get32(p) != 0x4d444453 || version < 0x320 || version > 0x600 || size < 0xd4 || size > 0x1a7 ||
      extra < 0x200)
    return 0;
  return get32(p + 0x170) == checksum(p, extra);
}
static int contains(const int32_t *p, uint32_t n, int32_t value) {
  for (uint32_t i = 0; i < n; i++)
    if (p[i] == value)
      return 1;
  return 0;
}
static int profile(const struct gm_profile *p) {
  if (!p || !p->base || p->field_count > 32 || p->media_count > 13 || p->nup_count > 32 ||
      !range(p->fields, p->field_count * 4) || !range(p->media, p->media_count * 4) ||
      !range(p->nup, p->nup_count * 4))
    return 0;
  const struct pp_profile *b = p->base;
  return b->paper_count <= 128 && b->resolution_count <= 21 &&
         range(b->papers, b->paper_count * 4) &&
         range(b->resolutions, b->resolution_count * sizeof(*b->resolutions));
}
static int32_t default_paper(const struct pp_profile *b) {
  int32_t id = b->measure_available && b->measure == 0 ? 9 : 1;
  return b->country_available && b->has_paper ? b->paper : id;
}

static uint32_t field_mask(const struct gm_profile *p) {
  uint32_t mask = 0;
  for (uint32_t i = 0; i < p->field_count; i++)
    mask |= 1u << ((p->fields[i] - 1u) & 31u);
  return mask;
}

uint32_t gm_validate(unsigned char *dm, uint32_t bytes, uint32_t layout,
                     const struct gm_profile *p) {
  uint32_t size, extra;
  if (!header(dm, bytes, layout, &size, &extra) || size < (layout ? 200u : 136u) || extra < 0x178 ||
      !profile(p))
    return 0;
  unsigned char *priv = dm + size;
  if (get32(priv) != 0x4d444453)
    return 0;
  const struct pp_profile *b = p->base;
  uint32_t d = layout ? 32 : 0;
  uint32_t fields = get32(dm + 40 + d) & field_mask(p);
  put32(dm + 40 + d, fields);
  static const uint32_t limits[][5] = {{54, 0x100, 1, 999, 1}, {52, 0x10, 25, 400, 100},
                                       {62, 0x1000, 1, 3, 1},  {44, 1, 1, 2, 1},
                                       {60, 0x800, 1, 2, 1},   {68, 0x8000, 0, 1, 0}};
  for (uint32_t i = 0; i < 6; i++)
    if (fields & limits[i][1]) {
      uint32_t value = get16(dm + limits[i][0] + d);
      if (value < limits[i][2] || value > limits[i][3])
        put16(dm + limits[i][0] + d, limits[i][4]);
    }
  if (b->paper_count) {
    uint32_t paper = get16(dm + 46 + d);
    if (paper != 256 && !contains(b->papers, b->paper_count, i16(paper))) {
      struct pp_paper next;
      if (!b->paper_size || !b->paper_size(b->context, default_paper(b), &next))
        return 0;
      put16(dm + 46 + d, (uint32_t)next.id);
      int32_t width = next.width, height = next.height;
      if (next.unit == 4) {
        width = i32((uint32_t)width * 254u) / 100;
        height = i32((uint32_t)height * 254u) / 100;
      }
      put16(dm + 50 + d, (uint32_t)width);
      put16(dm + 48 + d, (uint32_t)height);
    }
    for (uint32_t i = 0; i < 17; i++) {
      uint32_t value = get32(priv + 0x50 + i * 4);
      if (value != 256 && !contains(b->papers, b->paper_count, i32(value)))
        put32(priv + 0x50 + i * 4, (uint32_t)default_paper(b));
    }
    uint32_t alternate = get32(priv + 0x148);
    if (alternate && alternate != 256 && !contains(b->papers, b->paper_count, i32(alternate)))
      put32(priv + 0x148, 0);
  }
  uint32_t later = layout ? 64 : 0;
  if (p->media_count && (fields & 0x2000000) &&
      !contains(p->media, p->media_count, i32(get32(dm + 132 + later))))
    put32(dm + 132 + later, 1);
  if (b->resolution_count && (fields & 0x400)) {
    uint32_t quality = get16(dm + 58 + d), y = get16(dm + 64 + d);
    int found = 0;
    for (uint32_t i = 0; i < b->resolution_count; i++)
      if (b->resolutions[i].x == i16(quality) &&
          (!(fields & 0x2000) || !y || b->resolutions[i].y == i16(y)))
        found = 1;
    if (!found && quality < 65532) {
      int32_t x = p->quality_present ? p->quality : b->has_x ? b->x : -4;
      put16(dm + 58 + d, (uint32_t)x);
      put16(dm + 64 + d,
            (uint32_t)(p->resolution_present ? p->resolution : i16((uint32_t)x & 65535)));
    }
  }
  uint32_t feed = get16(dm + 56 + d);
  if ((fields & 0x200) && feed > 15 && feed < 256)
    put16(dm + 56 + d, (uint32_t)(p->feed_present ? p->feed : 7));
  if (p->nup_count && !contains(p->nup, p->nup_count, i32(get32(priv + 0x140))))
    put32(priv + 0x140, 0);
  for (uint32_t i = 0; i < 2; i++)
    if (fields & (i ? 0x1000000 : 0x800000)) {
      uint32_t value = get32(dm + 124 + later + i * 4);
      if (value > 4 && value < 256)
        put32(dm + 124 + later + i * 4, 1);
    }
  uint32_t child_result = p->child ? p->child(p->context, dm, bytes, layout) : 1;
  uint32_t final_size, final_extra;
  if (!header(dm, bytes, layout, &final_size, &final_extra) || final_size != size ||
      final_extra != extra)
    return 0;
  return gm_sign(dm, bytes, layout) ? child_result : 0;
}

static void merge_paper_dimensions(unsigned char *mode, uint32_t selected,
                                   const struct pp_profile *profile) {
  int32_t id = i16(get16(mode + 78));
  struct pp_paper paper;
  if (!(selected & 2) || (selected & 12) == 12 || id == 256 ||
      !profile->paper_size || !profile->paper_size(profile->context, id, &paper) ||
      paper.id != id || (paper.unit != 2 && paper.unit != 4))
    return;
  int32_t dimensions[] = {paper.height, paper.width};
  for (uint32_t i = 0; i < 2; i++) {
    if ((selected & (4u << i)) || dimensions[i] <= 0)
      continue;
    uint64_t length = (uint32_t)dimensions[i];
    if (paper.unit == 4)
      length = (length * 254 + 50) / 100;
    if (length <= INT16_MAX)
      put16(mode + 80 + 2 * i, (uint32_t)length);
  }
}

uint32_t gm_merge_public_w(unsigned char *base, uint32_t base_bytes,
                           const unsigned char *input, uint32_t input_bytes,
                           const struct gm_profile *p) {
  static const struct {
    uint32_t bit;
    uint16_t offset, size;
  } fields[] = {
    {0x00000001, 76, 2}, {0x00000002, 78, 2}, {0x00000004, 80, 2},
    {0x00000008, 82, 2}, {0x00000010, 84, 2}, {0x00000100, 86, 2},
    {0x00000200, 88, 2}, {0x00000400, 90, 2}, {0x00000800, 92, 2},
    {0x00001000, 94, 2}, {0x00002000, 96, 2}, {0x00004000, 98, 2},
    {0x00008000, 100, 2}, {0x00010000, 102, 64}, {0x00800000, 188, 4},
    {0x01000000, 192, 4}, {0x02000000, 196, 4}, {0x04000000, 200, 4},
  };
  uint32_t base_size, base_extra, input_size, input_extra;
  if (!profile(p) ||
      !header(base, base_bytes, PP_UNICODE, &base_size, &base_extra) ||
      !header(input, input_bytes, PP_UNICODE, &input_size, &input_extra) ||
      base_size < 200 || base_extra < 0x178 || input_size < 76 ||
      ((uintptr_t)base < (uintptr_t)input + input_bytes &&
       (uintptr_t)input < (uintptr_t)base + base_bytes))
    return 0;
  uint32_t requested = get32(input + 72) & field_mask(p), selected = 0;
  for (size_t i = 0; i < sizeof(fields) / sizeof(*fields); i++) {
    if (!(requested & fields[i].bit))
      continue;
    uint32_t end = fields[i].offset + fields[i].size;
    if (end > base_size || end > input_size)
      return 0;
    selected |= fields[i].bit;
  }
  for (size_t i = 0; i < sizeof(fields) / sizeof(*fields); i++)
    if (selected & fields[i].bit)
      for (uint32_t j = 0; j < fields[i].size; j++) {
        uint32_t offset = fields[i].offset + j;
        base[offset] = input[offset];
      }
  if (selected & 0x10000)
    put16(base + 164, 0);
  put32(base + 72, get32(base + 72) | selected);
  merge_paper_dimensions(base, selected, p->base);
  return gm_validate(base, base_bytes, PP_UNICODE, p);
}
