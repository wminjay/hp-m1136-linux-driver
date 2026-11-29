/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_PARAMETERS_H
#define M1136_PRINT_PARAMETERS_H
#include <stddef.h>
#include <stdint.h>
enum { PP_ANSI = 0, PP_UNICODE = 1 };
struct pp_paper {
  int32_t id, width, height, unit;
};
struct pp_resolution {
  int32_t x, y;
};
struct pp_profile {
  const int32_t *bins, *papers;
  const struct pp_resolution *resolutions;
  uint32_t bin_count, paper_count, resolution_count;
  /* Explicit resolved locale/profile observations, never inferred from pixels. */
  int32_t country, measure, paper, x, y, fallback_x;
  uint32_t measure_available, country_available, has_paper, has_x, has_y;
  void *context;
  uint32_t (*paper_size)(void *, int32_t, struct pp_paper *);
};
struct pp_dimensions {
  int32_t mm_x, mm_y, pixels_x, pixels_y, physical_x, physical_y, offset_x, offset_y, dpi_x, dpi_y,
      aspect_x, aspect_y, aspect_diagonal;
};
/* Independent, sized API for the SD private-default and validation leaves.
 * The caller supplies a complete A/W DEVMODE and accessible profile arrays.
 * Outputs are in-place; these functions do not construct GC standard defaults,
 * load registry/profile data, convert names or implement original export ABI.
 * Paper fallback requires a successful explicit paper_size callback. Failure
 * returns zero; mutation may already have happened, so use a working copy.
 * Profiles/storage must be disjoint from mode, stable, and serially used.
 */
uint32_t pp_defaults(unsigned char *, uint32_t, uint32_t, const struct pp_profile *);
uint32_t pp_validate(unsigned char *, uint32_t, uint32_t, const struct pp_profile *);
/* Original ReportDimensions arithmetic with Win32 MulDiv rounding. Area has
 * six int32 words: two preserved descriptor words followed by L/T/R/B.
 * Unit zero follows paper.unit (1=pixels,2=tenths-mm,other=hundredths-inch).
 * The original approximate aspect algorithm and alignment are retained.
 * Dimensions are computational results, not a validity/printability verdict.
 */
uint32_t pp_dimensions(struct pp_dimensions *, int32_t, int32_t, int32_t, const struct pp_paper *,
                       const int32_t *, int32_t);
/* Write computed dimensions into an existing complete private W DEVMODE.
 * Preflights bounds, marker and the current 24bpp PDEV geometry domain before
 * any write; rejection leaves mode unchanged. Does not supply missing defaults.
 */
uint32_t pp_apply_dimensions(unsigned char *, uint32_t, const struct pp_dimensions *);
#endif
