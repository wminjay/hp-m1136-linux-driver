/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_FILE_WIN32_H
#define M1136_TWAIN_FILE_WIN32_H
#include "twain_core.h"
/* Serialized Windows x86/x64 adapter. Selecting this backend performs no I/O.
 * A failed CloseHandle or HeapFree retains the resource and permanently
 * quarantines this module instance. No retry, file deletion or background I/O.
 */
const struct tw_file_backend *tw_file_win32_backend(void);
/* Same module resource/quarantine owner, with an explicit borrowed display
 * palette. Does not alter the canonical legacy backend or retain the palette. */
uint16_t tw_file_win32_palette_write(const struct tw_palette *,const uint16_t *,const struct tw_page *);
#endif
