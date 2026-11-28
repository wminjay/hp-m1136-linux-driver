/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_SETTINGS_WIN32_H
#define M1136_TWAIN_SETTINGS_WIN32_H
#include "twain_core.h"
/* Independent flatbed settings and bounded multi-image preview adapter. Native procedures only
 * queue generation-bound commands to the application. Source/DSM work runs
 * inside DS entry, whose normal module owner spans synchronous reentry.
 * A separate counted reference protects the modeless window, retained masters,
 * taken transfer page and display. Unknown cleanup retains it. close follows worker/page settlement.
 */
const struct tw_settings_backend *tw_settings_win32_backend(void);
const struct tw_preview_backend *tw_settings_win32_preview_backend(void);
int tw_settings_win32_event(void *,const void *);
uint16_t tw_settings_win32_close(void *);
#endif
