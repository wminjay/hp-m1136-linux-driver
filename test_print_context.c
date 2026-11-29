/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_context.h"
#include "print_ddi_internal.h"
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint32_t rd(const unsigned char *p) {
  return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 |
         (uint32_t)p[3] << 24;
}
static uint32_t r16(const unsigned char *p) {
  return p[0] | (uint32_t)p[1] << 8;
}
static void w16(unsigned char *p, uint32_t v) {
  p[0] = (unsigned char)v;
  p[1] = (unsigned char)(v >> 8);
}
const struct pd_services *pd_default_services(void) { return NULL; }
static uint32_t wide(unsigned char *w, const unsigned char *a, uint32_t n) {
  uint32_t size = r16(a + 36), extra = r16(a + 38);
  if (size != 156 || extra + PC_IMAGE_BYTES > 65535 ||
      n != size + extra + PC_IMAGE_BYTES)
    return 0;
  memset(w, 0, n + 64);
  for (uint32_t i = 0; i < 32; i++)
    w[i * 2] = a[i];
  memcpy(w + 64, a + 32, 38);
  for (uint32_t i = 0; i < 32; i++)
    w[102 + i * 2] = a[70 + i];
  memcpy(w + 166, a + 102, 54);
  w16(w + 68, 220);
  w16(w + 70, extra + PC_IMAGE_BYTES);
  memcpy(w + 220, a + 156, extra + PC_IMAGE_BYTES);
  return n + 64;
}
static int32_t si(uint32_t n) {
  return n <= INT32_MAX ? (int32_t)n
                        : (int32_t)((int64_t)n - INT64_C(4294967296));
}
static uint32_t paper_size(void *context, int32_t id, struct pp_paper *p) {
  (void)context;
  if (id != 1 && id != 9 && id != 257 && id != 256)
    return 0;
  *p = id == 1 ? (struct pp_paper){1, 850, 1100, 4}
               : (struct pp_paper){id, 2100, id == 256 ? 2980 : 2970, 2};
  return 1;
}
static uint32_t paper_area(void *context, int32_t id, uint32_t orientation,
                           int32_t *a, struct pp_paper *p) {
  if (!paper_size(context, id, p))
    return 0;
  const int32_t letter[6] = {1, 0, 13, 17, 819, 1077},
                a4[6] = {9, 0, 41, 59, 2053, 2909};
  memcpy(a, id == 1 ? letter : a4, 24);
  if (id == 256)
    a[5] = 2919;
  a[0] = id;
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
static int same(const unsigned char *a, const unsigned char *b, uint32_t n,
                uint32_t index) {
  for (uint32_t i = 0; i < n; i++)
    if (a[i] != b[i]) {
      fprintf(stderr, "case %u byte %u: %02x != %02x\n", index, i, a[i], b[i]);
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
  if (length < 12 || length > 8 * 1024 * 1024)
    return 5;
  rewind(f);
  unsigned char *data = malloc((size_t)length);
  if (!data || fread(data, 1, (size_t)length, f) != (size_t)length)
    return 6;
  fclose(f);
  if (memcmp(data, "PCREF01\0", 8))
    return 7;
  uint32_t count = rd(data + 8), off = 12, cases = 0, bridges = 0, refused = 0,
           bounds = 0, unaligned = 0;
  for (uint32_t index = 0; index < count; index++) {
    if ((uint32_t)length - off < 16)
      return 8;
    const unsigned char *h = data + off;
    uint32_t value = rd(h + 4), cn = rd(h + 8), n = rd(h + 12);
    off += 16;
    if (rd(h) != index || cn < 56 || n > 4096 ||
        cn + n * 2 > (uint32_t)length - off)
      return 9;
    const unsigned char *cfg = data + off, *before = cfg + cn,
                        *after = before + n;
    off += cn + n * 2;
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
    int32_t bins[50], papers[128], media[13], nup[32];
    uint32_t fields[32], pos = 56;
    struct pp_resolution resolutions[21];
    if (cn - pos <
        4 * (b.bin_count + b.paper_count + 2 * b.resolution_count) + 40)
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
    b.paper_size = paper_size;
    struct gm_profile gm = {0};
    gm.base = &b;
    gm.field_count = rd(cfg + pos);
    gm.media_count = rd(cfg + pos + 4);
    gm.nup_count = rd(cfg + pos + 8);
    gm.quality_present = rd(cfg + pos + 12);
    gm.quality = si(rd(cfg + pos + 16));
    gm.resolution_present = rd(cfg + pos + 20);
    gm.resolution = si(rd(cfg + pos + 24));
    gm.feed_present = rd(cfg + pos + 28);
    gm.feed = si(rd(cfg + pos + 32));
    gm.context = &b;
    gm.child = rd(cfg + pos + 36) ? child : NULL;
    pos += 40;
    if (gm.field_count > 32 || gm.media_count > 13 || gm.nup_count > 32 ||
        cn - pos != 4 * (gm.field_count + gm.media_count + gm.nup_count + 34))
      return 12;
    for (uint32_t i = 0; i < gm.field_count; i++, pos += 4)
      fields[i] = rd(cfg + pos);
    gm.fields = fields;
    for (uint32_t i = 0; i < gm.media_count; i++, pos += 4)
      media[i] = si(rd(cfg + pos));
    gm.media = media;
    for (uint32_t i = 0; i < gm.nup_count; i++, pos += 4)
      nup[i] = si(rd(cfg + pos));
    gm.nup = nup;
    uint32_t d[20], e[14];
    for (uint32_t i = 0; i < 20; i++, pos += 4)
      d[i] = rd(cfg + pos);
    for (uint32_t i = 0; i < 14; i++, pos += 4)
      e[i] = rd(cfg + pos);
    struct dp_source dp = {0};
    dp.validation = &b;
    dp.printer_present = d[0];
    dp.default_dpi = si(d[1]);
    dp.printer_flags = d[2];
    dp.rotate_able = si(d[3]);
    dp.copy_able = si(d[4]);
    dp.sspr = si(d[5]);
    dp.duplex_mode = si(d[6]);
    dp.auto_duplex = si(d[7]);
    dp.manual_duplex = si(d[8]);
    dp.data_present = d[9];
    dp.courier_dark = si(d[10]);
    dp.duplex_record_present = d[13];
    dp.duplex_record_18 = d[14];
    dp.margin_units = si(d[15]);
    for (uint32_t i = 0; i < 4; i++)
      dp.margins[i] = si(d[16 + i]);
    dp.paper_area = paper_area;
    struct pc_source pc = {0};
    pc.validation = &gm;
    pc.parameters = e[7] ? &dp : NULL;
    pc.printer[2] = 0x1136;
    pc.printer[3] = 0x10000000;
    pc.printer[6] = 0x200d0000;
    pc.mode_token = 0x20080000;
    pc.version_present = e[0];
    for (uint32_t i = 0; i < 4; i++)
      pc.version[i] = e[1 + i];
    pc.process_id = e[5];
    pc.object_rotation = e[6];
    for (uint32_t i = 0; i < 6; i++)
      pc.profile_values[i] = e[8 + i];
    pc.paper_area = paper_area;
    unsigned char storage[4096 + 64];
    memset(storage, 0xa5, sizeof(storage));
    unsigned char *dm = storage + 32;
    memcpy(dm, before, n);
    uint32_t returned = pc_build(dm, n, &pc);
    if (returned != value || !same(dm, after, n, index)) {
      fprintf(stderr, "return %u != %u\n", returned, value);
      return 13;
    }
    for (uint32_t i = 0; i < 32; i++)
      if (storage[i] != 0xa5 || storage[n + 32 + i] != 0xa5)
        return 14;
    uint32_t size = r16(dm + 36), extra = r16(dm + 38);
    if (size + extra + PC_IMAGE_BYTES != n)
      return 15;
    unsigned char w[4160];
    uint32_t wn = wide(w, dm, n);
    if (!wn)
      return 17;
    const unsigned char *c = dm + size + extra;
    uint32_t x = rd(c + 0x104), y = rd(c + 0x108), dx = rd(c + 0x11c),
             dy = rd(c + 0x120);
    uint64_t row = ((uint64_t)x * 3 + 3) & ~UINT64_C(3);
    uint32_t accepted = x && y && y <= INT32_MAX && row <= INT32_MAX &&
                        row * y <= UINT32_MAX && dx && dx <= 65535 && dy &&
                        dy <= 65535;
    struct pd_config parsed;
    if (pd_parse_devmode(w, wn, 0, &parsed) != accepted)
      return 18;
    if (accepted) {
      const struct pd_gdiinfo *g = &parsed.caps;
      if (parsed.width != x || parsed.height != y || parsed.dpi_x != dx ||
          parsed.dpi_y != dy || parsed.private_offset != extra ||
          parsed.dm_bytes != wn || parsed.marker != rd(c) ||
          g->ulHorzSize != rd(c + 0xfc) || g->ulVertSize != rd(c + 0x100) ||
          (uint32_t)g->szlPhysSize.cx != rd(c + 0x10c) ||
          (uint32_t)g->szlPhysSize.cy != rd(c + 0x110) ||
          (uint32_t)g->ptlPhysOffset.x != rd(c + 0x114) ||
          (uint32_t)g->ptlPhysOffset.y != rd(c + 0x118) ||
          g->ulAspectX != rd(c + 0x124) || g->ulAspectY != rd(c + 0x128) ||
          g->ulAspectXY != rd(c + 0x12c))
        return 19;
      bridges++;
    } else
      refused++;
    memcpy(storage + 33, before, n);
    if (pc_build(storage + 33, n, &pc) != value ||
        !same(storage + 33, after, n, index))
      return 20;
    unaligned++;
    if (index == 0) {
      for (uint32_t trim = 0; trim < n; trim++) {
        unsigned char *cut = malloc(trim ? trim : 1);
        if (!cut)
          return 21;
        memcpy(cut, before, trim);
        if (pc_build(cut, trim, &pc) || !same(cut, before, trim, index))
          return 22;
        free(cut);
        bounds++;
      }
      if (pc_build(NULL, n, &pc) || pc_build(dm, n, NULL))
        return 23;
      uint32_t token = pc.mode_token;
      pc.mode_token = UINT32_MAX;
      memcpy(dm, before, n);
      if (pc_build(dm, n, &pc) || !same(dm, before, n, index))
        return 24;
      pc.mode_token = token;
      bounds += 3;
    }
    cases++;
  }
  if (off != (uint32_t)length)
    return 16;
  free(data);
  printf("{\"result\":\"passed\",\"original_cases\":%u,\"complete_context_"
         "images\":%u,\"unaligned_images\":%u,\"PDEV_bridges\":%u,\"PDEV_"
         "refused\":%u,\"bounds\":%u}\n",
         count, cases, unaligned, bridges, refused, bounds);
  return 0;
}
