/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "scan_image_edits.h"

static int range(const void *p, size_t n) {
    return p && (uintptr_t)p <= UINTPTR_MAX - n;
}
static int overlap(const void *a, size_t n, const void *b, size_t m) {
    return n && m && (uintptr_t)a < (uintptr_t)b + m && (uintptr_t)b < (uintptr_t)a + n;
}
static uint16_t lists(const struct te_list *defaults, const struct te_list *selected) {
    if (!range(defaults, sizeof(*defaults)) || !te_valid(defaults)) return TE_BADVALUE;
    if (selected && (!range(selected, sizeof(*selected)) ||
                     overlap(defaults, sizeof(*defaults), selected, sizeof(*selected)) ||
                     !te_valid(selected)))
        return TE_BADVALUE;
    return 0;
}
uint16_t sie_get(const struct te_list *defaults, const struct te_list *selected,
                 uint16_t use_selected, uint32_t kind, int32_t *value) {
    uint16_t cc = lists(defaults, selected);
    if (cc || use_selected > 1 || kind >= TE_KINDS || !range(value, sizeof(*value)))
        return TE_BADVALUE;
    if (overlap(value, sizeof(*value), defaults, sizeof(*defaults)) ||
        (selected && overlap(value, sizeof(*value), selected, sizeof(*selected))))
        return TE_BADVALUE;
    int32_t fallback = kind == 6 ? 100 : 0;
    *value = use_selected ? (selected ? te_get(selected, kind, fallback) : fallback)
                          : te_get(defaults, kind, fallback);
    return 0;
}
uint16_t sie_set(struct te_list *defaults, struct te_list *selected,
                 uint32_t kind, int32_t value) {
    uint16_t cc = lists(defaults, selected);
    if (cc || !((kind >= 2 && kind <= 4) || (kind >= 7 && kind <= 10)))
        return TE_BADVALUE;
    /* Original wrappers accept the complete int32 domain. UI range checking
     * belongs to the control layer, not the record-routing operation. */
    struct te_list next_default, next_image;
    te_copy(&next_default, defaults);
    te_copy(&next_image, selected ? selected : defaults);
    if (selected) {
        cc = te_set(&next_image, kind, value, 0);
    }
    if (!cc) cc = te_set(&next_default, kind, value, 0);
    if (!cc) {
        if (selected) te_copy(selected, &next_image);
        te_copy(defaults, &next_default);
    }
    return cc;
}
uint16_t sie_scroll(struct sil_list *images, int32_t *last, uint32_t code,
                    int32_t position, uint16_t *changed) {
    void *image;
    uint16_t cc = sil_get(images, UINT32_MAX, &image);
    if (cc) return cc;
    if (!range(last, sizeof(*last)) || !range(changed, sizeof(*changed))) return TE_BADVALUE;
    size_t storage = (size_t)images->capacity * sizeof(void *);
    if (overlap(last, sizeof(*last), images, sizeof(*images)) ||
        overlap(changed, sizeof(*changed), images, sizeof(*images)) ||
        overlap(last, sizeof(*last), images->items, storage) ||
        overlap(changed, sizeof(*changed), images->items, storage) ||
        overlap(last, sizeof(*last), changed, sizeof(*changed))) return TE_BADVALUE;
    if (code == 8 && position != *last) {
        cc = sil_select(images, position);
        if (cc) return cc;
        *last = position;
        *changed = 1;
    } else {
        *changed = 0;
    }
    return 0;
}
