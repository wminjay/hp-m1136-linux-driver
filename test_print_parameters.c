/* SPDX-License-Identifier: GPL-2.0-or-later. Original fixture differential client. */
#include "print_ddi_internal.h"
#include "print_parameters.h"
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint32_t rd(const unsigned char *p) {
  return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}
static void wr(unsigned char *p, uint32_t v) {
  for (uint32_t i = 0; i < 4; i++)
    p[i] = (unsigned char)(v >> (8 * i));
}
static int32_t si(uint32_t n) {
  return n <= INT32_MAX ? (int32_t)n : (int32_t)((int64_t)n - INT64_C(4294967296));
}
static uint32_t paper_size(void *context, int32_t id, struct pp_paper *out) {
  (void)context;
  if (id != 1 && id != 9)
    return 0;
  *out = id == 1 ? (struct pp_paper){1, 850, 1100, 4} : (struct pp_paper){9, 2100, 2970, 2};
  return 1;
}
const struct pd_services *pd_default_services(void) { return NULL; }
static void wide(unsigned char *w, const unsigned char *a) {
  memset(w, 0, 1244);
  for (uint32_t i = 0; i < 32; i++)
    w[i * 2] = a[i];
  memcpy(w + 64, a + 32, 38);
  for (uint32_t i = 0; i < 32; i++)
    w[102 + i * 2] = a[70 + i];
  memcpy(w + 166, a + 102, 54);
  w[68] = 220;
  w[69] = 0;
  memcpy(w + 220, a + 156, 1024);
}
static int same(const void *a, const void *b, uint32_t n, uint32_t row, const char *part) {
  if (!memcmp(a, b, n))
    return 1;
  for (uint32_t i = 0; i < n; i++)
    if (((const unsigned char *)a)[i] != ((const unsigned char *)b)[i]) {
      fprintf(stderr, "row %u %s byte %u: actual %02x expected %02x\n", row, part, i,
              ((const unsigned char *)a)[i], ((const unsigned char *)b)[i]);
      break;
    }
  return 0;
}
int main(int argc, char **argv) {
  if (argc != 2)
    return 2;
  FILE *f = fopen(argv[1], "rb");
  if (!f)
    return 3;
  if (fseek(f, 0, SEEK_END))
    return 4;
  long size = ftell(f);
  if (size < 20 || size > 4 * 1024 * 1024)
    return 5;
  rewind(f);
  unsigned char *file = malloc((size_t)size);
  if (!file || fread(file, 1, (size_t)size, f) != (size_t)size)
    return 6;
  fclose(f);
  if (memcmp(file, "PPREF01\0", 8))
    return 7;
  uint32_t expected[3] = {rd(file + 8), rd(file + 12), rd(file + 16)}, counts[3] = {0}, offset = 20,
           row = 0, bridges = 0, rejections = 0;
  while (offset < (uint32_t)size) {
    if ((uint32_t)size - offset < 20)
      return 8;
    uint32_t kind = rd(file + offset), returned = rd(file + offset + 4), cn = rd(file + offset + 8),
             before = rd(file + offset + 12), after = rd(file + offset + 16);
    offset += 20;
    if (kind > 2 || cn + before + after > (uint32_t)size - offset)
      return 9;
    const unsigned char *cfg = file + offset, *in = cfg + cn, *wanted = in + before;
    offset += cn + before + after;
    if (kind < 2) {
      if (cn < 56 || before != 1180 || after != 1180)
        return 10;
      struct pp_profile p;
      memset(&p, 0, sizeof(p));
      p.bin_count = rd(cfg);
      p.paper_count = rd(cfg + 4);
      p.resolution_count = rd(cfg + 8);
      p.measure = si(rd(cfg + 12));
      p.country = si(rd(cfg + 16));
      p.measure_available = rd(cfg + 20);
      p.country_available = rd(cfg + 24);
      p.paper = si(rd(cfg + 28));
      p.has_paper = rd(cfg + 32);
      p.x = si(rd(cfg + 36));
      p.y = si(rd(cfg + 40));
      p.has_x = rd(cfg + 44);
      p.has_y = rd(cfg + 48);
      p.fallback_x = si(rd(cfg + 52));
      p.paper_size = paper_size;
      if (p.bin_count > 50 || p.paper_count > 128 || p.resolution_count > 21 ||
          cn != 56 + 4 * (p.bin_count + p.paper_count + p.resolution_count * 2))
        return 11;
      int32_t bins[50], papers[128];
      struct pp_resolution resolutions[21];
      uint32_t pos = 56;
      for (uint32_t i = 0; i < p.bin_count; i++, pos += 4)
        bins[i] = si(rd(cfg + pos));
      p.bins = bins;
      for (uint32_t i = 0; i < p.paper_count; i++, pos += 4)
        papers[i] = si(rd(cfg + pos));
      p.papers = papers;
      for (uint32_t i = 0; i < p.resolution_count; i++, pos += 8)
        resolutions[i] = (struct pp_resolution){si(rd(cfg + pos)), si(rd(cfg + pos + 4))};
      p.resolutions = resolutions;
      unsigned char storage[1244 + 64], output[1244];
      memset(storage, 0xa5, sizeof(storage));
      unsigned char *dm = storage + 32;
      for (uint32_t layout = 0; layout < 2; layout++) {
        uint32_t n = layout ? 1244 : 1180;
        if (layout) {
          wide(dm, in);
          wide(output, wanted);
        } else {
          memcpy(dm, in, n);
          memcpy(output, wanted, n);
        }
        uint32_t ok = kind ? pp_validate(dm, n, layout, &p) : pp_defaults(dm, n, layout, &p);
        if (!ok || (kind ? returned != 1 : returned != 0x134) ||
            !same(dm, output, n, row, layout ? "W mode" : "A mode"))
          return 12;
        for (uint32_t i = 0; i < 32; i++)
          if (storage[i] != 0xa5 || storage[1244 + 32 + i] != 0xa5)
            return 13;
        for (uint32_t i = n; i < 1244; i++)
          if (dm[i] != 0xa5)
            return 13;
        counts[kind]++;
      }
    } else {
      if (cn != 60 || before != 52 || after != 52)
        return 14;
      struct pp_paper paper = {si(rd(cfg + 16)), si(rd(cfg + 20)), si(rd(cfg + 24)),
                               si(rd(cfg + 28))};
      int32_t area[6];
      for (uint32_t i = 0; i < 6; i++)
        area[i] = si(rd(cfg + 32 + i * 4));
      struct pp_dimensions d;
      memcpy(&d, in, 52);
      uint32_t ok = pp_dimensions(&d, si(rd(cfg)), si(rd(cfg + 4)), si(rd(cfg + 8)), &paper, area,
                                  si(rd(cfg + 12)));
      if (ok != returned || !same(&d, wanted, 52, row, "dimensions"))
        return 15;
      counts[2]++;
      if (ok) {
        unsigned char dm[220 + 0x600], snapshot[sizeof(dm)];
        memset(dm, 0, sizeof(dm));
        dm[68] = 220;
        dm[71] = 6;
        wr(dm + 220 + 0x174, 0x200);
        wr(dm + 220 + 0x200, 0x600);
        memcpy(snapshot, dm, sizeof(dm));
        uint32_t applied = pp_apply_dimensions(dm, sizeof(dm), &d);
        struct pd_config config;
        if (applied) {
          if (!pd_parse_devmode(dm, sizeof(dm), 0, &config) ||
              config.width != (uint32_t)d.pixels_x || config.height != (uint32_t)d.pixels_y ||
              config.dpi_x != (uint32_t)d.dpi_x || config.dpi_y != (uint32_t)d.dpi_y ||
              config.caps.ulAspectXY != (uint32_t)d.aspect_diagonal ||
              config.caps.ulHorzSize != (uint32_t)d.mm_x ||
              config.caps.ulVertSize != (uint32_t)d.mm_y ||
              config.caps.ptlPhysOffset.x != d.offset_x ||
              config.caps.ptlPhysOffset.y != d.offset_y ||
              config.caps.szlPhysSize.cx != d.physical_x ||
              config.caps.szlPhysSize.cy != d.physical_y)
            return 16;
          bridges++;
        } else {
          if (!same(dm, snapshot, sizeof(dm), row, "rejected patch"))
            return 17;
          rejections++;
        }
      }
    }
    row++;
  }
  if (counts[0] != expected[0] * 2 || counts[1] != expected[1] * 2 || counts[2] != expected[2])
    return 18;
  unsigned char dm[1756], copy[1756];
  memset(dm, 0, sizeof(dm));
  dm[68] = 220;
  dm[71] = 6;
  wr(dm + 220 + 0x174, 0x200);
  wr(dm + 220 + 0x200, 0x600);
  memcpy(copy, dm, sizeof(dm));
  struct pp_dimensions d = {210, 297, 4960, 7008, 4961, 7016, 12, 16, 600, 600, 100, 100, 141};
  uint32_t faults = 0;
  for (uint32_t i = 0; i < 10; i++) {
    struct pp_dimensions bad = d;
    memcpy(dm, copy, sizeof(dm));
    if (i == 0)
      bad.pixels_x = 0;
    else if (i == 1)
      bad.pixels_y = -1;
    else if (i == 2)
      bad.dpi_x = 0;
    else if (i == 3)
      bad.dpi_y = 65536;
    else if (i == 4)
      bad.pixels_x = INT32_MAX;
    else if (i == 5)
      bad.pixels_y = INT32_MAX;
    else if (i == 6)
      wr(dm + 220 + 0x174, 0xffff);
    else if (i == 7)
      wr(dm + 220 + 0x200, 0x799);
    else if (i == 8)
      dm[71] = 1;
    else
      wr(dm + 220 + 0x174, 0x177);
    unsigned char saved[sizeof(dm)];
    memcpy(saved, dm, sizeof(dm));
    if (pp_apply_dimensions(dm, sizeof(dm), &bad) || memcmp(dm, saved, sizeof(dm)))
      return 19;
    faults++;
  }
  struct pp_profile p;
  memset(&p, 0, sizeof(p));
  p.bin_count = 51;
  if (pp_validate(copy, sizeof(copy), PP_UNICODE, &p) ||
      pp_defaults(copy, sizeof(copy), PP_UNICODE, &p))
    return 20;
  faults += 2;
  if (pp_dimensions(&d, 0, 600, 0, &(struct pp_paper){9, 2100, 2970, 2},
                    (int32_t[]){0, 0, 0, 0, 2100, 2970}, 0) ||
      pp_apply_dimensions(copy, 70, &d))
    return 21;
  faults += 2;
  for (uint32_t i = 0; i < 12; i++) {
    memset(&p, 0, sizeof(p));
    memcpy(dm, copy, sizeof(dm));
    uint32_t bytes = sizeof(dm), layout = PP_UNICODE;
    if (i == 0)
      bytes = 39;
    else if (i == 1)
      bytes = 71;
    else if (i == 2) {
      dm[68] = 90;
      dm[69] = 0;
    } else if (i == 3) {
      dm[68] = 255;
      dm[69] = 255;
    } else if (i == 4) {
      dm[70] = 255;
      dm[71] = 255;
    } else if (i == 5) {
      dm[70] = 0x57;
      dm[71] = 1;
    } else if (i == 6)
      layout = 2;
    else if (i == 7)
      p.bin_count = 1;
    else if (i == 8)
      p.paper_count = 1;
    else if (i == 9)
      p.resolution_count = 1;
    else if (i == 10)
      p.paper_count = 129;
    else
      p.resolution_count = 22;
    unsigned char saved[sizeof(dm)];
    memcpy(saved, dm, sizeof(dm));
    if (pp_validate(dm, bytes, layout, &p) || memcmp(saved, dm, sizeof(dm)) ||
        pp_defaults(dm, bytes, layout, &p) || memcmp(saved, dm, sizeof(dm)))
      return 22;
    faults += 2;
  }
  memset(&p, 0, sizeof(p));
  memcpy(dm, copy, sizeof(dm));
  int32_t ids[] = {1, 9};
  p.paper_count = 2;
  p.papers = ids;
  dm[78] = 5;
  dm[79] = 0; /* unsupported paper; no fallback callback */
  if (pp_validate(dm, sizeof(dm), PP_UNICODE, &p))
    return 23;
  faults++;
  memcpy(dm, copy, sizeof(dm));
  if (pp_apply_dimensions(dm, sizeof(dm), (const struct pp_dimensions *)(dm + 224)))
    return 24;
  faults++;
  free(file);
  printf("{\"result\":\"passed\",\"defaults\":%u,\"validation\":%u,\"dimensions\":%u,\"PDEV_"
         "bridges\":%u,\"geometry_rejections\":%u,\"faults\":%u}\n",
         counts[0], counts[1], counts[2], bridges, rejections, faults);
  return 0;
}
