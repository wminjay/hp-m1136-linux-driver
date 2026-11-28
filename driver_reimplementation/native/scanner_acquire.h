/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCANNER_ACQUIRE_H
#define M1136_SCANNER_ACQUIRE_H
#include <stdint.h>

enum { AC_WRITE=1, AC_READ=2, AC_DONE=3, AC_CANCELLED=4, AC_FAILED=5, AC_ARGUMENT=6, AC_ABORTED=7 };
enum { AC_GRAY8=1, AC_BRG8=2 };
enum { AC_ERROR_NONE=0, AC_ERROR_CLOCK=1, AC_ERROR_TIMEOUT=2, AC_ERROR_IO=3,
    AC_ERROR_HEADER=4, AC_ERROR_BUDGET=5, AC_ERROR_STATUS=6, AC_ERROR_SEQUENCE=7,
    AC_ERROR_SETTINGS=8, AC_ERROR_IMAGE=9, AC_ERROR_ROWS=10, AC_ERROR_ABORT=11,AC_ERROR_RECEIVER=12 };
#define AC_NO_COMMAND UINT32_C(0xffffffff)
#define AC_MAGIC UINT32_C(0x41535001)
struct ac_config {
    uint32_t dpi,layout,top,left,bottom,right,expected_width,expected_rows;
    uint32_t command_ms,idle_ms,total_ms;
};
/* Storage is borrowed for the entire engine lifetime. In single-page mode
 * source retains all row bytes/padding; stream mode reuses it on StartPage
 * after the completed-page callback. pixels holds tightly packed top-down
 * Gray8 or RGBRGB... pixels. Frame
 * storage holds the current payload. The caller retains original input chunks
 * separately if a full wire journal is required. No allocator or I/O is used.
 */
struct ac_storage {
    unsigned char *frame,*source,*pixels;
    uint32_t frame_capacity,source_capacity,pixel_capacity;
};
/* A completed raw page, borrowed only for the synchronous callback. Copy any
 * retained bytes before returning; the next StartPage reuses both buffers.
 * pixels is canonical Gray8 or RGB24, source retains wire row padding/planes.
 * An empty page can be reported in stream mode when no expected size forbids
 * it. This private interface is separate from the original SDK callback ABI. */
struct ac_page {
    const unsigned char *source,*pixels;
    uint32_t source_bytes,pixel_bytes,width,rows,stride,layout,dpi; /* stride is the raw wire-plane stride. */
    uint32_t index,sheet,sheet_page;
};
enum { AC_PAGE_ACCEPT=0,AC_PAGE_CANCEL=1,AC_PAGE_ERROR=2 };
struct ac_receiver {
    void *context;
    int (*page)(void *,const struct ac_page *);
    /* Metadata only: op9/10/11/14/13/24/12, after the state update. EndSheet
     * also invokes NewPage24 as in the original loop. No data-chunk ABI claim. */
    void (*event)(void *,uint32_t operation,uint32_t state);
    uint32_t max_pages,max_frames; /* Completed pages1..65535; all reply frames. */
    uint64_t max_wire_bytes; /* Aggregate reply bytes, including frame headers. */
};
struct ac_state {
    struct ac_config config;
    struct ac_storage storage;
    uint32_t result,error,operation,status,command,tx_part,issued,ownership,job_possible,cancel;
    uint32_t event,page_complete,aborted,frames,drain_frames,drain_bytes;
    uint64_t wire_bytes;
    uint32_t header_bytes,payload_bytes,payload_size,source_bytes,source_used,pixel_bytes,width,stride,rows;
    uint32_t last_write_known,last_write_actual,last_write_requested;
    uint64_t now,finish_at,command_at,idle_at;
    unsigned char header[32],command_header[32],template_bytes[100],settings[100],reported[100];
    struct ac_receiver receiver;
    uint32_t completed_pages,delivered_pages,sheets,sheet_pages,more_pages,delivery_error,callback_busy;
};
/* Fresh state only, non-overlapping valid storage, serialized calls. The
 * explicit config selects a profile; it does not discover hardware abilities.
 */
int ac_begin(struct ac_state *,const struct ac_config *,const struct ac_storage *,uint64_t now_ms);
/* Finite budgets, continuously delivered complete pages. No allocation/I/O or
 * hardware capability discovery. Receiver and context live through settlement;
 * callbacks return normally and cannot reenter mutating ac_* calls. ACCEPT
 * accepts a borrowed view, CANCEL requests cancellation, any other result
 * requests AC_ERROR_RECEIVER. Page-limit/receiver failure sends cooperative
 * CANCEL and releases known ownership before reporting the final failure.
 * Transport/timeout uncertainty still retains its ordinary failure facts.
 * ac_begin keeps a single retained page and the old64MiB/10000-frame budgets.
 * event now uses the original parser states0..8, with8 denoting EndJob. */
int ac_begin_stream(struct ac_state *,const struct ac_config *,const struct ac_storage *,const struct ac_receiver *,uint64_t now_ms);
int ac_action(const struct ac_state *);
int ac_next_write(struct ac_state *,const unsigned char **,uint32_t *size);
/* Call exactly once after each attempted segment, including partial/unknown
 * outcomes. Effects are recorded before checking deadlines. Never resubmit an
 * uncertain segment. An unsent segment may be withdrawn only by ac_cancel.
 */
int ac_write_result(struct ac_state *,int count_known,uint32_t count,uint64_t now_ms);
/* Consumes at most one 64KiB chunk, stopping before a newly offered command.
 * The caller must retain *unconsumed* bytes and must not write over them. Only
 * CANCEL may be sent while an incoming frame is partially assembled.
 */
int ac_feed(struct ac_state *,const unsigned char *,uint32_t size,uint32_t *consumed,uint64_t now_ms);
int ac_tick(struct ac_state *,uint64_t now_ms);
int ac_cancel(struct ac_state *,uint64_t now_ms);
int ac_transport_failed(struct ac_state *,uint64_t now_ms);
uint64_t ac_deadline(const struct ac_state *);
#endif
