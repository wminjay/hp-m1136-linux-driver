/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_SETTINGS_WIN32_H
#define M1136_TWAIN_SETTINGS_WIN32_H
#include "twain_core.h"
/* Independent flatbed settings and bounded multi-image preview adapter.
 * Native configuration handlers may update idle settings/cache metadata and
 * UI-owned masters under callback_busy and the counted window reference.
 * Acquisition, Source transfer leases and DSM work remain generation-bound
 * commands inside DS entry. Native procedures never destroy their windows.
 * A separate counted reference protects the modeless window, retained masters,
 * taken transfer page and display. Unknown cleanup retains it. close follows worker/page settlement.
 */
const struct tw_settings_backend *tw_settings_win32_backend(void);
const struct tw_preview_backend *tw_settings_win32_preview_backend(void);
int tw_settings_win32_event(void *,const void *);
uint16_t tw_settings_win32_close(void *);
#endif
