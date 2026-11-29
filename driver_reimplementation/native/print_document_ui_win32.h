/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_PRINT_DOCUMENT_UI_WIN32_H
#define M1136_PRINT_DOCUMENT_UI_WIN32_H

#include "print_queue_win32.h"

/* Win32 CPSUI structures used by the document property sheet. */
struct pui_document {
    uint16_t size, reserved;
    void *printer;
    const uint16_t *name;
    const unsigned char *input;
    unsigned char *output;
    uint32_t output_bytes, mode;
};

typedef intptr_t (PQ_CALL *pui_compose)(void *, uint32_t, intptr_t, intptr_t);
struct pui_info {
    uint16_t size, version, flags, reason;
    void *sheet;
    pui_compose compose;
    intptr_t init;
    uintptr_t data, result;
};

struct pui_header {
    uint16_t size, flags;
    const uint16_t *title;
    void *parent, *instance;
    uintptr_t icon;
};

struct pui_result {
    uint16_t size, reserved;
    void *page;
    intptr_t result;
};

struct pui_choice {
    uint16_t size;
    uint8_t flags, style;
    const uint16_t *name;
    uintptr_t icon;
    intptr_t parameter;
    uintptr_t reserved[2];
};

struct pui_type {
    uint16_t size;
    uint8_t kind, flags;
    uint16_t count, first_control;
    struct pui_choice *choices;
    uint16_t style, reserved_words[3];
    uintptr_t reserved[3];
};

union pui_selection {
    int32_t index;
    uint16_t *text;
};

struct pui_option {
    uint16_t size;
    uint8_t level, page_index;
    uint32_t flags;
    uintptr_t data;
    const uint16_t *name;
    union pui_selection selected;
    void *extended;
    struct pui_type *type;
    uint32_t help;
    uint8_t public_id, item_id;
    uint16_t reserved_word;
    void *extension;
    uintptr_t reserved[3];
};

struct pui_callback {
    uint16_t size, reason;
    void *window;
    struct pui_option *items;
    uint16_t count, flags;
    struct pui_option *current;
    union pui_selection old;
    uintptr_t data, result;
};

struct pui_page {
    uint16_t size, flags;
    void *instance;
    const uint16_t *caller;
    uintptr_t data;
    const uint16_t *help_file;
    int32_t (PQ_CALL *callback)(struct pui_callback *);
    struct pui_option *items;
    void *pages;
    uint16_t count, page_count;
    uintptr_t icon;
    const uint16_t *name;
    uint16_t caller_version, item_version;
    uintptr_t reserved[4];
};

int32_t PQ_CALL DrvDocumentPropertySheets(struct pui_info *, intptr_t);

#endif
