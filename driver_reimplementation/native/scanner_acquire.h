/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_SCANNER_ACQUIRE_H
#define M1136_SCANNER_ACQUIRE_H
#include <stdint.h>

enum { AC_WRITE=1, AC_READ=2, AC_DONE=3, AC_CANCELLED=4, AC_FAILED=5, AC_ARGUMENT=6, AC_ABORTED=7 };
enum { AC_GRAY8=1, AC_BRG8=2 };
enum { AC_ERROR_NONE=0, AC_ERROR_CLOCK=1, AC_ERROR_TIMEOUT=2, AC_ERROR_IO=3,
    AC_ERROR_HEADER=4, AC_ERROR_BUDGET=5, AC_ERROR_STATUS=6, AC_ERROR_SEQUENCE=7,
    AC_ERROR_SETTINGS=8, AC_ERROR_IMAGE=9, AC_ERROR_ROWS=10, AC_ERROR_ABORT=11 };
#define AC_NO_COMMAND UINT32_C(0xffffffff)
#define AC_MAGIC UINT32_C(0x41535001)
struct ac_config {
    uint32_t dpi,layout,top,left,bottom,right,expected_width,expected_rows;
    uint32_t command_ms,idle_ms,total_ms;
};
/* Storage is borrowed for the entire engine lifetime. Source retains all row
 * bytes/padding; pixels holds only top-down Gray8 or RGBRGB... pixels. Frame
 * storage holds the current payload. The caller retains original input chunks
 * separately if a full wire journal is required. No allocator or I/O is used.
 */
struct ac_storage {
    unsigned char *frame,*source,*pixels;
    uint32_t frame_capacity,source_capacity,pixel_capacity;
};
struct ac_state {
    struct ac_config config;
    struct ac_storage storage;
    uint32_t result,error,operation,status,command,tx_part,issued,ownership,job_possible,cancel;
    uint32_t event,page_complete,aborted,frames,wire_bytes,drain_frames,drain_bytes;
    uint32_t header_bytes,payload_bytes,payload_size,source_bytes,source_used,pixel_bytes,width,stride,rows;
    uint32_t last_write_known,last_write_actual,last_write_requested;
    uint64_t now,finish_at,command_at,idle_at;
    unsigned char header[32],command_header[32],template_bytes[100],settings[100],reported[100];
};
/* Fresh state only, non-overlapping valid storage, serialized calls. The
 * explicit config selects a profile; it does not discover hardware abilities.
 */
int ac_begin(struct ac_state *,const struct ac_config *,const struct ac_storage *,uint64_t now_ms);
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
