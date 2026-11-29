/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_ZIMF_JOB_H
#define M1136_PRINT_ZIMF_JOB_H

#include "print_job.h"
#include "print_zimf.h"

struct pz_job_page {
    uint32_t resolution_x, resolution_y, paper, source, media, toner_save;
    uint32_t stripe_height, codec;
};

/* Convert a complete SD-style document with one full-size SRCCOPY raster per
 * page. The source must already be bilevel BGR24. Settings are explicit ZJS
 * values in page order. The embedded DEVMODE metadata is informational here.
 * Up to PJ_MAX_PAGES and PJ_MAX_PIXELS (including row padding).
 *
 * Return PZ_* status. On failure the output bytes remain unchanged. Once
 * storage validates, used is cleared on failure. Output and used must be
 * disjoint from each other and all inputs. Allocations must provide fresh,
 * aligned, disjoint storage and are retired before return.
 */
uint32_t pz_build_job(const struct pz_allocator *allocator,
    const unsigned char *wire, uint32_t wire_bytes,
    const struct pz_job_page *settings, uint32_t page_count, uint32_t copies,
    unsigned char *output, uint32_t capacity, uint32_t *used);

#endif
