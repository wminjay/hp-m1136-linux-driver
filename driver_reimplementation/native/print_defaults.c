/* SPDX-License-Identifier: GPL-2.0-or-later. Independent GC standard defaults.
 */
#include "print_defaults.h"
#include <limits.h>
struct field {
  uint32_t offset, value, key, type, alternate;
};
static const struct field fields[70] = {{0x802c, 1, 0xa38, 5, 0},
                                        {0x8030, 0, 0, 5, 0},
                                        {0x8032, 0, 0, 5, 0},
                                        {0x8034, 0, 0xa3a, 5, 0},
                                        {0x8036, 1, 0, 5, 0},
                                        {0x8038, 1, 0xa3b, 5, 0},
                                        {0x803a, 0xfffffffc, 0xa3c, 5, 0},
                                        {0x803c, 0, 0xa3d, 5, 0},
                                        {0x803e, 1, 0xa3e, 5, 0},
                                        {0x8040, 0, 0xa41, 5, 0},
                                        {0x8042, 0, 0xa49, 5, 0},
                                        {0x8028, 0, 0x49d9, 4, 0x303},
                                        {0x2c, 0, 0xa2c, 0, 0},
                                        {0x98, 1, 0xa40, 0, 0},
                                        {0xa0, 1050, 0xa37, 0, 0},
                                        {0xc4, 0, 0xa2e, 0, 0},
                                        {0x38, 1, 0xa30, 0, 0},
                                        {0x3c, 0, 0xa32, 0, 0},
                                        {0x40, 0, 0xa33, 0, 0},
                                        {0x44, 0, 0xa31, 0, 0},
                                        {0x48, 0, 0xa34, 0, 0},
                                        {0xa4, 0, 0xa46, 0, 0},
                                        {0xb8, 0, 0xa39, 0, 0},
                                        {0x4c, 1, 0xa35, 0, 0},
                                        {0x94, 0, 0xa3f, 0, 0},
                                        {0x9c, 1, 0xa42, 0, 0},
                                        {0xac, 0, 0xa44, 0, 0},
                                        {0xa8, 0, 0xa45, 0, 0},
                                        {0xc0, 1, 0xa7c, 0, 0},
                                        {0xe8, 0, 0xa6f, 0, 0},
                                        {0xec, 0, 0xa73, 0, 0},
                                        {0xf0, 0, 0xa7b, 0, 0},
                                        {0xf4, 0, 0xa43, 0, 0},
                                        {0xbc, 0, 0xa4a, 0, 0},
                                        {0xc8, 0, 0xa82, 1, 0},
                                        {0xcc, 0, 0xa83, 1, 0x808080},
                                        {0xd0, 0, 0xa84, 1, 0xff},
                                        {0xd4, 0, 0xa85, 1, 0xffff},
                                        {0xd8, 0, 0xa86, 1, 0xff00},
                                        {0xdc, 0, 0xa87, 1, 0xffff00},
                                        {0xe0, 0, 0xa88, 1, 0xff0000},
                                        {0xe4, 0, 0xa89, 1, 0xff00ff},
                                        {0xf8, 100, 0xa4b, 0, 0},
                                        {0xfc, 100, 0xa4c, 0, 0},
                                        {0x100, 0, 0xa4d, 0, 0},
                                        {0x104, 0, 0xa4e, 0, 0},
                                        {0x108, 0, 0xa4f, 0, 0},
                                        {0x10c, 0, 0xa50, 0, 0},
                                        {0x110, 0, 0xa51, 0, 0},
                                        {0x114, 0, 0xa8b, 0, 0},
                                        {0x118, 0, 0xa8c, 1, 0},
                                        {0x11c, 0, 0xa8d, 1, 0},
                                        {0x120, 0, 0xa8e, 1, 0},
                                        {0x124, 0, 0xa8f, 1, 0},
                                        {0x128, 0, 0xa90, 1, 0},
                                        {0x12c, 0, 0xa91, 1, 0},
                                        {0x130, 0, 0xa92, 0, 0},
                                        {0x134, 990, 0xa93, 0, 0},
                                        {0x138, 990, 0xa94, 0, 0},
                                        {0x13c, 0, 0xa95, 0, 0},
                                        {0x140, 0, 0xa98, 0, 0},
                                        {0x144, 0, 0xa96, 0, 0},
                                        {0x148, 0, 0xa97, 0, 0},
                                        {0x14c, 0, 0, 0, 0},
                                        {0x150, 0, 0xa99, 0, 0},
                                        {0x154, 0, 0xa9a, 0, 0},
                                        {0x15f, 0, 0xa9b, 6, 0},
                                        {0x15c, 0, 0xa9c, 6, 0},
                                        {0x15d, 0, 0xa9d, 6, 0},
                                        {0x15e, 0, 0xa9e, 6, 0}};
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
static int range(const void *p, uint32_t n) {
  return p && (uintptr_t)p <= UINTPTR_MAX - n;
}
static int string(const char *p, uint32_t n) {
  if (!p)
    return n == 0;
  if (!range(p, n))
    return 0;
  for (uint32_t i = 0; i < n; i++)
    if (!p[i])
      return 1;
  return 0;
}
static void name(unsigned char *d, const char *s) {
  uint32_t i = 0;
  for (; i < 31 && s[i]; i++)
    d[i] = (unsigned char)s[i];
  d[i] = 0;
}
uint32_t gs_sizeof(unsigned char *dm, uint32_t bytes, uint32_t present,
                   uint32_t major, uint32_t platform) {
  uint32_t size = 156, version = 0x401;
  if (present) {
    if (!platform) {
      size = 68;
      version = 0x30a;
    } else if (platform == 1 && major < 5) {
      size = 148;
      version = 0x400;
    } else if (platform == 2 && major < 4) {
      size = 124;
      version = 0x320;
    }
  }
  if (dm) {
    if (bytes < 40 || !range(dm, bytes))
      return 0;
    p16(dm + 36, size);
    p16(dm + 32, version);
  }
  return size;
}
static uint32_t number(const struct gs_source *s, uint32_t profile,
                       uint32_t key, uint32_t fallback) {
  return s->number ? s->number(s->context, profile, key, fallback) : fallback;
}
static uint32_t text(const struct gs_source *s, uint32_t profile, uint32_t key,
                     char *out, uint32_t capacity) {
  uint32_t n = 0;
  const char *v = s->text ? s->text(s->context, profile, key, &n) : NULL;
  if (!v || !range(v, n))
    n = 0;
  if (n >= capacity)
    n = capacity - 1;
  uint32_t i = 0;
  for (; i < n && v[i]; i++)
    out[i] = v[i];
  out[i] = 0;
  return i;
}
static int digit(unsigned char c) {
  return c >= '0' && c <= '9'   ? c - '0'
         : c >= 'A' && c <= 'F' ? c - 'A' + 10
         : c >= 'a' && c <= 'f' ? c - 'a' + 10
                                : -1;
}
static uint32_t integer(const char *p, uint32_t radix) {
  int unsigned_value = radix == 0;
  while (*p == ' ' || (*p >= 9 && *p <= 13))
    p++;
  int negative = *p == '-';
  if (*p == '-' || *p == '+')
    p++;
  if (!radix) {
    radix = *p == '0' ? 8 : 10;
    if (p[0] == '0' && (p[1] == 'x' || p[1] == 'X')) {
      radix = 16;
      p += 2;
    }
  }
  uint32_t value = 0, limit = unsigned_value ? UINT32_MAX
                              : negative     ? 0x80000000u
                                             : INT32_MAX;
  int overflow = 0;
  for (int d; (d = digit((unsigned char)*p)) >= 0 && (uint32_t)d < radix; p++) {
    if (value > (limit - (uint32_t)d) / radix)
      overflow = 1;
    if (!overflow)
      value = value * radix + (uint32_t)d;
  }
  if (overflow)
    return unsigned_value ? UINT32_MAX : negative ? 0x80000000u : INT32_MAX;
  return negative ? 0u - value : value;
}
static uint32_t mask(char *p) {
  uint32_t result = 0, count = 0;
  while (*p && count < 32) {
    char *end = p;
    while (*end && *end != ',')
      end++;
    char separator = *end;
    *end = 0;
    if (!*p)
      break;
    uint32_t bit = integer(p, 10) - 1u;
    if (bit < 32)
      result |= 1u << bit;
    count++;
    if (!separator)
      break;
    p = end + 1;
  }
  return result;
}
static void profile(unsigned char *dm, unsigned char *p, uint32_t pass,
                    const struct gs_source *s) {
  uint32_t which = pass;
  for (uint32_t i = 0; i < 70; i++) {
    const struct field *f = &fields[i];
    unsigned char *out = (f->offset & 0x8000 ? dm : p) + (f->offset & 0x7fff);
    uint32_t value = f->value, key = f->key & 0x3fff;
    if (f->type == 1 || f->type == 4)
      value = pass ? g32(out) : f->alternate;
    else if (pass)
      value = f->type == 5   ? (uint32_t)s16(g16(out))
              : f->type == 6 ? *out
                             : g32(out);
    if (key) {
      if (f->type == 1 || f->type == 4) {
        char buffer[160];
        uint32_t n = text(s, which, key, buffer, f->type == 1 ? 16 : 160);
        if (n)
          value = f->type == 1 ? integer(buffer, 0) : mask(buffer);
      } else
        value = number(s, which, key, value);
    }
    if (f->type == 5)
      p16(out, value);
    else if (f->type == 6)
      *out = (unsigned char)value;
    else
      p32(out, value);
  }
}
static int32_t md(int32_t a, int32_t b, int32_t c) {
  if (!c)
    return -1;
  int64_t product = (int64_t)a * b, d = c;
  int negative = (product < 0) != (d < 0);
  uint64_t p = product < 0 ? (uint64_t)-product : (uint64_t)product,
           den = d < 0 ? (uint64_t)-d : (uint64_t)d;
  uint64_t q = (p + den / 2) / den;
  if (q > (negative ? UINT64_C(2147483648) : INT32_MAX))
    return -1;
  return negative ? (int32_t)-(int64_t)q : (int32_t)q;
}
uint32_t gs_defaults(unsigned char *dm, uint32_t bytes,
                     const struct gs_source *s) {
  if (!s || !s->printer_name || !range(dm, bytes) || bytes < 40 ||
      !string(s->printer_name, s->printer_name_bytes) ||
      !string(s->device_name, s->device_name_bytes) ||
      !string(s->ports, s->ports_bytes) ||
      (s->child_present && !s->private_defaults))
    return 0;
  uint32_t size =
      gs_sizeof(NULL, 0, s->version_present, s->os_major, s->os_platform);
  uint32_t extra = s->child_present ? 0x334 : 0x200;
  if (size > bytes || extra > bytes - size)
    return 0;
  (void)gs_sizeof(dm, bytes, s->version_present, s->os_major, s->os_platform);
  if (s->device_name)
    name(dm, s->device_name);
  p16(dm + 34, s->driver_version);
  unsigned char *p = dm + size;
  p32(p, 0x4d444453);
  p32(p + 4, 0x600);
  name(p + 12, s->printer_name);
  uint32_t paper = s->country != 2 && !s->measure ? 9 : 1;
  for (uint32_t i = 0; i < 17; i++)
    p32(p + 0x50 + i * 4, paper);
  profile(dm, p, 0, s);
  profile(dm, p, 1, s);
  for (uint32_t pass = 0; pass < 2; pass++)
    for (uint32_t i = 0; i < 17; i++)
      p32(p + 0x50 + i * 4,
          number(s, pass, GS_PAPER_KEY + i, g32(p + 0x50 + i * 4)));
  p16(dm + 38, extra);
  if (s->child_present &&
      !pp_defaults(dm, size + extra, PP_ANSI, s->private_defaults))
    return 0;
  p32(p + 0xb0, s->timeout);
  p32(p + 0xb4, s->retry);
  if (s->ports) {
    char buffer[80];
    uint32_t i = 0;
    for (; i < 79 && s->ports[i]; i++)
      buffer[i] = s->ports[i];
    buffer[i] = 0;
    char *cursor = buffer;
    uint32_t commas = 0;
    char *value = NULL;
    for (; *cursor; cursor++)
      if (*cursor == ',') {
        commas++;
        if (commas == 2)
          value = cursor + 1;
        if (commas == 3) {
          *cursor = 0;
          p32(p + 0xb0, integer(value, 10));
          p32(p + 0xb4, integer(cursor + 1, 10));
          break;
        }
      }
  }
  if (s->child_present &&
      !pp_defaults(dm, size + extra, PP_ANSI, s->private_defaults))
    return 0;
  int32_t bin = s16(g16(dm + 56));
  int64_t paper_offset = (int64_t)size + 0x50 + (int64_t)bin * 4;
  if (paper_offset < 0 || (uint64_t)paper_offset + 4 > bytes)
    return 0;
  p16(dm + 46, g32(dm + (uint32_t)paper_offset));
  uint32_t flags = g32(dm + 40);
  if ((flags & 0x2000) && !g16(dm + 64) && s16(g16(dm + 58)) > 0)
    p16(dm + 64, g16(dm + 58));
  if ((flags & 12) &&
      !s32((uint32_t)s16(g16(dm + 50)) + (uint32_t)s16(g16(dm + 48)))) {
    struct pp_paper dimensions;
    const struct pp_profile *b = s->private_defaults;
    if (!b || !b->paper_size ||
        !b->paper_size(b->context, s16(g16(dm + 46)), &dimensions))
      return 0;
    if (dimensions.unit == 2) {
      p16(dm + 50, (uint32_t)dimensions.width);
      p16(dm + 48, (uint32_t)dimensions.height);
    } else if (dimensions.unit == 4 ||
               (dimensions.unit == 1 && s16(g16(dm + 58)) > 0 &&
                s16(g16(dm + 64)) > 0)) {
      int32_t x = dimensions.unit == 4 ? 100 : s16(g16(dm + 58)),
              y = dimensions.unit == 4 ? 100 : s16(g16(dm + 64));
      p16(dm + 50, (uint32_t)md(dimensions.width, 254, x));
      p16(dm + 48, (uint32_t)md(dimensions.height, 254, y));
    }
  }
  return 1;
}
