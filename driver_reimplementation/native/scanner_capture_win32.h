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
/* Serialized, device-free final rendering of a retained unedited Gray/RGB
 * master. Uses the same conversion/scale/ordered-edit path as acquisition.
 * owner is a private Source copy with that image's edits and requested output
 * profile. Raw Gray/RGB families convert before the existing final path;
 * RGB negation precedes grayscale/BW conversion as in original final Apply.
 * Format-change rescan decisions remain a UI responsibility. Success returns one capture-owned lease and
 * independent palette; release through capture_win32_release before another
 * render/acquisition. Unknown cleanup returns ASYNC_UNCERTAIN, never retries. */
uint16_t capture_win32_render_retained(struct tw_source *,const struct tw_page *,const struct tw_rect_mils *,struct tw_page *,struct tw_palette *);
/* Pure crop/scale/ordered-orientation metadata for INFO. No heap, SDK, device
 * or capture-owner access; does not consume or render the retained master. */
uint16_t capture_win32_retained_info(const struct tw_source *,const struct tw_page *,const struct tw_rect_mils *,struct tw_image_info *);
/* Worker-only complete-page producer. Each page/palette is a borrowed,
 * already converted/edited view, valid only during page(); lease is NULL.
 * The sink must copy retained pixels/palette into its own ownership before
 * returning. Return0 accepts, ACQUIRE_CANCEL cancels cooperatively, another
 * TWAIN condition fails cooperatively. Metadata preserves raw page/sheet
 * indexes and op9/10/11/14/13/24/12, including implicit NewPage.
 * Callbacks return normally and cannot reenter capture or Source APIs.
 * Explicit finite budgets are not hardware capability discovery. Preview
 * snapshots use the same per-page crop branch as the retained entry. owner is a private,
 * acquiring state4 snapshot with no held/result page. No image escapes in
 * owner->page; a result of ASYNC_UNCERTAIN retains capture/module ownership.
 * Transport cancellation/release is settled before reporting known errors.
 * The caller keeps the module, sink and private snapshot alive through the
 * worker and any independently retained sink pages. */
struct capture_stream {
    void *context;
    uint16_t (*page)(void *,const struct tw_page *,const struct tw_palette *,uint32_t index,uint32_t sheet,uint32_t sheet_page);
    void (*event)(void *,uint32_t operation,uint32_t state);
    uint32_t max_pages,max_frames;
    uint64_t max_wire_bytes;
};
uint16_t capture_win32_acquire_stream(struct tw_source *owner,const struct capture_stream *);
/* Read only after the owning worker has terminated. All owned capture
 * buffers/device/page must be settled; GetProcessHeap itself is borrowed. */
int capture_win32_idle(void);
/* Internal frontend edit entry for future UI handlers; not a DLL export or
 * TWAIN capability. Requires an initialized, open, idle configurable source. */
uint16_t twain_capture_set_contrast(int32_t);
uint16_t twain_capture_set_palette_selector(uint32_t);
uint16_t twain_capture_set_orientation(uint16_t);
uint16_t twain_capture_set_edit(uint32_t,int32_t);
/* Private shared-family software context. The M1136 frontend defaults to0/0;
 * this setter is not device discovery, a DS export or an ADF capability. */
uint16_t twain_capture_set_settings_mode(uint16_t,uint16_t);
#endif
