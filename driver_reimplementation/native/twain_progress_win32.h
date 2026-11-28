/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_TWAIN_PROGRESS_WIN32_H
#define M1136_TWAIN_PROGRESS_WIN32_H
#include "twain_core.h"
/* Single modeless progress dialog, created/destroyed by serialized GUI calls.
 * Clean optional-window startup failure permits acquisition without the view.
 * Uncertain window/module ownership is retained and forbids retry. close must
 * run only after worker/result/page settlement, on the creating thread.
 * Each synchronous caller still holds its normal module reference. */
uint16_t tw_progress_win32_open(void *,int,void *,uint16_t (*)(void *));
void *tw_progress_win32_target(void);
uint16_t tw_progress_win32_close(void *);
int tw_progress_win32_event(void *,const void *);
/* update uses only its immutable HWND context and PostMessage, and is safe
 * for the acquisition worker. Other methods belong to the GUI thread. */
void tw_progress_win32_update(void *,uint16_t,uint32_t,uint32_t);
int tw_progress_win32_cancelled(void *);
void tw_progress_win32_memory(void *,uint32_t,uint32_t);
#endif
