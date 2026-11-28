/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_ASYNC_WIN32_H
#define M1136_TWAIN_ASYNC_WIN32_H
#include "twain_core.h"
/* One bound capture worker per module. Application calls are serialized;
 * worker data is read only after a successful thread wait. A counted self-
 * module reference spans startup, worker, result and page ownership. It is
 * released only after settled page/capture/GDI cleanup, retained on unknown
 * ownership. Normal API callers still hold their module while invoking an
 * entry/callback. No permanent PIN, hard thread termination or guessed cleanup. */
const struct tw_async_backend *tw_async_win32_backend(void);
uint16_t tw_async_win32_request_cancel(void *);
#endif
