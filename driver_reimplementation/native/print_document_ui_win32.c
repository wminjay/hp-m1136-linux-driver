/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_document_ui_win32.h"
#include "print_mode.h"

#if defined(_WIN32)
#define IMPORT __declspec(dllimport)
#else
#define IMPORT
#endif

IMPORT void *PQ_CALL GetProcessHeap(void);
IMPORT void *PQ_CALL HeapAlloc(void *, uint32_t, size_t);
IMPORT int PQ_CALL HeapFree(void *, uint32_t, void *);
IMPORT int PQ_CALL GetModuleHandleExW(uint32_t, const uint16_t *, void **);
IMPORT int PQ_CALL MessageBoxW(void *, const uint16_t *, const uint16_t *, uint32_t);

enum {
    UI_VERSION = 0x100, UI_UNICODE = 1, UI_INIT = 0, UI_HEADER = 1, UI_DESTROY = 2,
    UI_RESULT = 3, UI_ADD_PAGE_W = 3, UI_TREE_PAGE = 4, UI_CAN_EDIT = 1,
    UI_APPLY = 6, UI_REJECT_APPLY = 3, UI_APPLIED = 4, UI_OK = 1,
    UI_DM_OUT = 2, UI_DM_IN = 8, UI_DM_READONLY = 0x20,
    UI_DM_NON_MODAL = 0x40000000, UI_ICON_DOCUMENT = 64059,
    UI_UDARROW = 2, UI_COMBO = 6, UI_DISABLED = 0x20,
    UI_MAX_PAPERS = 128, UI_MAX_BINS = 17, UI_MAX_MEDIA = 12, UI_BASIC_OPTIONS = 7
};

static const uint16_t title[] = u"M1136 Printing Preferences";

struct document_ui {
    struct pui_document *document;
    struct pui_page page;
    struct pui_option items[UI_BASIC_OPTIONS + 1];
    struct pui_type types[UI_BASIC_OPTIONS + 1];
    struct pui_choice paper_choices[UI_MAX_PAPERS], bin_choices[UI_MAX_BINS];
    struct pui_choice copies_choices[2], toner_choices[2], orientation_choices[2], ret_choices[2];
    struct pui_choice collate_choices[2];
    struct pui_choice media_choices[UI_MAX_MEDIA];
    uint16_t papers[UI_MAX_PAPERS], bins[UI_MAX_BINS];
    uint16_t paper_names[UI_MAX_PAPERS][64], bin_names[UI_MAX_BINS][24];
    uint32_t media[UI_MAX_MEDIA];
    uint16_t media_names[UI_MAX_MEDIA][64];
    void *page_handle;
    uint32_t bytes, applied;
    unsigned char modes[];
};

static uint32_t word(const unsigned char *p) {
    return p[0] | (uint32_t)p[1] << 8;
}

static void put_word(unsigned char *p, uint32_t value) {
    p[0] = (unsigned char)value;
    p[1] = (unsigned char)(value >> 8);
}

static int32_t mode_size(struct pui_document *document) {
    return DrvDocumentProperties(NULL, document->printer, NULL, NULL, NULL, 0);
}

static int known_document(const struct pui_document *document) {
    return document && document->size == sizeof(*document) && !document->reserved &&
        document->printer && (!(document->mode & UI_DM_IN) || document->input);
}

static const unsigned char *initial_input(struct pui_document *document) {
    return document->mode & UI_DM_IN ? document->input : NULL;
}

static int32_t direct(struct pui_document *document) {
    if (!known_document(document)) return -1;
    int32_t bytes = mode_size(document);
    if (bytes <= 0) return -1;
    document->output_bytes = (uint32_t)bytes;
    if (!document->mode || !document->output) return bytes;
    if (!(document->mode & UI_DM_OUT) || document->mode & ~(UI_DM_OUT | UI_DM_IN))
        return -1;
    return pq_copy_document_mode(document->printer, initial_input(document),
        document->output, bytes) ? UI_OK : -1;
}

static uint32_t selection(const uint16_t *values, uint32_t count, uint32_t selected) {
    for (uint32_t i = 0; i < count; i++)
        if (values[i] == selected) return i;
    return 0;
}

static void choice(struct pui_choice *option, const uint16_t *name) {
    *option = (struct pui_choice){.size = sizeof(*option), .name = name};
}

static void item(struct document_ui *ui, size_t index, const uint16_t *name, uint8_t kind,
                 struct pui_choice *choices, uint16_t count, int32_t current) {
    struct pui_type *type = &ui->types[index];
    *type = (struct pui_type){.size = sizeof(*type), .kind = kind, .count = count, .choices = choices};
    ui->items[index] = (struct pui_option){
        .size = sizeof(ui->items[index]), .name = name, .selected.index = current, .type = type,
        .public_id = (uint8_t)(100 + index), .item_id = (uint8_t)index,
        .flags = ui->document->mode & UI_DM_READONLY ? UI_DISABLED : 0,
    };
}

static int prepare_page(struct document_ui *ui) {
    void *printer = ui->document->printer;
    uint32_t papers = DrvDeviceCapabilities(printer, NULL, 2, NULL, NULL);
    uint32_t bins = DrvDeviceCapabilities(printer, NULL, 6, NULL, NULL);
    uint32_t copies = DrvDeviceCapabilities(printer, NULL, 18, NULL, NULL);
    if (!papers || papers > UI_MAX_PAPERS || !bins || bins > UI_MAX_BINS || !copies ||
        copies > 999 || DrvDeviceCapabilities(printer, NULL, 2, ui->papers, NULL) != papers ||
        DrvDeviceCapabilities(printer, NULL, 16, ui->paper_names, NULL) != papers ||
        DrvDeviceCapabilities(printer, NULL, 6, ui->bins, NULL) != bins ||
        DrvDeviceCapabilities(printer, NULL, 12, ui->bin_names, NULL) != bins)
        return 0;
    const unsigned char *mode = ui->modes;
    uint32_t public_size = word(mode + 68);
    if (public_size < 100 || public_size + 0x182 > ui->bytes) return 0;
    for (uint32_t i = 0; i < papers; i++) choice(&ui->paper_choices[i], ui->paper_names[i]);
    for (uint32_t i = 0; i < bins; i++) choice(&ui->bin_choices[i], ui->bin_names[i]);
    choice(&ui->copies_choices[0], NULL);
    choice(&ui->copies_choices[1], NULL);
    ui->copies_choices[1].icon = 1;
    ui->copies_choices[1].parameter = copies;
    choice(&ui->toner_choices[0], u"Off");
    choice(&ui->toner_choices[1], u"On");
    choice(&ui->orientation_choices[0], u"Portrait");
    choice(&ui->orientation_choices[1], u"Landscape");
    choice(&ui->ret_choices[0], u"Off");
    choice(&ui->ret_choices[1], u"On");
    choice(&ui->collate_choices[0], u"Off");
    choice(&ui->collate_choices[1], u"On");
    uint32_t current_copies = word(mode + 86);
    if (!current_copies || current_copies > copies) current_copies = 1;
    item(ui, 0, u"Paper size", UI_COMBO, ui->paper_choices, (uint16_t)papers,
        (int32_t)selection(ui->papers, papers, word(mode + 78)));
    item(ui, 1, u"Paper source", UI_COMBO, ui->bin_choices, (uint16_t)bins,
        (int32_t)selection(ui->bins, bins, word(mode + 88)));
    item(ui, 2, u"Copies", UI_UDARROW, ui->copies_choices, 2, (int32_t)current_copies);
    item(ui, 3, u"Toner save", UI_COMBO, ui->toner_choices, 2, (mode[public_size + 0x180] >> 3) & 1);
    item(ui, 4, u"Orientation", UI_COMBO, ui->orientation_choices, 2, word(mode + 76) == 2);
    item(ui, 5, u"Edge enhancement (RET)", UI_COMBO, ui->ret_choices, 2,
        (mode[public_size + 0x180] >> 2) & 1);
    uint32_t fields = DrvDeviceCapabilities(printer, NULL, 1, NULL, NULL);
    if (fields == UINT32_MAX) return 0;
    uint32_t collate_supported = public_size >= 102 && (fields & 0x8000);
    item(ui, 6, u"Collate copies", UI_COMBO, ui->collate_choices, 2,
        collate_supported && (word(mode + 72) & 0x8000) && word(mode + 100) == 1);
    if (!collate_supported) ui->items[6].flags |= UI_DISABLED;
    if (fields & 0x02000000) {
        uint32_t count = DrvDeviceCapabilities(printer, NULL, 35, NULL, NULL);
        if (public_size < 200 || !count || count > UI_MAX_MEDIA ||
            DrvDeviceCapabilities(printer, NULL, 35, ui->media, NULL) != count ||
            DrvDeviceCapabilities(printer, NULL, 34, ui->media_names, NULL) != count)
            return 0;
        uint32_t current = word(mode + 74) & 0x0200
            ? word(mode + 196) | word(mode + 198) << 16 : 1;
        uint32_t selected = 0;
        for (uint32_t i = 0; i < count; i++) {
            choice(&ui->media_choices[i], ui->media_names[i]);
            if (ui->media[i] == current) selected = i;
        }
        item(ui, UI_BASIC_OPTIONS, u"Media type", UI_COMBO, ui->media_choices,
            (uint16_t)count, (int32_t)selected);
    }
    return 1;
}

static int apply_preferences(struct document_ui *ui) {
    uint32_t paper = (uint32_t)ui->items[0].selected.index, bin = (uint32_t)ui->items[1].selected.index;
    uint32_t copies = (uint32_t)ui->items[2].selected.index, toner = (uint32_t)ui->items[3].selected.index;
    uint32_t orientation = (uint32_t)ui->items[4].selected.index;
    uint32_t ret_enabled = (uint32_t)ui->items[5].selected.index;
    uint32_t collate = (uint32_t)ui->items[6].selected.index;
    uint32_t media = (uint32_t)ui->items[UI_BASIC_OPTIONS].selected.index;
    uint32_t media_count = ui->types[UI_BASIC_OPTIONS].count;
    if (paper >= ui->types[0].count || bin >= ui->types[1].count || !copies ||
        copies > (uint32_t)ui->copies_choices[1].parameter || toner > 1 || orientation > 1 ||
        ret_enabled > 1 || collate > 1 ||
        (media_count && media >= media_count))
        return 0;
    unsigned char *working = ui->modes + ui->bytes;
    for (uint32_t i = 0; i < ui->bytes; i++) working[i] = ui->modes[i];
    /* Regenerate dimensions when changing the named paper. The configured
       field set is restored during the merge onto the queue's defaults. */
    put_word(working + 72, word(working + 72) & ~12u);
    put_word(working + 76, orientation + 1);
    put_word(working + 78, ui->papers[paper]);
    put_word(working + 86, copies);
    put_word(working + 88, ui->bins[bin]);
    if (!(ui->items[6].flags & UI_DISABLED)) {
        put_word(working + 72, word(working + 72) | 0x8000);
        put_word(working + 100, collate);
    }
    if (media_count) {
        put_word(working + 74, word(working + 74) | 0x0200);
        put_word(working + 196, ui->media[media]);
        put_word(working + 198, ui->media[media] >> 16);
    }
    unsigned char *options = working + word(working + 68) + 0x180;
    *options = (unsigned char)((*options & ~12u) | ret_enabled << 2 | toner << 3);
    return gm_sign(working, ui->bytes, PP_UNICODE) &&
           pq_copy_document_mode(ui->document->printer, working, working, (int32_t)ui->bytes);
}

static int32_t PQ_CALL page_event(struct pui_callback *event) {
    if (!event || event->size != sizeof(*event) || event->reason != UI_APPLY || !event->data)
        return 0;
    struct document_ui *ui = (void *)event->data;
    ui->applied = 0;
    if (ui->document->mode & UI_DM_READONLY) {
        event->result = UI_OK;
        return UI_APPLIED;
    }
    if (event->items != ui->items || event->count != ui->page.count || !apply_preferences(ui)) {
        (void)MessageBoxW(event->window, u"Could not apply the print settings.", title, 0x30);
        return UI_REJECT_APPLY;
    }
    ui->applied = 1;
    event->result = UI_OK;
    return UI_APPLIED;
}

static int32_t start_sheet(struct pui_info *info, struct pui_document *document) {
    if (!known_document(document) || !info->compose || info->data ||
        (document->mode & UI_DM_NON_MODAL) ||
        ((document->mode & UI_DM_OUT) && !document->output)) return -1;
    int32_t bytes = mode_size(document);
    if (bytes <= 0 || bytes > 131070) return -1;
    struct document_ui *ui = HeapAlloc(GetProcessHeap(), 8, sizeof(*ui) + 2u * (uint32_t)bytes);
    if (!ui) return -1;
    ui->document = document;
    ui->bytes = (uint32_t)bytes;
    void *instance = NULL;
    if (!GetModuleHandleExW(6, (const uint16_t *)(uintptr_t)DrvDocumentPropertySheets, &instance) ||
        !pq_copy_document_mode(document->printer, initial_input(document), ui->modes, bytes) ||
        !prepare_page(ui)) goto failed;
    ui->page = (struct pui_page){
        .size = sizeof(ui->page), .flags = document->mode & UI_DM_READONLY ? 0 : UI_CAN_EDIT,
        .instance = instance, .caller = title, .data = (uintptr_t)ui, .callback = page_event,
        .items = ui->items, .pages = (void *)(uintptr_t)UI_TREE_PAGE,
        .count = UI_BASIC_OPTIONS + (ui->types[UI_BASIC_OPTIONS].count != 0),
        .icon = UI_ICON_DOCUMENT, .name = u"Print settings", .caller_version = 0x100,
        .item_version = 0x100,
    };
    int32_t added = 0;
    intptr_t page = info->compose(info->sheet, UI_ADD_PAGE_W, (intptr_t)&ui->page,
        (intptr_t)&added);
    if (!page) goto failed;
    ui->page_handle = (void *)page;
    document->output_bytes = ui->bytes;
    info->data = (uintptr_t)ui;
    return 1;
failed:
    (void)HeapFree(GetProcessHeap(), 0, ui);
    return -1;
}

int32_t PQ_CALL DrvDocumentPropertySheets(struct pui_info *info, intptr_t parameter) {
    if (!info) return direct((void *)parameter);
    if (info->size != sizeof(*info) || info->version != UI_VERSION) return -1;
    struct document_ui *ui = (void *)info->data;
    switch (info->reason) {
    case UI_INIT:
        return start_sheet(info, (void *)parameter);
    case UI_HEADER: {
        struct pui_header *header = (void *)parameter;
        if (!header || header->size != sizeof(*header) || !(info->flags & UI_UNICODE)) return 0;
        header->title = title;
        header->flags = 2; /* No separate Apply button for this sheet. */
        header->icon = UI_ICON_DOCUMENT;
        return 1;
    }
    case UI_RESULT: {
        const struct pui_result *result = (void *)parameter;
        if (!ui || !result || result->size != sizeof(*result) || result->page != ui->page_handle)
            return 0;
        if (result->result == UI_OK && ui->applied && (ui->document->mode & UI_DM_OUT))
            for (uint32_t i = 0; i < ui->bytes; i++)
                ui->document->output[i] = ui->modes[ui->bytes + i];
        info->result = (uintptr_t)result->result;
        return 1;
    }
    case UI_DESTROY:
        info->data = 0;
        if (ui) (void)HeapFree(GetProcessHeap(), 0, ui);
        return 1;
    default:
        return 0;
    }
}
