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

/* Same input/output ownership. Match SD's per-page W DEVMODE to the current
 * document configuration and check the index against the received records.
 * Supports M1136 portrait and landscape,
 * simplex, the supported M1136 media types, and one copy and collate setting across the job.
 * Collated copies repeat the whole encoded page sequence with one device copy per page.
 * Full-range BGR24 is reduced to monochrome with BT.601 luma and Bayer 4×4
 * ordered dithering, anchored at the top-left of the logical page.
 * The resolution enhancement item is emitted only when enabled in the page mode.
 * PJ_MAX_PIXELS applies per page. Up to PJ_MAX_PAGES, within the ZIMF stream
 * length and output capacity limits. Complete pages are staged privately.
 * The fixed encoder profile uses 128-row stripes and two-line TP.
 */
uint32_t pz_build_m1136_job(const struct pz_allocator *allocator,
    const unsigned char *wire, uint32_t wire_bytes,
    unsigned char *output, uint32_t capacity, uint32_t *used);

/* Streaming source for the same one-job conversion. Return PZ_OK and zero
 * bytes at EOF, or a PZ_* failure. Source reads never exceed 64 KiB. */
typedef uint32_t (*pz_job_read)(void *, unsigned char *, uint32_t, uint32_t *);
uint32_t pz_build_m1136_job_reader(const struct pz_allocator *, pz_job_read, void *,
    unsigned char *, uint32_t, uint32_t *);

#endif
