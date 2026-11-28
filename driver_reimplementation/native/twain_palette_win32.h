/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_PALETTE_WIN32_H
#define M1136_TWAIN_PALETTE_WIN32_H
#include "twain_core.h"
struct tw_win32_palette_entry {uint8_t red,green,blue,flags;};
_Static_assert(sizeof(struct tw_win32_palette_entry)==4,"Windows palette entry ABI");
/* Synchronous screen-system palette reader. Releases every successful GetDC
 * exactly once on the same call/thread. A failed ReleaseDC quarantines this
 * module's reader: no second read or blind release retry. No scanner/files. */
const struct tw_palette_system_backend *tw_palette_win32_backend(void);
/* Serialized query after any reader/worker call has finished. Does not read
 * or release a DC; nonzero means its unresolved ownership remains retained. */
int tw_palette_win32_uncertain(void);
#endif
