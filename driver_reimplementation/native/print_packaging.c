/* SPDX-License-Identifier: GPL-2.0-or-later. Independent SU mode packaging. */
#include "print_packaging.h"
static uint32_t g16(const unsigned char *p) {
  return p[0] | (uint32_t)p[1] << 8;
}
static uint32_t g32(const unsigned char *p) {
  return g16(p) | g16(p + 2) << 16;
}
static void p16(unsigned char *p, uint32_t v) {
  p[0] = (unsigned char)v;
  p[1] = (unsigned char)(v >> 8);
}
static void p32(unsigned char *p, uint32_t v) {
  p16(p, v);
  p16(p + 2, v >> 16);
}
static int range(const void *p, uint32_t n) {
  return p && (uintptr_t)p <= UINTPTR_MAX - n;
}
static int overlap(const void *a, uint32_t an, const void *b, uint32_t bn) {
  return an && bn && (uintptr_t)a < (uintptr_t)b + bn &&
         (uintptr_t)b < (uintptr_t)a + an;
}
static void copy(unsigned char *d, const unsigned char *s, uint32_t n) {
  for (uint32_t i = 0; i < n; i++)
    d[i] = s[i];
}
uint32_t pm_sanitize_w(unsigned char *dm, uint32_t bytes) {
  if (!range(dm, bytes) || bytes < 166)
    return 0;
  uint32_t version = g16(dm + 64), size = g16(dm + 68);
  if (version < 0x320 || version > 0x600 || size < 212 || size >= 424)
    return 0;
  p16(dm + 62, 0);
  p16(dm + 164, 0);
  return 1;
}
uint32_t pm_convert(const unsigned char *src, uint32_t bytes, uint32_t layout,
                    unsigned char *out, uint32_t capacity,
                    const struct pm_services *s, struct pm_buffer *result) {
  if (layout > PP_UNICODE || !range(src, bytes) ||
      bytes < (layout ? 72u : 40u) || !range(result, sizeof(*result)) ||
      overlap(src, bytes, result, sizeof(*result)))
    return 0;
  uint32_t delta = layout ? 32 : 0, size = g16(src + 36 + delta),
           extra = g16(src + 38 + delta), total = size + extra;
  uint32_t produced = size ? (layout ? total - 64 : total + 64) : 0;
  if (size &&
      (total < (layout ? 166u : 102u) || total > bytes || !s || !s->text))
    return 0;
  uint32_t allocation = layout ? (total ? total : 4096) : total + 64, owned = 0;
  if (out) {
    if (!range(out, capacity) || capacity < produced ||
        overlap(out, capacity, src, bytes) ||
        overlap(out, capacity, result, sizeof(*result)))
      return 0;
  } else {
    if (!s || !s->allocate || !s->release)
      return 0;
    out = s->allocate(s->context, PM_LOCAL, allocation);
    if (!out)
      return 0;
    capacity = allocation;
    owned = 1;
  }
  if (size) {
    uint32_t in_form = layout ? 102 : 70, out_form = layout ? 70 : 102;
    (void)s->text(s->context, layout == PP_ANSI, src, bytes, out, 32);
    (void)s->text(s->context, layout == PP_ANSI, src + in_form, bytes - in_form,
                  out + out_form, 32);
    copy(out + (layout ? 32 : 64), src + (layout ? 64 : 32), 38);
    uint32_t in_tail = layout ? 166 : 102, out_tail = layout ? 102 : 166;
    copy(out + out_tail, src + in_tail, total - in_tail);
    p16(out + (layout ? 36 : 68), layout ? size - 64 : size + 64);
  }
  *result = (struct pm_buffer){out, produced, capacity, owned};
  return 1;
}
uint32_t pm_event(const struct pm_request *r, const struct pm_services *s,
                  struct pm_buffer *result) {
  if (!r)
    return 0;
  if (r->event == 2 || r->event == 4) {
    if (r->mode == (unsigned char *)(uintptr_t)2)
      return 0;
    if (r->mode) {
      if (!s || !s->release)
        return 0;
      (void)s->release(s->context, PM_OUTPUT, r->mode);
    }
    return 1;
  }
  if (r->event != 1 && r->event != 3)
    return 0;
  if (r->event == 1 && r->input_bytes >= 16 && r->create_flags)
    return 0;
  if (r->event == 3 && r->mode == (unsigned char *)(uintptr_t)2)
    return 0;
  if (!s || !s->parameters || !s->allocate || !s->release || !s->text ||
      !range(result, sizeof(*result)))
    return 0;
  unsigned char *mode = r->mode;
  uint32_t mode_bytes = r->mode_bytes;
  const uint16_t *name =
      r->event == 1 && r->input_bytes >= 16 ? r->driver_name : NULL;
  if (r->event == 1 && r->input_bytes < 16)
    mode = NULL;
  if (mode == (unsigned char *)(uintptr_t)2 ||
      !pm_sanitize_w(mode, mode_bytes) ||
      !gm_confirm(mode, mode_bytes, PP_UNICODE))
    mode = NULL;
  unsigned char fallback[PM_SCRATCH_BYTES];
  if (!mode) {
    if (!s->defaults)
      return 0;
    int32_t needed = s->defaults(s->context, name, NULL, 0);
    if (needed <= 0 || (uint32_t)needed > sizeof(fallback))
      return 0;
    if (s->defaults(s->context, name, fallback, (uint32_t)needed) != 1)
      return 0;
    mode = fallback;
    mode_bytes = (uint32_t)needed;
  }
  if (s->begin && !s->begin(s->context))
    return 0;
  uint32_t success = 0;
  unsigned char *scratch = s->allocate(s->context, PM_LOCAL, PM_SCRATCH_BYTES);
  if (scratch) {
    struct pm_buffer a;
    if (pm_convert(mode, mode_bytes, PP_UNICODE, scratch, PM_SCRATCH_BYTES, s,
                   &a)) {
      uint32_t size = g16(scratch + 36), extra = g16(scratch + 38);
      unsigned char *priv = scratch + size;
      if (pc_build(scratch, PM_SCRATCH_BYTES, s->parameters)) {
        uint32_t current_size = g16(scratch + 36),
                 current_extra = g16(scratch + 38);
        if (current_size <= PM_SCRATCH_BYTES &&
            current_extra <= PM_SCRATCH_BYTES - current_size &&
            PM_SCRATCH_BYTES - current_size - current_extra >= 8) {
          uint32_t context_bytes =
              g32(scratch + current_size + current_extra + 4);
          uint32_t n = g16(mode + 68) + g16(mode + 70);
          if (context_bytes <= UINT32_MAX - n &&
              size + extra <= PM_SCRATCH_BYTES &&
              context_bytes <= PM_SCRATCH_BYTES - size - extra &&
              extra >= 0x178) {
            n += context_bytes;
            unsigned char *packed = s->allocate(s->context, PM_OUTPUT, n);
            if (packed) {
              p32(priv + 0x174, extra);
              p16(scratch + 38, extra + context_bytes);
              struct pm_buffer w;
              if (pm_convert(scratch, PM_SCRATCH_BYTES, PP_ANSI, packed, n, s,
                             &w)) {
                *result = (struct pm_buffer){packed, n, n, 2};
                success = 1;
              } else
                (void)s->release(s->context, PM_OUTPUT, packed);
            }
          }
        }
      }
    }
    (void)s->release(s->context, PM_LOCAL, scratch);
  }
  if (s->end)
    s->end(s->context);
  return success;
}
