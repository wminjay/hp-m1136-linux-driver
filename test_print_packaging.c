/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_ddi_internal.h"
#include "print_packaging.h"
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
const struct pd_services *pd_default_services(void) { return NULL; }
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

struct backend {
  uint32_t controls[10], expected[8], actual[8];
  const unsigned char *fallback;
  uint32_t fallback_bytes;
  unsigned char *blocks[2];
  uint32_t block_bytes[2];
};
static unsigned char *allocate(void *context, uint32_t kind, uint32_t bytes) {
  struct backend *b = context;
  if (kind > 1 || b->blocks[kind])
    abort();
  b->actual[3 + kind]++;
  if (b->controls[7 + kind])
    return NULL;
  b->blocks[kind] = calloc(bytes ? bytes : 1, 1);
  b->block_bytes[kind] = bytes;
  return b->blocks[kind];
}
static uint32_t release(void *context, uint32_t kind, unsigned char *p) {
  struct backend *b = context;
  if (kind > 1 || b->blocks[kind] != p)
    abort();
  b->actual[5 + kind]++;
  if (kind == PM_OUTPUT && b->controls[9])
    return 0;
  free(p);
  b->blocks[kind] = NULL;
  return 1;
}
static uint32_t begin(void *context) {
  struct backend *b = context;
  b->actual[0]++;
  return b->controls[4];
}
static void end(void *context) {
  struct backend *b = context;
  b->actual[1]++;
}
static int32_t defaults(void *context, const uint16_t *name, unsigned char *out,
                        uint32_t bytes) {
  (void)name;
  struct backend *b = context;
  b->actual[2]++;
  if (!out)
    return b->controls[5] == UINT32_MAX ? (int32_t)b->fallback_bytes
                                        : si(b->controls[5]);
  if (b->controls[6] == 1) {
    if (bytes < b->fallback_bytes)
      abort();
    memcpy(out, b->fallback, b->fallback_bytes);
  }
  return si(b->controls[6]);
}
static uint32_t codepoint(uint32_t v) {
  static const uint16_t special[32] = {
      0x20ac, 0xfffd, 0x201a, 0x192,  0x201e, 0x2026, 0x2020, 0x2021,
      0x2c6,  0x2030, 0x160,  0x2039, 0x152,  0xfffd, 0x17d,  0xfffd,
      0xfffd, 0x2018, 0x2019, 0x201c, 0x201d, 0x2022, 0x2013, 0x2014,
      0x2dc,  0x2122, 0x161,  0x203a, 0x153,  0xfffd, 0x17e,  0x178};
  return v >= 128 && v < 160 ? special[v - 128] : v;
}
static uint32_t text(void *context, uint32_t to_wide, const unsigned char *in,
                     uint32_t available, unsigned char *out,
                     uint32_t capacity) {
  (void)context;
  unsigned char buffer[2048];
  uint32_t n = 0, unit = to_wide ? 1 : 2;
  int terminated = 0;
  for (uint32_t i = 0; i + unit <= available && n < 1024; i += unit) {
    uint32_t c = to_wide ? in[i] : r16(in + i);
    if (to_wide)
      c = codepoint(c);
    if (to_wide) {
      buffer[n * 2] = (unsigned char)c;
      buffer[n * 2 + 1] = (unsigned char)(c >> 8);
    } else {
      uint32_t v = '?';
      for (uint32_t j = 0; j < 256; j++)
        if (codepoint(j) == c && c != 0xfffd) {
          v = j;
          break;
        }
      buffer[n] = (unsigned char)v;
    }
    n++;
    if (!c) {
      terminated = 1;
      break;
    }
  }
  if (!terminated || n > capacity)
    return 0;
  memcpy(out, buffer, n * (to_wide ? 2 : 1));
  return n;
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
  if (memcmp(data, "PMREF01\0", 8))
    return 7;
  uint32_t count = rd(data + 8), off = 12, cases = 0, bridges = 0, refused = 0,
           posts = 0, converters = 0, bounds = 0, faults = 0;
  for (uint32_t index = 0; index < count; index++) {
    if ((uint32_t)length - off < 32)
      return 8;
    const unsigned char *h = data + off;
    uint32_t value = rd(h + 4), cn = rd(h + 8), n = rd(h + 12), fn = rd(h + 16),
             pn = rd(h + 20), gn = rd(h + 24), hn = rd(h + 28);
    off += 32;
    if (rd(h) != index || cn < 56 || n > 4096 ||
        cn + n * 2 + fn + pn + gn + hn > (uint32_t)length - off)
      return 9;
    const unsigned char *cfg = data + off, *before = cfg + cn,
                        *after = before + n, *fallback = after + n,
                        *packed = fallback + fn, *caps = packed + pn,
                        *helpers = caps + gn;
    off += cn + n * 2 + fn + pn + gn + hn;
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
        cn - pos != 4 * (gm.field_count + gm.media_count + gm.nup_count + 53))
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
    pc.mode_token = 0x20140000;
    pc.version_present = e[0];
    for (uint32_t i = 0; i < 4; i++)
      pc.version[i] = e[1 + i];
    pc.process_id = e[5];
    pc.object_rotation = e[6];
    for (uint32_t i = 0; i < 6; i++)
      pc.profile_values[i] = e[8 + i];
    pc.paper_area = paper_area;

    struct backend backend = {0};
    for (uint32_t i = 0; i < 10; i++, pos += 4)
      backend.controls[i] = rd(cfg + pos);
    for (uint32_t i = 0; i < 8; i++, pos += 4)
      backend.expected[i] = rd(cfg + pos);
    uint32_t fault_pc = rd(cfg + pos);
    pos += 4;
    if (fault_pc) {
      if ((fault_pc != 0x1105f52a && fault_pc != 0x1105f5d0) || value || pn)
        return 43;
      faults++;
    }
    if (pos != cn || fn > 4096 || pn > 4096 || (gn && gn != 304))
      return 21;
    backend.fallback = fallback;
    backend.fallback_bytes = fn;
    struct pm_services services = {&backend, &pc, allocate, release,
                                   begin,    end, defaults, text};
    if (hn) {
      uint32_t an = n - 64;
      if (hn != an + 3 * n)
        return 22;
      unsigned char a[4096], w[4096];
      memset(a, 0xa5, sizeof(a));
      memset(w, 0x5a, sizeof(w));
      struct pm_buffer converted;
      if (!pm_convert(before, n, PP_UNICODE, a, sizeof(a), &services,
                      &converted) ||
          converted.bytes != an || !same(a, helpers, an, index))
        return 23;
      if (!pm_convert(a, an, PP_ANSI, w, sizeof(w), &services, &converted) ||
          converted.bytes != n || !same(w, helpers + an, n, index))
        return 24;
      uint32_t saved = backend.controls[7];
      backend.controls[7] = 0;
      if (!pm_convert(before, n, PP_UNICODE, NULL, 0, &services, &converted) ||
          converted.capacity != n || converted.bytes != an ||
          converted.allocation != 1 ||
          !same(converted.data, helpers + an + n, n, index))
        return 25;
      release(&backend, PM_LOCAL, converted.data);
      if (!pm_convert(a, an, PP_ANSI, NULL, 0, &services, &converted) ||
          converted.capacity != n || converted.bytes != n ||
          !same(converted.data, helpers + an + n * 2, n, index))
        return 26;
      release(&backend, PM_LOCAL, converted.data);
      backend.controls[7] = saved;
      memset(backend.actual, 0, sizeof(backend.actual));
      converters += 4;
    }
    unsigned char storage[4096 + 64];
    memset(storage, 0xa5, sizeof(storage));
    memcpy(storage + 32, before, n);
    struct pm_request request = {
        backend.controls[0],
        backend.controls[1],
        backend.controls[2],
        NULL,
        backend.controls[3] == 1
            ? storage + 32
            : (unsigned char *)(uintptr_t)backend.controls[3],
        n};
    struct pm_buffer output = {(unsigned char *)(uintptr_t)0x11223344,
                               0x55667788, 0x99aabbcc, 0xddeeff00},
                     saved = output;
    uint32_t returned = pm_event(&request, &services, &output);
    if (returned != value || !same(storage + 32, after, n, index)) {
      fprintf(stderr, "return %u != %u\n", returned, value);
      return 27;
    }
    for (uint32_t i = 0; i < 32; i++)
      if (storage[i] != 0xa5 || storage[32 + n + i] != 0xa5)
        return 28;
    if (!value) {
      if (output.data != saved.data || output.bytes != saved.bytes ||
          output.capacity != saved.capacity ||
          output.allocation != saved.allocation)
        return 29;
    } else {
      if (output.bytes != pn || output.capacity != pn ||
          output.allocation != 2 || !same(output.data, packed, pn, index))
        return 30;
      struct pd_config parsed;
      uint32_t ps = r16(packed + 68), extra = r16(packed + 70),
               offset = rd(packed + ps + 0x174);
      const unsigned char *c = packed + ps + offset;
      uint32_t x = rd(c + 0x104), y = rd(c + 0x108), dx = rd(c + 0x11c),
               dy = rd(c + 0x120);
      uint64_t stride = ((uint64_t)x * 3 + 3) & ~UINT64_C(3);
      uint32_t accepted = x && y && y <= INT32_MAX && stride <= INT32_MAX &&
                          stride * y <= UINT32_MAX && dx && dx <= 65535 && dy &&
                          dy <= 65535;
      if (extra - offset != PC_IMAGE_BYTES ||
          pd_parse_devmode(output.data, pn, 0, &parsed) != accepted)
        return 31;
      if (accepted) {
        if (!same((const unsigned char *)&parsed.caps, caps, 280, index))
          return 32;
        bridges++;
      } else
        refused++;
      request.event = 2;
      request.mode = output.data;
      if (pm_event(&request, &services, NULL) != 1)
        return 33;
      request.event = 4;
      request.mode = NULL;
      if (pm_event(&request, &services, NULL) != 1)
        return 34;
      request.event = 2;
      request.mode = (unsigned char *)(uintptr_t)2;
      if (pm_event(&request, &services, NULL) != 0)
        return 35;
      posts += 3;
    }
    backend.actual[7] =
        (backend.blocks[0] != NULL) + (backend.blocks[1] != NULL);
    if (!same((const unsigned char *)backend.actual,
              (const unsigned char *)backend.expected, 32, index))
      return 36;
    for (uint32_t i = 0; i < 2; i++)
      if (backend.blocks[i])
        free(backend.blocks[i]);
    if (!index) {
      unsigned char guard[4096];
      memset(guard, 0xa5, sizeof(guard));
      struct pm_buffer converted;
      for (uint32_t trim = 0; trim < n; trim++) {
        unsigned char *cut = malloc(trim ? trim : 1);
        if (!cut)
          return 39;
        memcpy(cut, before, trim);
        if (pm_convert(cut, trim, PP_UNICODE, guard, sizeof(guard), &services,
                       &converted))
          return 40;
        free(cut);
        bounds++;
      }
      for (uint32_t trim = 0; trim < n - 64; trim++) {
        if (pm_convert(before, n, PP_UNICODE, guard, trim, &services,
                       &converted))
          return 41;
        bounds++;
      }
      for (uint32_t j = 0; j < sizeof(guard); j++)
        if (guard[j] != 0xa5)
          return 42;
    }
    cases++;
  }
  if (off != (uint32_t)length)
    return 37;
  unsigned char zero[72] = {0}, destination[80], preserved[80];
  memset(destination, 0xa5, sizeof(destination));
  memcpy(preserved, destination, sizeof(destination));
  struct pm_buffer result;
  for (uint32_t layout = 0; layout < 2; layout++)
    if (!pm_convert(zero, sizeof(zero), layout, destination,
                    sizeof(destination), NULL, &result) ||
        result.bytes || memcmp(destination, preserved, sizeof(destination)))
      return 38;
  free(data);
  printf("{\"result\":\"passed\",\"original_cases\":%u,\"events\":%u,\"post_"
         "events\":%u,\"converter_cases\":%u,\"PDEV_bridges\":%u,\"PDEV_"
         "refused\":%u,\"zero_size_contracts\":2,\"bounds\":%u,\"original_"
         "faults\":%u}\n",
         count, cases, posts, converters, bridges, refused, bounds, faults);
  return 0;
}
