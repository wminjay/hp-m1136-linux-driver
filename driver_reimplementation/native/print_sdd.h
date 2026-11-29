/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_SDD_H
#define M1136_PRINT_SDD_H

#include "print_parameters.h"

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

/* Paper callbacks for pp_profile, dp_source and pc_source. A geometry lookup
 * uses the selected model section, then DefaultPrinter. An unknown paper
 * without an SDD size uses the original Letter/A4 locale fallback. The
 * caller supplies a live psdd_source as context and nonoverlapping outputs.
 */
uint32_t psdd_paper_size(void *, int32_t, struct pp_paper *);
uint32_t psdd_paper_area(void *, int32_t, uint32_t, int32_t *, struct pp_paper *);

#endif
