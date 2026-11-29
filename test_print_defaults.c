/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_context.h"
#include "print_defaults.h"
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint32_t rd(const unsigned char *p) {
  return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 |
         (uint32_t)p[3] << 24;
}
static int32_t si(uint32_t n) {
  return n <= INT32_MAX ? (int32_t)n
                        : (int32_t)((int64_t)n - INT64_C(4294967296));
}
struct values {
  uint32_t integers[174], keys[70], lengths[175];
  char texts[175][256];
};
static uint32_t index_for(struct values *v, uint32_t profile, uint32_t key) {
  if (profile > 1)
    return UINT32_MAX;
  if (key >= GS_PAPER_KEY && key < GS_PAPER_KEY + 17)
    return profile * 87 + 70 + key - GS_PAPER_KEY;
  for (uint32_t i = 0; i < 70; i++)
    if (v->keys[i] == key)
      return profile * 87 + i;
  return UINT32_MAX;
}
static uint32_t number(void *context, uint32_t profile, uint32_t key,
                       uint32_t fallback) {
  struct values *v = context;
  uint32_t index = index_for(v, profile, key);
  return index < 174 && v->integers[index] != 0x80000000 ? v->integers[index]
                                                         : fallback;
}
static const char *text(void *context, uint32_t profile, uint32_t key,
                        uint32_t *n) {
  struct values *v = context;
  uint32_t i = index_for(v, profile, key);
  if (i >= 174 || v->lengths[i] == UINT32_MAX) {
    *n = 0;
    return NULL;
  }
  *n = v->lengths[i];
  return v->texts[i];
}
static uint32_t paper(void *context, int32_t id, struct pp_paper *p) {
  (void)context;
  switch (id) {
  case 1:
    *p = (struct pp_paper){1, 850, 1100, 4};
    break;
  case 9:
    *p = (struct pp_paper){9, 2100, 2970, 2};
    break;
  case 5:
    *p = (struct pp_paper){5, 6000, 8000, 1};
    break;
  case 256:
    *p = (struct pp_paper){256, 2100, 2980, 2};
    break;
  case 2:
  case 255:
  case 1234:
  case -1:
    *p = (struct pp_paper){id, 2100, 2970, 2};
    break;
  case 8:
    *p = (struct pp_paper){8, 1000, 1100, 3};
    break;
  default:
    return 0;
  }
  return 1;
}
static uint32_t area(void *context, int32_t id, uint32_t orientation,
                     int32_t *a, struct pp_paper *p) {
  if (!paper(context, id, p))
    return 0;
  const int32_t letter[6] = {1, 0, 13, 17, 819, 1077},
                a4[6] = {9, 0, 41, 59, 2053, 2909};
  memcpy(a, id == 1 ? letter : a4, 24);
  a[0] = id;
  if (id == 256)
    a[5] = 2919;
  if (!orientation) {
    int32_t h = p->height, l = a[2], t = a[3], r = a[4], b = a[5];
    p->height = p->width;
    p->width = h;
    a[2] = h - b;
    a[3] = l;
    a[4] = h - t;
    a[5] = r;
  }
  return 1;
}
static uint32_t child(void *context, unsigned char *dm, uint32_t bytes,
                      uint32_t layout) {
  return pp_validate(dm, bytes, layout, context);
}
static uint32_t construct(unsigned char *dm, uint32_t bytes,
                          const struct pp_profile *profile, const uint32_t *e) {
  struct gm_profile gm = {0};
  uint32_t fields[32];
  for (uint32_t i = 0; i < 32; i++)
    fields[i] = i + 1;
  const int32_t media[3] = {1, 2, 3}, nup[7] = {0, 1, 2, 4, 6, 9, 16};
  gm.base = profile;
  gm.fields = fields;
  gm.field_count = 32;
  gm.media = media;
  gm.media_count = 3;
  gm.nup = nup;
  gm.nup_count = 7;
  gm.quality_present = gm.resolution_present = gm.feed_present = 1;
  gm.quality = gm.resolution = 600;
  gm.feed = 7;
  gm.context = (void *)profile;
  gm.child = child;
  struct dp_source dp = {0};
  dp.validation = profile;
  dp.printer_present = 1;
  dp.default_dpi = 600;
  dp.rotate_able = dp.copy_able = dp.auto_duplex = dp.manual_duplex = 1;
  dp.data_present = 15;
  dp.margin_units = 100;
  dp.margins[0] = 13;
  dp.margins[1] = 17;
  dp.margins[2] = 23;
  dp.margins[3] = 29;
  dp.paper_area = area;
  struct pc_source pc = {0};
  pc.validation = &gm;
  pc.parameters = &dp;
  pc.printer[2] = 0x1136;
  pc.printer[3] = 0x10000000;
  pc.printer[6] = 0x200d0000;
  pc.mode_token = 0x20080000;
  pc.version_present = e[0];
  pc.version[0] = e[1];
  pc.version[2] = 19041;
  pc.version[3] = e[2];
  pc.process_id = 1136;
  pc.paper_area = area;
  return pc_build(dm, bytes, &pc);
}
static int same(const void *a, const void *b, uint32_t n, uint32_t index) {
  for (uint32_t i = 0; i < n; i++)
    if (((const unsigned char *)a)[i] != ((const unsigned char *)b)[i]) {
      fprintf(stderr, "case %u byte %u: %02x != %02x\n", index, i,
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
  if (memcmp(data, "GSREF01\0", 8))
    return 7;
  uint32_t off = 12, count = rd(data + 8), cases = 0, sizes = 0, chains = 0,
           bounds = 0;
  for (uint32_t index = 0; index < count; index++) {
    if ((uint32_t)length - off < 28)
      return 8;
    const unsigned char *h = data + off;
    uint32_t result = rd(h + 4), ps = rd(h + 8), pv = rd(h + 12),
             cn = rd(h + 16), n = rd(h + 20), nc = rd(h + 24);
    off += 28;
    if (rd(h) != index || cn < 56 || n != 2048 ||
        cn + 2 * n + nc > (uint32_t)length - off || nc > 2048)
      return 9;
    const unsigned char *cfg = data + off, *before = cfg + cn,
                        *after = before + n, *wanted_chain = after + n;
    off += cn + 2 * n + nc;
    struct pp_profile b = {0};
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
    int32_t bins[50], papers[128];
    struct pp_resolution resolutions[21];
    uint32_t pos = 56;
    if (cn - pos < 4 * (b.bin_count + b.paper_count + 2 * b.resolution_count +
                        13 + 174 + 70 + 175))
      return 11;
    for (uint32_t i = 0; i < b.bin_count; i++, pos += 4)
      bins[i] = si(rd(cfg + pos));
    b.bins = bins;
    for (uint32_t i = 0; i < b.paper_count; i++, pos += 4)
      papers[i] = si(rd(cfg + pos));
    b.papers = papers;
    for (uint32_t i = 0; i < b.resolution_count; i++, pos += 8)
      resolutions[i] =
          (struct pp_resolution){si(rd(cfg + pos)), si(rd(cfg + pos + 4))};
    b.resolutions = resolutions;
    b.paper_size = paper;
    uint32_t e[13];
    for (uint32_t i = 0; i < 13; i++, pos += 4)
      e[i] = rd(cfg + pos);
    struct values values;
    for (uint32_t i = 0; i < 174; i++, pos += 4)
      values.integers[i] = rd(cfg + pos);
    for (uint32_t i = 0; i < 70; i++, pos += 4)
      values.keys[i] = rd(cfg + pos);
    for (uint32_t i = 0; i < 175; i++) {
      if (cn - pos < 4)
        return 12;
      uint32_t len = rd(cfg + pos);
      pos += 4;
      values.lengths[i] = len;
      if (len == UINT32_MAX) {
        values.texts[i][0] = 0;
        continue;
      }
      if (len > 255 || len > cn - pos)
        return 13;
      memcpy(values.texts[i], cfg + pos, len);
      values.texts[i][len] = 0;
      pos += len;
    }
    if (pos != cn)
      return 14;
    struct gs_source s = {0};
    s.private_defaults = &b;
    s.version_present = e[0];
    s.os_major = e[1];
    s.os_platform = e[2];
    s.printer_name = e[3] ? "Fixture printer" : NULL;
    s.printer_name_bytes = e[3] ? 16 : 0;
    s.device_name = e[4] ? "Fixture device" : NULL;
    s.device_name_bytes = e[4] ? 15 : 0;
    s.driver_version = e[5];
    s.country = e[6];
    s.measure = e[7];
    s.child_present = e[8];
    s.timeout = e[11];
    s.retry = e[12];
    s.context = &values;
    s.number = number;
    s.text = text;
    s.ports =
        values.lengths[174] != UINT32_MAX && !e[10] ? values.texts[174] : NULL;
    s.ports_bytes = s.ports ? values.lengths[174] + 1 : 0;
    unsigned char storage[2048 + 65], query[48], saved[48];
    memset(storage, 0xa5, sizeof(storage));
    memcpy(storage + 32, before, n);
    memcpy(query, before, 48);
    memcpy(saved, query, 48);
    if (gs_sizeof(NULL, 0, e[0], e[1], e[2]) != ps ||
        gs_sizeof(query, 48, e[0], e[1], e[2]) != ps ||
        (query[32] | (uint32_t)query[33] << 8) != pv ||
        (query[36] | (uint32_t)query[37] << 8) != ps)
      return 15;
    for (uint32_t i = 0; i < 48; i++)
      if (i != 32 && i != 33 && i != 36 && i != 37 && query[i] != saved[i])
        return 16;
    sizes += 2;
    uint32_t got = gs_defaults(storage + 32, n, &s);
    if (got != result || !same(storage + 32, after, n, index)) {
      fprintf(stderr, "returned %u != %u\n", got, result);
      return 17;
    }
    for (uint32_t i = 0; i < 32; i++)
      if (storage[i] != 0xa5 || storage[32 + n + i] != 0xa5)
        return 18;
    memcpy(storage + 33, before, n);
    if (gs_defaults(storage + 33, n, &s) != result ||
        !same(storage + 33, after, n, index))
      return 19;
    if (nc) {
      if (nc != ps + 0x334 + PC_IMAGE_BYTES)
        return 21;
      memcpy(storage + 32, after, ps + 0x334);
      memset(storage + 32 + ps + 0x334, 0, PC_IMAGE_BYTES);
      if (!construct(storage + 32, nc, &b, e) ||
          !same(storage + 32, wanted_chain, nc, index))
        return 22;
      chains++;
    }
    if (index == 2) {
      uint32_t needed = ps + (e[8] ? 0x334 : 0x200);
      for (uint32_t trim = 0; trim < needed; trim++) {
        unsigned char *cut = malloc(trim ? trim : 1);
        if (!cut)
          return 23;
        memcpy(cut, before, trim);
        if (gs_defaults(cut, trim, &s) || !same(cut, before, trim, index))
          return 24;
        free(cut);
        bounds++;
      }
      if (gs_defaults(NULL, n, &s) || gs_defaults(storage + 32, n, NULL))
        return 25;
      memcpy(query, before, 48);
      if (gs_sizeof(query, 39, e[0], e[1], e[2]) ||
          !same(query, before, 48, index))
        return 26;
      bounds += 3;
    }
    cases++;
  }
  if (off != (uint32_t)length)
    return 20;
  free(data);
  printf("{\"result\":\"passed\",\"original_cases\":%u,\"default_images\":%u,"
         "\"unaligned_images\":%u,\"public_sizes\":%u,\"context_chains\":%u,"
         "\"bounds\":%u}\n",
         count, cases, cases, sizes, chains, bounds);
  return 0;
}
