/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_SDD_H
#define M1136_PRINT_SDD_H

#include "print_parameters.h"
#include "print_defaults.h"
#include "print_packaging.h"

struct psdd_source {
    const char *data;
    size_t bytes;
    const char *model;
    /* Resolved legacy country and measurement settings. */
    int32_t country, measure;
};

struct psdd_value {
    const char *data;
    size_t bytes;
};

/* Borrow a value from an ANSI SDD buffer. Section and key are NUL-terminated;
 * their ASCII letters are matched case-insensitively. The result is a slice
 * into the caller's buffer and may be empty. The source stays immutable.
 */
struct psdd_value psdd_lookup(const struct psdd_source *, const char *, const char *);
/* Resolve a numbered SDD table, including a selected model table override. */
struct psdd_value psdd_numbered_value(const struct psdd_source *, const char *, int32_t);

/* Paper callbacks for pp_profile, dp_source and pc_source. A geometry lookup
 * uses the selected model section, then DefaultPrinter. An unknown paper
 * without an SDD size uses the original Letter/A4 locale fallback. The
 * caller supplies a live psdd_source as context and nonoverlapping outputs.
 */
uint32_t psdd_paper_size(void *, int32_t, struct pp_paper *);
uint32_t psdd_paper_area(void *, int32_t, uint32_t, int32_t *, struct pp_paper *);

struct psdd_config {
    struct psdd_source source;
    struct pp_profile base;
    struct gm_profile validation;
    struct dp_source device;
    struct pc_source page;
    struct gs_source defaults;
    int32_t bins[17], papers[128], media[12], nup[32];
    uint32_t fields[32];
    uint32_t default_media, collate_supported;
    struct pp_resolution resolutions[21];
};

/* Resolve a print configuration from actual file values. The caller supplies
 * the queue name, device name, OS version and timeouts through environment.
 * Model and file storage must outlive the result. The resolved object has
 * internal pointers and must stay at its original address. The caller can
 * populate page/device runtime fields from the queue before calling pm_event.
 */
uint32_t psdd_resolve(struct psdd_config *, const struct psdd_source *,
                      const struct gs_source *environment);

/* Build a signed standard W DEVMODE. NULL output queries size. Filling an
 * output returns 1 on success. Services supply the ANSI/Wide code page.
 */
int32_t psdd_defaults_w(const struct psdd_config *, const struct pm_services *,
                        unsigned char *, uint32_t);

#endif
