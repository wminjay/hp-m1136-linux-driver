/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_DEFAULTS_H
#define M1136_PRINT_DEFAULTS_H
#include "print_parameters.h"
enum { GS_PAPER_KEY = 0x10000 };
struct gs_source {
  const struct pp_profile *private_defaults;
  uint32_t version_present, os_major, os_platform, driver_version;
  const char *printer_name, *device_name;
  uint32_t printer_name_bytes, device_name_bytes;
  uint32_t country, measure, child_present;
  uint32_t timeout, retry;
  const char *ports;
  uint32_t ports_bytes;
  void *context;
  /* Profile0 is the default section; profile1 is the printer section of the
   * same resolved driver file (or system profile when no file is available).
   * Keys are original functional resource IDs, or GS_PAPER_KEY+bin for papers.
   * number models the original OS profile integer service, including fallback.
   * text returns a stable byte view; length0 means absent/empty. The core
   * applies the original 16/160-byte truncation and parses hex/field lists
   * itself.
   */
  uint32_t (*number)(void *, uint32_t, uint32_t, uint32_t);
  const char *(*text)(void *, uint32_t, uint32_t, uint32_t *);
};
/* Original ANSI public size/version selection. NULL mode queries size; a
 * non-NULL mode needs40 bytes and only the specVersion/dmSize words are
 * written.
 */
uint32_t gs_sizeof(unsigned char *, uint32_t, uint32_t, uint32_t, uint32_t);
/* Complete M1136 GC standard-default computation, including two profile passes,
 * paper slots, actual SD default rules, timeout parsing and public dimensions.
 * Mode capacity covers the selected public size plus0x334 (SD) or0x200 (no SD).
 * Untouched bytes are preserved. Names/ports are optional bounded
 * NUL-terminated byte strings; a NULL printer name models the original early
 * failure. Profiles and callbacks must be accessible, stable, disjoint from
 * mode storage and used serially. Service failures can follow mutation: publish
 * a working copy. This is an independent sized API with explicit resolved
 * services, not the original GC context/export ABI, configuration loader or W
 * packaging wrapper. It does not sign the final prefix, construct GetDDMInfo,
 * render or spool.
 */
uint32_t gs_defaults(unsigned char *, uint32_t, const struct gs_source *);
#endif
