/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_PROCESSOR_WIN32_H
#define M1136_PRINT_PROCESSOR_WIN32_H
#include <stdint.h>

#if defined(_WIN32)
#define MPP_CALL __stdcall
#define MPP_IMPORT __declspec(dllimport)
#else
#define MPP_CALL
#define MPP_IMPORT
#endif

struct mpp_open_data {
    void *mode;
    const uint16_t *datatype, *parameters, *document;
    uint32_t job_id;
    const uint16_t *output, *printer;
};

struct mpp_doc_info {
    const uint16_t *document, *output, *datatype;
};

void *MPP_CALL OpenPrintProcessor(const uint16_t *, const struct mpp_open_data *);
int MPP_CALL ClosePrintProcessor(void *);
int MPP_CALL ControlPrintProcessor(void *, uint32_t);
int MPP_CALL PrintDocumentOnPrintProcessor(void *, const uint16_t *);
int MPP_CALL EnumPrintProcessorDatatypesW(const uint16_t *, const uint16_t *, uint32_t,
    unsigned char *, uint32_t, uint32_t *, uint32_t *);
uint32_t MPP_CALL GetPrintProcessorCapabilities(const uint16_t *, uint32_t,
    unsigned char *, uint32_t, uint32_t *);

#endif
