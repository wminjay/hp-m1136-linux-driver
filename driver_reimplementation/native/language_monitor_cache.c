/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "language_monitor_cache.h"
#include "language_monitor_cache_tables.h"
static void zero(void *p, uint32_t n) {
  unsigned char *d = p;
  for (uint32_t i = 0; i < n; i++)
    d[i] = 0;
}
static void copy(void *p, const void *q, uint32_t n) {
  unsigned char *d = p;
  const unsigned char *s = q;
  for (uint32_t i = 0; i < n; i++)
    d[i] = s[i];
}
static uint32_t load(const unsigned char *p) {
  return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 |
         (uint32_t)p[3] << 24;
}
static void store(unsigned char *p, uint32_t n) {
  for (unsigned i = 0; i < 4; i++)
    p[i] = (unsigned char)(n >> (8 * i));
}
static uint32_t f(const struct lmc_cipher *c, uint32_t n) {
  return ((c->s[n >> 24] + c->s[256 + ((n >> 16) & 255)]) ^
          c->s[512 + ((n >> 8) & 255)]) +
         c->s[768 + (n & 255)];
}
static void transform(const struct lmc_cipher *c, uint32_t *left,
                      uint32_t *right, int decrypt) {
  uint32_t l = *left, r = *right;
  for (unsigned i = 0; i < 16; i++) {
    l ^= c->p[decrypt ? 17 - i : i];
    r ^= f(c, l);
    uint32_t t = l;
    l = r;
    r = t;
  }
  uint32_t t = l;
  l = r;
  r = t;
  r ^= c->p[decrypt ? 1 : 16];
  l ^= c->p[decrypt ? 0 : 17];
  *left = l;
  *right = r;
}
uint32_t LM_CALL lmc_mode(uint32_t fallback, int success, uint32_t value) {
  uint32_t n = success ? (value ? value : 3) : fallback;
  return n < 4 ? n : 0;
}
int LM_CALL lmc_name(const uint16_t *input, uint16_t *out, uint32_t capacity,
                     uint32_t *needed) {
  if (!needed)
    return 0;
  static const char invalid[] = "@%*?[]<>=+\\/|:;\" ";
  uint32_t n = 0;
  const uint16_t *p = input;
  while (p && *p && *p != ',' && n < 260) {
    uint16_t c = *p++;
    int skip = 0;
    for (unsigned i = 0; invalid[i]; i++)
      if (c == (uint16_t)(unsigned char)invalid[i])
        skip = 1;
    if (!skip)
      n++;
  }
  *needed = n + 1;
  if (!out || capacity < n + 1)
    return 0;
  n = 0;
  p = input;
  while (p && *p && *p != ',' && n < 260) {
    uint16_t c = *p++;
    int skip = 0;
    for (unsigned i = 0; invalid[i]; i++)
      if (c == (uint16_t)(unsigned char)invalid[i])
        skip = 1;
    if (!skip)
      out[n++] = c;
  }
  out[n] = 0;
  for (uint32_t i = 0; i + 2 < n; i++)
    if (out[i] == 'L' && out[i + 1] == 'P' && out[i + 2] == 'T') {
      out[0] = 'A';
      break;
    }
  return 1;
}
int LM_CALL lmc_key(struct lmc_codec *c, const void *key, uint32_t n) {
  static const unsigned char fallback[] = "Table Rock";
  if (!c || n > 99)
    return 0;
  if (!key || !n) {
    key = fallback;
    n = 10;
  }
  const unsigned char *bytes = key;
  for (unsigned i = 0; i < 18; i++)
    c->cipher.p[i] = lmc_initial[i];
  for (unsigned i = 0; i < 1024; i++)
    c->cipher.s[i] = lmc_initial[18 + i];
  zero(c->workspace, 4096);
  uint32_t at = 0;
  for (unsigned i = 0; i < 18; i++) {
    uint32_t word = 0;
    for (unsigned j = 0; j < 4; j++) {
      word = (word << 8) | bytes[at];
      at = (at + 1) % n;
    }
    c->cipher.p[i] ^= word;
  }
  uint32_t left = 0, right = 0;
  for (unsigned i = 0; i < 18; i += 2) {
    transform(&c->cipher, &left, &right, 0);
    c->cipher.p[i] = left;
    c->cipher.p[i + 1] = right;
  }
  for (unsigned i = 0; i < 1024; i += 2) {
    transform(&c->cipher, &left, &right, 0);
    c->cipher.s[i] = left;
    c->cipher.s[i + 1] = right;
  }
  return 1;
}
int LM_CALL lmc_block(const struct lmc_codec *c, void *data, int decrypt) {
  if (!c || !data)
    return 0;
  unsigned char *p = data;
  uint32_t left = load(p), right = load(p + 4);
  transform(&c->cipher, &left, &right, decrypt != 0);
  store(p, left);
  store(p + 4, right);
  return 1;
}
uint32_t LM_CALL lmc_encoded_size(uint32_t mode, uint32_t n) {
  if (mode == 1)
    return n > UINT32_MAX - 7 ? 0 : (n + 7) & ~7u;
  if (mode == 2)
    return n > UINT32_MAX - 11 ? 0 : (n + 11) & ~7u;
  return mode == 3 ? n : 0;
}
static int arguments(uint32_t mode, const void *input, uint32_t n, void *out,
                     uint32_t cap, uint32_t *used) {
  if (!used)
    return 0;
  *used = 0;
  if (mode < 1 || mode > 3 || (!input && n) || (!out && cap))
    return 0;
  uintptr_t a = (uintptr_t)input, b = (uintptr_t)out;
  if (n > UINTPTR_MAX - a || cap > UINTPTR_MAX - b)
    return 0;
  if (input != out && n && cap && a < b + cap && b < a + n)
    return 0;
  return 1;
}
static uint32_t legacy(struct lmc_codec *c, const unsigned char *in, uint32_t n,
                       unsigned char *out, int decrypt) {
  zero(c->workspace, 4096);
  uint32_t at = 0, written = 0;
  while (at < n) {
    uint32_t count = n - at;
    if (count > 2048)
      count = 2048;
    uint32_t rounded = (count + 7) & ~7u;
    unsigned char *p = c->workspace;
    zero(p, 2048);
    copy(p, in + at, count);
    for (uint32_t logical = 0; logical < rounded; logical += 8) {
      if (!decrypt && logical + 8 > count)
        zero(p + count * 2, (rounded - count) * 2);
      uint32_t offset = logical * 2, left = load(p + offset),
               right = load(p + offset + 8);
      transform(&c->cipher, &left, &right, decrypt);
      store(p + offset, left);
      store(p + offset + 8, right);
    }
    uint32_t take = decrypt ? count : rounded;
    if (decrypt && count < 2048) {
      uint32_t zeros = 0;
      while (zeros < 8 && zeros <= count && !p[count - zeros])
        zeros++;
      if (zeros)
        take = count + 1 - zeros;
    }
    copy(out + written, p, take);
    written += take;
    at += count;
  }
  return written;
}
int LM_CALL lmc_encode(struct lmc_codec *c, uint32_t mode, const void *input,
                       uint32_t n, void *output, uint32_t cap, uint32_t *used) {
  if (!arguments(mode, input, n, output, cap, used) || (mode != 3 && !c))
    return 0;
  uint32_t size = lmc_encoded_size(mode, n);
  if ((!size && (n || mode == 2)) || cap < size || (!output && size))
    return 0;
  unsigned char *out = output;
  const unsigned char *in = input;
  if (mode == 3) {
    copy(out, in, n);
    *used = n;
    return 1;
  }
  if (mode == 1) {
    *used = legacy(c, in, n, out, 0);
    return 1;
  }
  if (out == in) {
    for (uint32_t i = n; i; i--)
      out[i + 3] = out[i - 1];
  } else
    copy(out + 4, in, n);
  store(out, n);
  zero(out + 4 + n, size - 4 - n);
  for (uint32_t i = 0; i < size; i += 8)
    (void)lmc_block(c, out + i, 0);
  *used = size;
  return 1;
}
int LM_CALL lmc_decode(struct lmc_codec *c, uint32_t mode, const void *input,
                       uint32_t n, void *output, uint32_t cap, uint32_t *used) {
  if (!arguments(mode, input, n, output, cap, used) || (mode != 3 && !c) ||
      cap < n || (!output && n))
    return 0;
  unsigned char *out = output;
  const unsigned char *in = input;
  if (mode == 3) {
    copy(out, in, n);
    *used = n;
    return 1;
  }
  if (mode == 1) {
    *used = legacy(c, in, n, out, 1);
    return 1;
  }
  if (n < 8 || (n & 7))
    return 0;
  copy(out, in, n);
  for (uint32_t i = 0; i < n; i += 8)
    (void)lmc_block(c, out + i, 1);
  uint32_t actual = load(out);
  if (actual > n - 4)
    return 0;
  for (uint32_t i = 0; i < actual; i++)
    out[i] = out[i + 4];
  *used = actual;
  return 1;
}
