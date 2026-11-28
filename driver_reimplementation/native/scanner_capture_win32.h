/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCANNER_CAPTURE_WIN32_H
#define M1136_SCANNER_CAPTURE_WIN32_H
#include "twain_core.h"
/* One module-global, serialized acquisition backend. The owning worker alone
 * touches the engine/USB channel; acquire_control is sampled cooperatively at
 * command/frame and edit boundaries. It does not hard-cancel a pending native
 * request. The caller must keep this module loaded while a worker, page or
 * quarantined context is retained.
 */
uint16_t capture_win32_acquire(void *,struct tw_page *);
int capture_win32_release(void *,const struct tw_page *);
/* Read only after the owning worker has terminated. All owned capture
 * buffers/device/page must be settled; GetProcessHeap itself is borrowed. */
int capture_win32_idle(void);
/* Internal frontend edit entry for future UI handlers; not a DLL export or
 * TWAIN capability. Requires an initialized, open, idle configurable source. */
uint16_t twain_capture_set_contrast(int32_t);
uint16_t twain_capture_set_palette_selector(uint32_t);
uint16_t twain_capture_set_orientation(uint16_t);
uint16_t twain_capture_set_edit(uint32_t,int32_t);
#endif
