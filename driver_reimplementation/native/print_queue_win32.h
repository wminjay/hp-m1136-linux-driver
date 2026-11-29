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
int PQ_CALL DrvPrinterEvent(const uint16_t *, int32_t, uint32_t, intptr_t);
uint32_t PQ_CALL DrvDeviceCapabilities(void *, const uint16_t *, uint16_t, void *,
                                       const unsigned char *);
int PQ_CALL DrvConvertDevMode(const uint16_t *, const unsigned char *, unsigned char *,
                             int32_t *, uint32_t);
/* Internal current-mode preparation for the document property sheet. */
int pq_copy_document_mode(void *, const unsigned char *, unsigned char *, int32_t);

/* Non-interactive size query, default output and public DEVMODEW merge. The
 * caller allocates output using the returned size and supplies complete
 * input storage of its declared size. UI uses a separate entry point.
 */
int32_t PQ_CALL DrvDocumentProperties(void *, void *, uint16_t *, unsigned char *,
                                       unsigned char *, uint32_t);

#endif
