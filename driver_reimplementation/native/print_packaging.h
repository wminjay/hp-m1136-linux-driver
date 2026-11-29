/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_PACKAGING_H
#define M1136_PRINT_PACKAGING_H
#include "print_context.h"
enum { PM_LOCAL = 0, PM_OUTPUT = 1, PM_SCRATCH_BYTES = 0x4000 };
struct pm_buffer {
  unsigned char *data;
  uint32_t bytes, capacity, allocation; /* 0=borrowed,1=local,2=output */
};
struct pm_services {
  void *context;
  const struct pc_source *parameters;
  /* Both allocation kinds require zero-initialized storage. Failed release
   * retains ownership in the provider. Calls are serial and storage is
   * disjoint.
   */
  unsigned char *(*allocate)(void *, uint32_t, uint32_t);
  uint32_t (*release)(void *, uint32_t, unsigned char *);
  uint32_t (*begin)(void *);
  void (*end)(void *);
  /* DocumentProperties service: NULL destination queries the W mode size;
   * a non-NULL destination returns1 only after supplying that complete mode.
   */
  int32_t (*defaults)(void *, const uint16_t *, unsigned char *, uint32_t);
  /* Explicit ACP service, matching the original CP_ACP/flags0/NUL-terminated
   * conversion. Input availability is in bytes; output capacity is32
   * characters. The original ignores conversion failures and still copies
   * scalar fields.
   */
  uint32_t (*text)(void *, uint32_t, const unsigned char *, uint32_t,
                   unsigned char *, uint32_t);
};
struct pm_request {
  uint32_t event, input_bytes, create_flags;
  const uint16_t *driver_name;
  unsigned char *mode;
  uint32_t mode_bytes;
};
uint32_t pm_sanitize_w(unsigned char *, uint32_t);
/* Independent sized implementations of the SU A/W conversion helpers.
 * Input layout is PP_ANSI/PP_UNICODE. NULL destination allocates original-style
 * local storage. A zero public size succeeds without writing a destination.
 * Source, destination, result and service storage must be disjoint/stable.
 */
uint32_t pm_convert(const unsigned char *, uint32_t, uint32_t, unsigned char *,
                    uint32_t, const struct pm_services *, struct pm_buffer *);
/* Full four-event computation/ownership flow with extracted native arguments.
 * input_bytes retains the original 32-bit CreateDC input-size gate (16).
 * Post events use mode as the supplied result pointer, with2 as the sentinel.
 * Pre events sanitize the caller's W names even if later confirmation fails.
 * Success alone replaces result; post events do not clear the caller's pointer.
 * The supplied services must outlive output ownership. Call release only for
 * pointers issued by that provider. Original release failure still returns1;
 * the provider must retain the unresolved allocation. The fixed16KiB scratch
 * limit is enforced before copying. Output contains computed context data and
 * explicit 32-bit reference tokens, not a live native GC object.
 * This is not the original Win32 export/context ABI or configuration backend.
 */
uint32_t pm_event(const struct pm_request *, const struct pm_services *,
                  struct pm_buffer *);
#endif
