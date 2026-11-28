/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCANNER_USB_WIN32_H
#define M1136_SCANNER_USB_WIN32_H
#include <stdint.h>

enum sw_code { SW_OK=0, SW_PENDING=1, SW_FAILED=2, SW_SHORT=3, SW_BADARG=4,
    SW_BUSY=5, SW_TAINTED=6, SW_WRONG_THREAD=7, SW_NOT_FOUND=8, SW_LIMIT=9 };
enum sw_kind { SW_READ=1, SW_WRITE=2, SW_TIMEOUTS=3 };
enum { SW_PATH_UNITS=2048, SW_MAX_TRANSFER=1024*1024, SW_MAX_WAIT_MS=60000 };
struct sw_path { uint16_t text[SW_PATH_UNITS]; };
struct sw_result {
    uint32_t code,error,kind,requested,actual,actual_known,submitted,pending;
    uint32_t wait_result,wait_error,cancel_requested,cancel_error;
};
struct sw_context;

/* All calls on a context must be serialized. Valid caller storage is required;
 * this API does not catch SEH or survive its containing DLL being unloaded.
 * Find performs SetupAPI discovery only. It returns a selected matching path;
 * no device handle is opened until sw_open is explicitly called.
 */
int sw_find_path(uint32_t match_index,struct sw_path *,struct sw_result *);
/* *owner must initially be NULL. A failed cleanup may return a non-NULL
 * quarantined owner even when open fails; retain it rather than discarding or
 * freeing opaque storage. There is no retry/destruction shortcut for it.
 */
int sw_open(const struct sw_path *,struct sw_context **,struct sw_result *);
/* Borrow an already-open private overlapped file and an exclusive event. They
 * must remain valid until successful sw_close, or indefinitely if completion
 * or cleanup remains unknown. Neither handle is closed by this context.
 * No discovery, open, event creation or I/O occurs here. *owner starts NULL.
 */
int sw_borrow(void *,void *,struct sw_context **,struct sw_result *);
/* Start returns immediately after the OS submission/query; no implicit wait,
 * retry or cancellation. Write bytes are copied into owned storage before I/O;
 * reads use owned storage, so caller buffers need not outlive this call.
 */
int sw_start(struct sw_context *,uint32_t kind,const void *write_bytes,uint32_t length,struct sw_result *);
int sw_set_timeouts(struct sw_context *,uint32_t read_seconds,uint32_t write_seconds,uint32_t event_seconds,struct sw_result *);
int sw_poll(struct sw_context *,uint32_t wait_ms,struct sw_result *);
/* CancelIo is XP-compatible and must run on the issuing thread. A successful
 * cancel request is not completion; poll the same operation afterward.
 */
int sw_cancel(struct sw_context *,struct sw_result *);
int sw_copy_read(struct sw_context *,void *destination,uint32_t capacity,uint32_t *copied);
int sw_acknowledge(struct sw_context *);
/* Pending requests prevent close. Completed failed/short writes taint the
 * protocol context: acknowledge cannot authorize another device command.
 * A close failure preserves the context and is not automatically retried.
 */
int sw_close(struct sw_context **,struct sw_result *);
#endif
