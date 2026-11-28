/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic snapshots, real core. */
#include "twain_scan_settings.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static struct {
  uint32_t live, allocated, freed, locks, unlocks, fail_alloc, fail_lock,
      acquired, released;
  struct tw_source *source;
} f;
static unsigned char pixels[48];
static int lease;
static void *allocate(void *ctx, uint32_t n) {
  (void)ctx;
  if (f.fail_alloc)
    return NULL;
  void *p = malloc(n);
  assert(p);
  f.live++;
  f.allocated++;
  return p;
}
static void *lock(void *ctx, void *p) {
  (void)ctx;
  f.locks++;
  return f.fail_lock ? NULL : p;
}
static void unlock(void *ctx, void *p) {
  (void)ctx;
  assert(p);
  f.unlocks++;
}
static void release_memory(void *ctx, void *p) {
  (void)ctx;
  assert(p && f.live);
  f.live--;
  f.freed++;
  free(p);
}
static uint16_t acquire(void *ctx, struct tw_page *out) {
  (void)ctx;
  struct tw_scan_request request;
  assert(tw_source_scan_request(f.source, &request) == 0 && request.left == 0 &&
         request.top == 0 && request.right == 100 && request.bottom == 100);
  *out = (struct tw_page){pixels, &lease, 48, 8, 2, 24, 150, 150, 2};
  f.acquired++;
  return 0;
}
static int release_page(void *ctx, const struct tw_page *page) {
  (void)ctx;
  assert(page->lease == &lease);
  f.released++;
  return 0;
}
static int event(void *ctx, const void *p) {
  (void)ctx;
  return p == &lease;
}
static const struct tw_identity app = {.id = 42}, identity = {.id = 77};
static uint16_t call(struct tw_source *s, uint32_t dg, uint16_t dat,
                     uint16_t msg, void *p) {
  return tw_source_entry(s, &app, dg, dat, msg, p);
}
static void initialize(struct tw_source *s) {
  struct tw_backend b = {NULL,     acquire, release_page, event,
                         allocate, lock,    unlock,       release_memory};
  tw_source_initialize(s, &b, (struct tw_profile){2, 150, 150});
  assert(tw_source_enable_scan_settings(s));
  f.source = s;
  assert(call(s, TWC_CONTROL, TWC_IDENTITY, TWC_OPENDS, (void *)&identity) ==
         0);
}
static uint16_t condition(struct tw_source *s) {
  struct tw_status status;
  assert(!call(s, 1, TWC_STATUS, TWC_GET, &status));
  return status.condition;
}
static uint32_t get(struct tw_source *s, uint16_t cap, uint16_t msg,
                    uint16_t type) {
  struct tw_capability c = {cap, 0, NULL};
  assert(call(s, 1, TWC_CAPABILITY, msg, &c) == 0 && c.container == 5 &&
         c.handle);
  struct tw_onevalue *v = c.handle;
  assert(v->type == type);
  uint32_t result = v->item;
  release_memory(NULL, c.handle);
  return result;
}
static uint16_t set(struct tw_source *s, uint16_t unit, uint16_t type) {
  struct tw_onevalue v = {type, UINT32_C(0xabcd0000) | unit};
  struct tw_capability c = {0x102, 5, &v};
  return call(s, 1, TWC_CAPABILITY, TWC_SET, &c);
}
static uint32_t word(const void *p) {
  uint32_t value;
  memcpy(&value, p, 4);
  return value;
}
static void put(void *p, uint32_t value) { memcpy(p, &value, 4); }
/* Pure, callable bridge for independent mathematical/reference validation. */
uint32_t units_layout_item(uint16_t unit, uint16_t dpi, uint32_t mils) {
  struct tw_source s;
  tw_source_initialize(&s, NULL, (struct tw_profile){2, dpi, dpi});
  assert(tw_source_enable_scan_settings(&s));
  s.state = 4;
  s.units = unit;
  s.scan_roi.top = mils;
  struct tw_image_layout l;
  assert(!tw_scan_layout(&s, TWC_GET, &l));
  return word(&l.frame.top);
}
uint32_t units_physical_item(uint16_t unit, uint16_t dpi, uint16_t cap) {
  struct tw_source s;
  tw_source_initialize(&s, NULL, (struct tw_profile){2, dpi, dpi});
  assert(tw_source_enable_scan_settings(&s));
  s.units = unit;
  tw_scan_refresh_physical(&s);
  return tw_scan_physical_item(&s, cap);
}
uint32_t units_decode_top(uint16_t unit, uint16_t dpi, int16_t whole,
                          uint16_t fraction, uint32_t *mils) {
  struct tw_source s;
  tw_source_initialize(&s, NULL, (struct tw_profile){2, dpi, dpi});
  assert(tw_source_enable_scan_settings(&s));
  s.state = 4;
  s.units = unit;
  struct tw_image_layout l = {0};
  assert(!tw_scan_layout(&s, TWC_GET, &l));
  l.frame.top = (struct tw_fix){whole, fraction};
  uint16_t cc = tw_scan_layout(&s, TWC_SET, &l);
  *mils = s.scan_roi.top;
  return cc;
}
int main(void) {
  struct tw_source s;
  initialize(&s);
  unsigned groups = 0;
  struct tw_capability c = {0x102, 4, NULL};
  assert(!call(&s, 1, TWC_CAPABILITY, TWC_GET, &c) && c.container == 4);
  unsigned char *p = c.handle;
  assert(p[0] == 1 && !p[1] && word(p + 2) == 6 && word(p + 6) == 0 &&
         word(p + 10) == 0);
  for (uint16_t i = 0; i < 6; i++) {
    uint16_t value;
    memcpy(&value, p + 14 + 2 * i, 2);
    assert(value == i);
  }
  release_memory(NULL, c.handle);
  groups++;
  for (uint16_t unit = 0; unit < 6; unit++) {
    assert(!set(&s, unit, 7) && s.units == unit &&
           get(&s, 0x102, TWC_GETCURRENT, 4) == unit);
    assert(get(&s, 0x102, TWC_GETDEFAULT, 4) == unit && s.units == unit);
    c = (struct tw_capability){0x102, 5, NULL};
    assert(!call(&s, 1, TWC_CAPABILITY, TWC_GET, &c) && c.container == 5);
    struct tw_onevalue *one = c.handle;
    assert(one->type == 4 && one->item == unit);
    release_memory(NULL, c.handle);
  }
  c = (struct tw_capability){0x102, 0, NULL};
  assert(call(&s, 1, 1, TWC_QUERYSUPPORT, &c) == 1 && !c.handle && condition(&s) == 0);
  groups++;
  assert(get(&s, 0x102, TWC_RESET, 4) == 0 && s.units == 0);
  assert(set(&s, 6, 1) == 1 && condition(&s) == 10 && s.units == 0);
  assert(set(&s, 65535, 4) == 1 && condition(&s) == 10);
  groups++;
  unsigned char enumeration[54] = {0};
  uint16_t type = 1;
  memcpy(enumeration, &type, 2);
  put(enumeration + 2, 6);
  put(enumeration + 6, 4);
  for (uint16_t i = 0; i < 6; i++)
    memcpy(enumeration + 14 + 2 * i, &i, 2);
  c = (struct tw_capability){0x102, 4, enumeration};
  assert(!call(&s, 1, 1, TWC_SET, &c) && s.units == 4);
  put(enumeration + 6, 6);
  assert(call(&s, 1, 1, TWC_SET, &c) == 1 && condition(&s) == 10 &&
         s.units == 4);
  put(enumeration + 6, 0);
  put(enumeration + 2, 21);
  assert(call(&s, 1, 1, TWC_SET, &c) == 1 && condition(&s) == 10);
  groups++;
  type = 3;
  memcpy(enumeration, &type, 2);
  put(enumeration + 2, 6);
  put(enumeration + 6, 3);
  for (uint8_t i = 0; i < 6; i++)
    enumeration[14 + i] = i;
  assert(!call(&s, 1, 1, TWC_SET, &c) && s.units == 3);
  enumeration[17] = 255;
  assert(call(&s, 1, 1, TWC_SET, &c) == 1 && condition(&s) == 10 &&
         s.units == 3);
  groups++;
  for (uint16_t unit = 0; unit < 6; unit++) {
    assert(!set(&s, unit, 4));
    struct tw_image_layout l;
    assert(!call(&s, 2, TWC_IMAGE_LAYOUT, TWC_GET, &l));
    if (unit >= 4) {
      const struct tw_frame zero = {0};
      assert(!memcmp(&l.frame, &zero, sizeof(zero)));
      struct tw_rect_mils saved = s.scan_roi;
      assert(call(&s, 2, TWC_IMAGE_LAYOUT, TWC_SET, &l) == 1 &&
             condition(&s) == 10);
      assert(!memcmp(&s.scan_roi, &saved, sizeof(saved)) &&
             !memcmp(&l.frame, &zero, sizeof(zero)));
    } else if (unit == 3) {
      assert(!call(&s, 2, TWC_IMAGE_LAYOUT, TWC_SET, &l) &&
             s.scan_roi.right == 850 && s.scan_roi.bottom == 1169);
      s.scan_roi = (struct tw_rect_mils){0, 0, 8500, 11690};
    } else {
      assert(!call(&s, 2, TWC_IMAGE_LAYOUT, TWC_SET, &l) &&
             s.scan_roi.right == 8500 && s.scan_roi.bottom == 11690);
    }
    assert(!call(&s, 2, TWC_IMAGE_LAYOUT, TWC_GETDEFAULT, &l) &&
           l.frame.right.whole == 1275 && l.frame.right.fraction == 1 &&
           l.document == 1);
  }
  groups++;
  assert(!set(&s, 2, 1));
  uint32_t physical = get(&s, 0x1111, TWC_GETCURRENT, 7);
  struct tw_fix fix;
  memcpy(&fix, &physical, 4);
  assert(fix.whole == 51 && fix.fraction == 1);
  struct tw_image_layout l;
  assert(!call(&s, 2, TWC_IMAGE_LAYOUT, TWC_GET, &l) &&
         l.frame.right.whole == 612);
  assert(!set(&s, 3, 1));
  assert(!call(&s, 2, TWC_IMAGE_LAYOUT, TWC_GET, &l) &&
         l.frame.right.whole == 1275);
  physical = get(&s, 0x1111, TWC_GETCURRENT, 7);
  memcpy(&fix, &physical, 4);
  assert(fix.whole == 612 && fix.fraction == 1);
  groups++;
  for (uint16_t unit = 0; unit < 3; unit++)
    for (uint32_t top = 0; top < 11690; top++) {
      s.units = unit;
      s.scan_roi = (struct tw_rect_mils){0, top, 8500, 11690};
      assert(!tw_scan_layout(&s, TWC_GET, &l));
      assert(!tw_scan_layout(&s, TWC_SET, &l) && s.scan_roi.top == top);
    }
  s.units = 3;
  for (uint32_t top = 0; top < 11690; top++) {
    s.scan_roi = (struct tw_rect_mils){0, top, 8500, 11690};
    assert(!tw_scan_layout(&s, TWC_GET, &l));
    if (top < 11685) {
      assert(!tw_scan_layout(&s, TWC_SET, &l) &&
             s.scan_roi.top == (top + 5) / 10 && s.scan_roi.right == 850 &&
             s.scan_roi.bottom == 1169);
    } else {
      assert(tw_scan_layout(&s, TWC_SET, &l) == TWC_CC_BADVALUE &&
             s.scan_roi.top == top && s.scan_roi.bottom == 11690);
    }
  }
  groups++;
  assert(!set(&s, 1, 1));
  s.scan_roi = (struct tw_rect_mils){0, 0, 1000, 1000};
  struct tw_scan_request request;
  assert(!tw_source_scan_request(&s, &request) && request.right == 100 &&
         request.bottom == 100 && request.dpi == 150);
  assert(!tw_scan_layout(&s, TWC_GET, &l) && l.frame.right.whole == 2 &&
         l.frame.right.fraction == 35390);
  assert(!tw_scan_layout(&s, TWC_SET, &l) && s.scan_roi.right == 1000);
  groups++;
  struct tw_ui ui = {0};
  assert(!call(&s, 1, TWC_UI, TWC_ENABLEDS, &ui) && s.state == 5 &&
         f.acquired == 1);
  assert(set(&s, 0, 1) == 1 && condition(&s) == 11 && s.units == 1);
  struct tw_event e = {&lease, 0};
  assert(call(&s, 1, TWC_EVENT, TWC_PROCESSEVENT, &e) == TWC_DSEVENT &&
         e.message == TWC_XFERREADY);
  struct tw_image_info info;
  assert(!call(&s, 2, TWC_IMAGE_INFO, TWC_GET, &info) && info.width == 8 &&
         info.height == 2 && info.x_dpi.whole == 150);
  assert(get(&s, 0x102, TWC_GETCURRENT, 4) == 1);
  struct tw_pending pending;
  assert(!call(&s, 1, TWC_PENDING, TWC_RESET, &pending) && s.state == 5 &&
         !f.released && s.reset_held);
  assert(!call(&s, 1, TWC_UI, TWC_DISABLEDS, NULL) && s.state == 4 && f.released == 1 && !s.reset_held);
  groups++;
  f.fail_alloc = 1;
  c = (struct tw_capability){0x102, 0, NULL};
  assert(call(&s, 1, 1, TWC_GET, &c) == 1 && condition(&s) == 2 && !c.handle &&
         s.units == 1);
  f.fail_alloc = 0;
  f.fail_lock = 1;
  assert(call(&s, 1, 1, TWC_GET, &c) == 1 && condition(&s) == 2 && !f.live);
  f.fail_lock = 0;
  groups++;
  assert(!call(&s, 1, TWC_IDENTITY, TWC_CLOSEDS, NULL) &&
         !call(&s, 1, TWC_IDENTITY, TWC_OPENDS, (void *)&identity) &&
         s.units == 0);
  assert(!call(&s, 1, TWC_IDENTITY, TWC_CLOSEDS, NULL));
  assert(f.allocated == f.freed && !f.live);
  groups++;
  assert(groups == 12);
  puts("12 TWAIN unit groups passed; synthetic snapshot only");
  return 0;
}
