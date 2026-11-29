/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_QUEUE_WIN32_H
#define M1136_PRINT_QUEUE_WIN32_H

#include <stdint.h>

#if defined(_WIN32)
#define PQ_CALL __stdcall
#else
#define PQ_CALL
#endif

int32_t PQ_CALL DrvDocumentEvent(void *, void *, int32_t, uint32_t, void *,
                                  uint32_t, void *);

/* Non-interactive size query and default DEVMODEW output. The caller allocates
 * the buffer using the returned size. UI and input-mode merging are separate.
 */
int32_t PQ_CALL DrvDocumentProperties(void *, void *, uint16_t *, unsigned char *,
                                       unsigned char *, uint32_t);

#endif
