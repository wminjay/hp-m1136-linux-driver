/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_ddi_internal.h"
#include "print_devparams.h"
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
struct paper_rows {
  int32_t row[3][10];
  uint32_t size_calls, area_calls;
};
static uint32_t rd(const unsigned char *p) {
  return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}
static int32_t si(uint32_t n) {
  return n <= INT32_MAX ? (int32_t)n : (int32_t)((int64_t)n - INT64_C(4294967296));
}
static void wr(unsigned char *p, uint32_t n) {
  for (uint32_t i = 0; i < 4; i++)
    p[i] = (unsigned char)(n >> (8 * i));
}
static uint32_t paper_size(void *ctx, int32_t id, struct pp_paper *p) {
  struct paper_rows *r = ctx;
  r->size_calls++;
  for (uint32_t i = 0; i < 3; i++)
    if (r->row[i][0] == id) {
      *p = (struct pp_paper){r->row[i][0], r->row[i][1], r->row[i][2], r->row[i][3]};
      return 1;
    }
  return 0;
}
static uint32_t paper_area(void *ctx, int32_t id, uint32_t orientation, int32_t *area,
                           struct pp_paper *p) {
  struct paper_rows *r = ctx;
  r->area_calls++;
  if (orientation != 1)
    return 0;
  for (uint32_t i = 0; i < 3; i++)
    if (r->row[i][0] == id) {
      memcpy(area, r->row[i] + 4, 24);
      *p = (struct pp_paper){r->row[i][0], r->row[i][1], r->row[i][2], r->row[i][3]};
      return 1;
    }
  return 0;
}
static uint32_t fail_size(void *ctx, int32_t id, struct pp_paper *paper) {
  (void)ctx;
  (void)id;
  (void)paper;
  return 0;
}
static uint32_t fail_area(void *ctx, int32_t id, uint32_t orientation, int32_t *area,
                          struct pp_paper *paper) {
  (void)ctx;
  (void)id;
  (void)orientation;
  (void)area;
  (void)paper;
  return 0;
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
static int same(const void *a, const void *b, uint32_t bytes, uint32_t index, const char *name) {
  for (uint32_t i = 0; i < bytes; i++)
    if (((const unsigned char *)a)[i] != ((const unsigned char *)b)[i]) {
      fprintf(stderr, "case %u %s byte %u: %02x != %02x\n", index, name, i,
              ((const unsigned char *)a)[i], ((const unsigned char *)b)[i]);
      return 0;
    }
  return 1;
}
static void state_decode(struct dp_state *s, const unsigned char *p) {
  uint32_t values[27];
  for (uint32_t i = 0; i < 27; i++)
    values[i] = rd(p + i * 4);
  memcpy(s, values, 108);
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
  if (size < 12 || size > 4 * 1024 * 1024)
    return 5;
  rewind(f);
  unsigned char *bytes = malloc((size_t)size);
  if (!bytes || fread(bytes, 1, (size_t)size, f) != (size_t)size)
    return 6;
  fclose(f);
  if (memcmp(bytes, "DPREF01\0", 8))
    return 7;
  uint32_t count = rd(bytes + 8), offset = 12, cases = 0, absent = 0, bridges = 0, refused = 0,
           zero_geometry = 0;
  for (uint32_t index = 0; index < count; index++) {
    if ((uint32_t)size - offset < 20)
      return 8;
    const unsigned char *head = bytes + offset;
    uint32_t expected = rd(head + 4), cn = rd(head + 8), mn = rd(head + 12), sn = rd(head + 16);
    offset += 20;
    if (rd(head) != index || mn != 1180 || sn != 108 || cn < 56 ||
        cn + mn * 2 + sn * 2 > (uint32_t)size - offset)
      return 9;
    const unsigned char *cfg = bytes + offset, *dm_before = cfg + cn, *dm_after = dm_before + mn,
                        *s_before = dm_after + mn, *s_after = s_before + sn;
    offset += cn + mn * 2 + sn * 2;
    struct pp_profile profile;
    memset(&profile, 0, sizeof(profile));
    profile.bin_count = rd(cfg);
    profile.paper_count = rd(cfg + 4);
    profile.resolution_count = rd(cfg + 8);
    if (profile.bin_count > 50 || profile.paper_count > 128 || profile.resolution_count > 21 ||
        cn !=
            56 + 4 * (profile.bin_count + profile.paper_count + profile.resolution_count * 2 + 50))
      return 10;
    profile.measure = si(rd(cfg + 12));
    profile.country = si(rd(cfg + 16));
    profile.measure_available = rd(cfg + 20);
    profile.country_available = rd(cfg + 24);
    profile.paper = si(rd(cfg + 28));
    profile.has_paper = rd(cfg + 32);
    profile.x = si(rd(cfg + 36));
    profile.y = si(rd(cfg + 40));
    profile.has_x = rd(cfg + 44);
    profile.has_y = rd(cfg + 48);
    profile.fallback_x = si(rd(cfg + 52));
    int32_t bins[50], papers[128];
    struct pp_resolution resolutions[21];
    uint32_t pos = 56;
    for (uint32_t i = 0; i < profile.bin_count; i++, pos += 4)
      bins[i] = si(rd(cfg + pos));
    profile.bins = bins;
    for (uint32_t i = 0; i < profile.paper_count; i++, pos += 4)
      papers[i] = si(rd(cfg + pos));
    profile.papers = papers;
    for (uint32_t i = 0; i < profile.resolution_count; i++, pos += 8)
      resolutions[i] = (struct pp_resolution){si(rd(cfg + pos)), si(rd(cfg + pos + 4))};
    profile.resolutions = resolutions;
    uint32_t c[20];
    for (uint32_t i = 0; i < 20; i++, pos += 4)
      c[i] = rd(cfg + pos);
    struct paper_rows rows;
    memset(&rows, 0, sizeof(rows));
    for (uint32_t i = 0; i < 3; i++)
      for (uint32_t j = 0; j < 10; j++, pos += 4)
        rows.row[i][j] = si(rd(cfg + pos));
    profile.paper_size = paper_size;
    profile.context = &rows;
    struct dp_source source;
    memset(&source, 0, sizeof(source));
    source.validation = &profile;
    source.printer_present = c[0];
    source.default_dpi = si(c[1]);
    source.printer_flags = c[2];
    source.rotate_able = si(c[3]);
    source.copy_able = si(c[4]);
    source.sspr = si(c[5]);
    source.duplex_mode = si(c[6]);
    source.auto_duplex = si(c[7]);
    source.manual_duplex = si(c[8]);
    source.data_present = c[9];
    source.courier_dark = si(c[10]);
    source.context_1ac = c[11];
    source.context_1b8 = c[12];
    source.duplex_record_present = c[13];
    source.duplex_record_18 = c[14];
    source.margin_units = si(c[15]);
    for (uint32_t i = 0; i < 4; i++)
      source.margins[i] = si(c[16 + i]);
    source.context = &rows;
    source.paper_area = paper_area;
    struct dp_state before, after;
    state_decode(&before, s_before);
    state_decode(&after, s_after);
    for (uint32_t layout = 0; layout < 2; layout++) {
      unsigned char store[1244 + 64], wanted[1244];
      memset(store, 0xa5, sizeof(store));
      unsigned char *mode = store + 32;
      uint32_t n = layout ? 1244 : 1180;
      struct dp_state state = before;
      if (layout) {
        wide(mode, dm_before);
        wide(wanted, dm_after);
      } else {
        memcpy(mode, dm_before, n);
        memcpy(wanted, dm_after, n);
      }
      uint32_t result = dp_run(mode, n, layout, &state, &source);
      if (result != expected || !same(mode, wanted, n, index, layout ? "W mode" : "A mode") ||
          !same(&state, &after, sizeof(state), index, "state"))
        return 11;
      for (uint32_t i = 0; i < 32; i++)
        if (store[i] != 0xa5 || store[1244 + 32 + i] != 0xa5)
          return 12;
      for (uint32_t i = n; i < 1244; i++)
        if (mode[i] != 0xa5)
          return 12;
      if (!source.printer_present) {
        if (rows.size_calls || rows.area_calls)
          return 13;
        absent++;
      }
      if (source.printer_present && !result)
        zero_geometry++;
      if (layout && result) {
        unsigned char carrier[220 + 0x600];
        memset(carrier, 0, sizeof(carrier));
        memcpy(carrier, mode, n);
        carrier[70] = 0;
        carrier[71] = 6;
        wr(carrier + 220 + 0x174, 0x400);
        wr(carrier + 220 + 0x400, 0x600);
        if (pp_apply_dimensions(carrier, sizeof(carrier), &state.dimensions)) {
          struct pd_config config;
          if (!pd_parse_devmode(carrier, sizeof(carrier), 0, &config) ||
              config.width != (uint32_t)state.dimensions.pixels_x ||
              config.height != (uint32_t)state.dimensions.pixels_y ||
              config.dpi_x != (uint32_t)state.dimensions.dpi_x ||
              config.dpi_y != (uint32_t)state.dimensions.dpi_y ||
              config.flags != rd(mode + 220 + 0xa0))
            return 14;
          bridges++;
        } else
          refused++;
      }
      cases++;
    }
  }
  if (offset != (uint32_t)size)
    return 15;
  unsigned char mode[1244];
  memset(mode, 0, sizeof(mode));
  mode[68] = 220;
  mode[71] = 4;
  struct dp_state state, snapshot;
  memset(&state, 0xa5, sizeof(state));
  snapshot = state;
  struct dp_source source;
  memset(&source, 0, sizeof(source));
  struct pp_profile profile;
  memset(&profile, 0, sizeof(profile));
  source.validation = &profile;
  uint32_t faults = 0;
  for (uint32_t i = 0; i < 6; i++) {
    memset(mode, 0, sizeof(mode));
    mode[68] = 220;
    mode[71] = 4;
    uint32_t n = i == 0 ? 71 : sizeof(mode), layout = i == 1 ? 2 : 1;
    unsigned char saved[sizeof(mode)];
    memcpy(saved, mode, sizeof(mode));
    if (i == 2)
      mode[71] = 1;
    if (i == 3) {
      profile.bin_count = 51;
      source.printer_present = 1;
    }
    if (i == 4) {
      source.printer_present = 0;
      profile.bin_count = 0;
    }
    if (i == 5) {
      source.printer_present = 1;
      mode[68] = 100;
    }
    memcpy(saved, mode, sizeof(mode));
    if (dp_run(mode, n, layout, &state, &source) || memcmp(saved, mode, sizeof(mode)) ||
        memcmp(&state, &snapshot, sizeof(state)))
      return 16;
    faults++;
  }
  for (uint32_t i = 0; i < 5; i++) {
    memset(mode, 0, sizeof(mode));
    mode[68] = 220;
    mode[71] = 4;
    mode[78] = 9;
    memset(&profile, 0, sizeof(profile));
    memset(&source, 0, sizeof(source));
    struct paper_rows rows = {{{9, 2100, 2970, 2, 9, 0, 41, 59, 2053, 2909}, {0}, {0}}, 0, 0};
    source.printer_present = 1;
    source.default_dpi = 600;
    source.validation = &profile;
    profile.context = &rows;
    profile.paper_size = paper_size;
    source.context = &rows;
    source.paper_area = paper_area;
    state = snapshot;
    if (i == 0)
      source.validation = NULL;
    else if (i == 1)
      profile.paper_size = NULL;
    else if (i == 2)
      profile.paper_size = fail_size;
    else if (i == 3)
      source.paper_area = NULL;
    else
      source.paper_area = fail_area;
    if (dp_run(mode, sizeof(mode), 1, &state, &source))
      return 17;
    faults++;
  }
  if (dp_run(mode, sizeof(mode), 1, (struct dp_state *)(mode + 224), &source))
    return 18;
  faults++;
  free(bytes);
  printf("{\"result\":\"passed\",\"original_cases\":%u,\"layout_calls\":%u,\"missing_printer\":%u,"
         "\"PDEV_bridges\":%u,\"geometry_rejections\":%u,\"zero_geometry\":%u,\"faults\":%u}\n",
         count, cases, absent, bridges, refused, zero_geometry, faults);
  return 0;
}
