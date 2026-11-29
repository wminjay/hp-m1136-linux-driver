/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_PACKAGING_WIN32_H
#define M1136_PRINT_PACKAGING_WIN32_H

#include "print_packaging.h"

struct pm_create_dc {
    const uint16_t *reserved;
    const uint16_t *device;
    unsigned char *mode;
    int32_t information_dc;
};

/* The caller resolves the printer-specific parameters and supplies its
 * document-properties provider. Storage belongs to the current event call.
 */
struct pm_win32_printer {
    void *context;
    const struct pc_source *parameters;
    int32_t (*defaults)(void *, const uint16_t *, unsigned char *, uint32_t);
    uint32_t (*begin)(void *);
    void (*end)(void *);
};

enum {
    PM_CREATE_DC_PRE = 1,
    PM_CREATE_DC_POST = 2,
    PM_RESET_DC_PRE = 3,
    PM_RESET_DC_POST = 4
};

/* SU document event adapter for the native Windows pointer layout. The Win32
 * caller supplies readable pointer arguments and a complete DEVMODEW allocation
 * of the size declared in its header. Create/Reset PRE publish a pointer only
 * on success. POST accepts a NULL pointer or the output of an earlier PRE from
 * this adapter, even after its printer provider has been destroyed. The output
 * slot must be writable and disjoint from the input. GDI's cbOut is unused for
 * these events. The other events return zero, as in the original SU entry.
 */
int32_t pm_win32_document_event(const struct pm_win32_printer *, int32_t,
                               uint32_t, const void *, void *);

/* ACP service shared with the standard DEVMODE provider. */
uint32_t pm_win32_text(void *, uint32_t, const unsigned char *, uint32_t,
                       unsigned char *, uint32_t);

#endif
