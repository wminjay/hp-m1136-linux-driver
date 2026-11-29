/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_mode.h"
#include "print_zimf.h"
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint32_t rd(const unsigned char *p) {
  return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}
static uint32_t r16(const unsigned char *p) { return p[0] | (uint32_t)p[1] << 8; }
static void wr(unsigned char *p, uint32_t n) {
  for (uint32_t i = 0; i < 4; i++)
    p[i] = (unsigned char)(n >> (8 * i));
}
static int32_t si(uint32_t n) {
  return n <= INT32_MAX ? (int32_t)n : (int32_t)((int64_t)n - INT64_C(4294967296));
}
static uint32_t paper_size(void *ctx, int32_t id, struct pp_paper *paper) {
  (void)ctx;
  if (id != 1 && id != 9)
    return 0;
  *paper = id == 1 ? (struct pp_paper){1, 850, 1100, 4} : (struct pp_paper){9, 2100, 2970, 2};
  return 1;
}
struct child {
  const struct pp_profile *profile;
  uint32_t kind, calls;
};
static uint32_t child(void *context, unsigned char *dm, uint32_t bytes, uint32_t layout) {
  struct child *c = context;
  c->calls++;
  uint32_t d = layout ? 32 : 0, base = r16(dm + 36 + d);
  if (c->kind == 2) {
    wr(dm + base + 0x178, rd(dm + base + 0x178) ^ 0x11223344);
    return 0;
  }
  if (c->kind == 3) {
    dm[38 + d] ^= 1;
    return 1;
  }
  return pp_validate(dm, bytes, layout, c->profile);
}
static uint32_t wide(unsigned char *w, const unsigned char *a, uint32_t n) {
  uint32_t size = r16(a + 36), extra = r16(a + 38);
  if (size < 156 || size + extra != n || n + 64 > 2048)
    return 0;
  memset(w, 0, n + 64);
  for (uint32_t i = 0; i < 32; i++)
    w[i * 2] = a[i];
  memcpy(w + 64, a + 32, 38);
  for (uint32_t i = 0; i < 32; i++)
    w[102 + 2 * i] = a[70 + i];
  memcpy(w + 166, a + 102, 54);
  memcpy(w + 220, a + 156, size - 156);
  w[68] = (unsigned char)(size + 64);
  w[69] = (unsigned char)((size + 64) >> 8);
  memcpy(w + size + 64, a + size, extra);
  return n + 64;
}
static int same(const void *a, const void *b, uint32_t n, uint32_t index, const char *part) {
  for (uint32_t i = 0; i < n; i++)
    if (((const unsigned char *)a)[i] != ((const unsigned char *)b)[i]) {
      fprintf(stderr, "case %u %s byte %u: %02x != %02x\n", index, part, i,
              ((const unsigned char *)a)[i], ((const unsigned char *)b)[i]);
      return 0;
    }
  return 1;
}
int main(int argc, char **argv) {
  if (argc != 2)
    return 2;
  FILE *f = fopen(argv[1], "rb");
  if (!f)
    return 3;
  if (fseek(f, 0, SEEK_END))
    return 4;
  long length = ftell(f);
  if (length < 12 || length > 4 * 1024 * 1024)
    return 5;
  rewind(f);
  unsigned char *data = malloc((size_t)length);
  if (!data || fread(data, 1, (size_t)length, f) != (size_t)length)
    return 6;
  fclose(f);
  if (memcmp(data, "GMREF01\0", 8))
    return 7;
  uint32_t count = rd(data + 8), offset = 12, validations = 0, signs = 0, confirmations = 0,
           metadata = 0, children = 0;
  for (uint32_t index = 0; index < count; index++) {
    if ((uint32_t)length - offset < 24)
      return 8;
    const unsigned char *h = data + offset;
    uint32_t result = rd(h + 4), confirm_a = rd(h + 8), confirm_w = rd(h + 12), cn = rd(h + 16),
             mn = rd(h + 20);
    offset += 24;
    if (rd(h) != index || cn < 96 || mn > 1984 || cn + mn * 3 > (uint32_t)length - offset)
      return 9;
    const unsigned char *cfg = data + offset, *before = cfg + cn, *after = before + mn,
                        *signed_after = after + mn;
    offset += cn + mn * 3;
    struct pp_profile b;
    memset(&b, 0, sizeof(b));
    b.bin_count = rd(cfg);
    b.paper_count = rd(cfg + 4);
    b.resolution_count = rd(cfg + 8);
    if (b.bin_count > 50 || b.paper_count > 128 || b.resolution_count > 21)
      return 10;
    b.measure = si(rd(cfg + 12));
    b.country = si(rd(cfg + 16));
    b.measure_available = rd(cfg + 20);
    b.country_available = rd(cfg + 24);
    b.paper = si(rd(cfg + 28));
    b.has_paper = rd(cfg + 32);
    b.x = si(rd(cfg + 36));
    b.y = si(rd(cfg + 40));
    b.has_x = rd(cfg + 44);
    b.has_y = rd(cfg + 48);
    b.fallback_x = si(rd(cfg + 52));
    b.paper_size = paper_size;
    int32_t bins[50], papers[128], media[13], nup[32];
    uint32_t fields[32], pos = 56;
    struct pp_resolution resolutions[21];
    for (uint32_t i = 0; i < b.bin_count; i++, pos += 4)
      bins[i] = si(rd(cfg + pos));
    b.bins = bins;
    for (uint32_t i = 0; i < b.paper_count; i++, pos += 4)
      papers[i] = si(rd(cfg + pos));
    b.papers = papers;
    for (uint32_t i = 0; i < b.resolution_count; i++, pos += 8)
      resolutions[i] = (struct pp_resolution){si(rd(cfg + pos)), si(rd(cfg + pos + 4))};
    b.resolutions = resolutions;
    if (cn - pos < 40)
      return 11;
    struct gm_profile p;
    memset(&p, 0, sizeof(p));
    p.base = &b;
    p.field_count = rd(cfg + pos);
    p.media_count = rd(cfg + pos + 4);
    p.nup_count = rd(cfg + pos + 8);
    p.quality_present = rd(cfg + pos + 12);
    p.quality = si(rd(cfg + pos + 16));
    p.resolution_present = rd(cfg + pos + 20);
    p.resolution = si(rd(cfg + pos + 24));
    p.feed_present = rd(cfg + pos + 28);
    p.feed = si(rd(cfg + pos + 32));
    struct child c = {&b, rd(cfg + pos + 36), 0};
    p.context = &c;
    p.child = c.kind ? child : NULL;
    pos += 40;
    if (p.field_count > 32 || p.media_count > 13 || p.nup_count > 32 ||
        cn - pos != 4 * (p.field_count + p.media_count + p.nup_count))
      return 12;
    for (uint32_t i = 0; i < p.field_count; i++, pos += 4)
      fields[i] = rd(cfg + pos);
    p.fields = fields;
    for (uint32_t i = 0; i < p.media_count; i++, pos += 4)
      media[i] = si(rd(cfg + pos));
    p.media = media;
    for (uint32_t i = 0; i < p.nup_count; i++, pos += 4)
      nup[i] = si(rd(cfg + pos));
    p.nup = nup;
    for (uint32_t layout = 0; layout < 2; layout++) {
      unsigned char storage[2048 + 68], wanted[2048], signed_wanted[2048], saved[2048];
      memset(storage, 0xa5, sizeof(storage));
      unsigned char *raw = storage + 32, *dm = raw;
      uint32_t n = mn, head = 0;
      if (layout) {
        n = wide(raw + 4, before, mn);
        if (!n || wide(wanted, after, mn) != n || wide(signed_wanted, signed_after, mn) != n)
          return 13;
        head = 0xaa030000u | n;
        wr(raw, head);
        struct pz_tag tag;
        if (pz_tag_find(raw, n + 4, 3, &tag) != PZ_OK || tag.type != 1 || tag.unit != 2 ||
            tag.bytes != n || tag.data != raw + 4)
          return 14;
        dm = (unsigned char *)tag.data;
        metadata++;
      } else {
        memcpy(dm, before, n);
        memcpy(wanted, after, n);
        memcpy(signed_wanted, signed_after, n);
      }
      c.calls = 0;
      if (gm_validate(dm, n, layout, &p) != result ||
          !same(dm, wanted, n, index, layout ? "W validate" : "A validate") ||
          c.calls != (rd(before + r16(before + 36)) == 0x4d444453 && c.kind ? 1u : 0u))
        return 15;
      validations++;
      children += c.calls;
      memcpy(saved, dm, n);
      if (gm_confirm(dm, n, layout) != (layout ? confirm_w : confirm_a) ||
          !same(dm, saved, n, index, "confirm preserves"))
        return 16;
      confirmations++;
      if (!gm_sign(dm, n, layout) || !same(dm, signed_wanted, n, index, "sign"))
        return 17;
      signs++;
      uint32_t base = r16(dm + (layout ? 68 : 36));
      dm[base + 0x170] ^= 1;
      memcpy(saved, dm, n);
      if (gm_confirm(dm, n, layout) || !same(dm, saved, n, index, "corrupt preserved"))
        return 18;
      confirmations++;
      for (uint32_t i = 0; i < 32; i++)
        if (storage[i] != 0xa5 || storage[2048 + 36 + i] != 0xa5)
          return 19;
      for (uint32_t i = n + (layout ? 4 : 0); i < 2048 + 4; i++)
        if (raw[i] != 0xa5)
          return 19;
      if (layout && rd(raw) != head)
        return 20;
    }
  }
  if (offset != (uint32_t)length)
    return 21;
  unsigned char dm[220 + 0x337], saved[sizeof(dm)];
  memset(dm, 0, sizeof(dm));
  dm[68] = 220;
  dm[70] = 0x35;
  dm[71] = 3;
  dm[64] = 1;
  dm[65] = 4;
  wr(dm + 220, 0x4d444453);
  if (!gm_sign(dm, sizeof(dm), 1) || !gm_confirm(dm, sizeof(dm), 1))
    return 22;
  dm[220 + 0x334] ^= 1;
  if (!gm_confirm(dm, sizeof(dm), 1))
    return 23;
  uint32_t faults = 1;
  struct pp_profile base;
  memset(&base, 0, sizeof(base));
  struct gm_profile p;
  memset(&p, 0, sizeof(p));
  p.base = &base;
  for (uint32_t i = 0; i < 12; i++) {
    memcpy(saved, dm, sizeof(dm));
    struct gm_profile bad = p;
    uint32_t bytes = sizeof(dm), layout = 1;
    if (i == 0)
      bytes = 71;
    else if (i == 1)
      layout = 2;
    else if (i == 2) {
      dm[68] = 100;
      dm[69] = 0;
    } else if (i == 3) {
      dm[70] = 0x77;
      dm[71] = 1;
    } else if (i == 4)
      bad.field_count = 33;
    else if (i == 5)
      bad.field_count = 1;
    else if (i == 6)
      bad.media_count = 14;
    else if (i == 7)
      bad.nup_count = 33;
    else if (i == 8)
      bad.media_count = 1;
    else if (i == 9)
      bad.nup_count = 1;
    else if (i == 10)
      bad.base = NULL;
    else
      wr(dm + 220, 0);
    unsigned char snapshot[sizeof(dm)];
    memcpy(snapshot, dm, sizeof(dm));
    if (gm_validate(dm, bytes, layout, &bad) || memcmp(snapshot, dm, sizeof(dm)))
      return 24;
    memcpy(dm, saved, sizeof(dm));
    faults++;
  }
  struct child callback = {&base, 3, 0};
  p.context = &callback;
  p.child = child;
  if (gm_validate(dm, sizeof(dm), 1, &p) || callback.calls != 1)
    return 25;
  faults++;
  free(data);
  printf("{\"result\":\"passed\",\"original_cases\":%u,\"validation_calls\":%u,\"sign_calls\":%u,"
         "\"confirm_calls\":%u,\"metadata_bridges\":%u,\"child_calls\":%u,\"faults\":%u}\n",
         count, validations, signs, confirmations, metadata, children, faults);
  return 0;
}
