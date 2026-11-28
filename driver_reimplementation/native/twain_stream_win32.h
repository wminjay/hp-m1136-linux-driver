/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_STREAM_WIN32_H
#define M1136_TWAIN_STREAM_WIN32_H
#include "twain_core.h"
/* Bound acquisition owner: streaming NoUI/Accept, retained legacy Preview.
 * One serialized Source per module. Counted module ownership spans worker,
 * ready queue and application-owned image leases, including unknown failures. */
const struct tw_async_backend *tw_bound_async_backend(void);
const struct tw_stream_backend *tw_bound_stream_backend(void);
uint16_t tw_bound_request_cancel(void *);
int tw_bound_release(void *, const struct tw_page *);
#endif
