/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCANNER_CAPTURE_PORT_WIN32_H
#define M1136_SCANNER_CAPTURE_PORT_WIN32_H
#include "scanner_acquire.h"
#include "scanner_usb_win32.h"
enum {CP_OK=0,CP_CANCELLED=1,CP_FAILED=2,CP_ARGUMENT=3,CP_BUSY=4,CP_UNKNOWN=5,CP_NOMEM=6};
struct cp_request {void *file,*event;struct ac_config config;uint32_t frame_capacity,source_capacity,pixel_capacity;};
struct cp_page {const unsigned char *data;uint32_t bytes,width,height,stride,dpi,layout;};
struct cp_progress {
    uint32_t elapsed_ms,action,width,rows,pixel_bytes,source_bytes;
    uint32_t scan_active; /* START acknowledged and the scan has not ended. */
};
typedef int (*cp_callback)(void *,const struct cp_progress *);
struct cp_result {uint32_t code,engine_action,engine_error,ownership,job_possible,pending_io;struct sw_result native;};
struct cp_state;
/* Serialized synchronous capture using borrowed private handles. *owner starts
 * NULL. No open/close of either handle and no discovery is performed. Callback
 * returns 0 to continue, 1 to request protocol cancellation, or other
 * values request cancellation followed by CP_FAILED. It must not reenter.
 * A cancel during final RELEASE may lose to completed acquisition; a callback
 * error still propagates as CP_FAILED. No callback runs after terminal state.
 * Cancellation waits for a submitted request to complete before another
 * command; timeouts cancel that request and observe for up to5s more.
 * CP_OK returns a borrowed immutable top-down Gray8/RGB24 page until release.
 * CP_UNKNOWN retains *owner and both handle borrows: do not close handles,
 * unload code, resubmit, release buffers, retry or reuse this state.
 */
int cp_acquire(struct cp_state **,const struct cp_request *,struct cp_page *,struct cp_result *,cp_callback,void *);
int cp_release(struct cp_state **);
#endif
