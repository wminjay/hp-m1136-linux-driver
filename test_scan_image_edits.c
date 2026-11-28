/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic input only. */
#include "scan_image_edits.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static uint32_t read32(void) {
    unsigned char b[4];
    assert(fread(b, 1, 4, stdin) == 4);
    return (uint32_t)b[0] | (uint32_t)b[1] << 8 | (uint32_t)b[2] << 16 | (uint32_t)b[3] << 24;
}
static void write32(uint32_t v) {
    unsigned char b[4] = {(unsigned char)v, (unsigned char)(v >> 8),
                          (unsigned char)(v >> 16), (unsigned char)(v >> 24)};
    assert(fwrite(b, 1, 4, stdout) == 4);
}
static void emit(const struct te_list *p) {
    write32(p->count);
    for (uint32_t i = 0; i < p->count; i++) {
        write32(p->records[i].kind);
        write32((uint32_t)p->records[i].value);
    }
}
static int replay(void) {
    assert(read32() == 0x31454953);
    uint32_t count = read32();
    assert(count && count < 10000);
    for (uint32_t i = 0; i < count; i++) {
        uint32_t op = read32();
        int32_t current = (int32_t)read32();
        uint16_t selected = (uint16_t)read32();
        uint32_t kind = read32();
        int32_t value = (int32_t)read32(), got = 0;
        struct te_list lists[3];
        for (unsigned j = 0; j < 3; j++) {
            te_reset(&lists[j]);
            uint32_t n = read32();
            assert(n < TE_CAPACITY);
            for (uint32_t k = 0; k < n; k++) {
                uint32_t type = read32();
                int32_t v = (int32_t)read32();
                assert(!te_add(&lists[j], type, v));
            }
        }
        assert(current >= -1 && current <= 1 && op <= 1);
        struct te_list *image = current < 0 ? NULL : &lists[1 + current];
        assert(!(op ? sie_set(&lists[0], image, kind, value)
                    : sie_get(&lists[0], image, selected, kind, &got)));
        write32((uint32_t)got);
        for (unsigned j = 0; j < 3; j++) emit(&lists[j]);
    }
    assert(getchar() == EOF);
    return 0;
}
static int scrolls(void) {
    uint32_t count = read32();
    assert(count && count < 1000);
    for (uint32_t i = 0; i < count; i++) {
        int32_t current = (int32_t)read32(), last = (int32_t)read32();
        uint32_t code = read32();
        int32_t position = (int32_t)read32();
        uint32_t same = read32();
        struct sil_list list;
        void *items[2];
        assert(!sil_initialize(&list, items, 2));
        assert(!sil_add(&list, (void *)(uintptr_t)1) && !sil_add(&list, (void *)(uintptr_t)2));
        assert(!sil_select(&list, current));
        uint16_t changed = 0;
        if (same) assert(!sie_scroll(&list, &last, code, position, &changed));
        write32((uint32_t)list.current);
        write32((uint32_t)last);
        write32(changed);
        assert(list.count == 2 && items[0] == (void *)(uintptr_t)1 && items[1] == (void *)(uintptr_t)2);
    }
    assert(getchar() == EOF);
    return 0;
}
static int chain(void) {
    struct te_list banks[3];
    for (unsigned j = 0; j < 3; j++) {
        te_reset(&banks[j]);
        uint32_t count = read32();
        assert(count < TE_CAPACITY);
        for (uint32_t k = 0; k < count; k++) {
            uint32_t kind = read32();
            int32_t value = (int32_t)read32();
            assert(!te_add(&banks[j], kind, value));
        }
    }
    struct sil_list list;
    void *images[2];
    assert(!sil_initialize(&list, images, 2));
    assert(!sil_add(&list, &banks[1]) && !sil_add(&list, &banks[2]));
    assert(!sil_select(&list, 0));
    int32_t last = 0;
    uint32_t count = read32();
    assert(count && count < 100);
    for (uint32_t i = 0; i < count; i++) {
        int32_t index = (int32_t)read32();
        uint32_t kind = read32();
        int32_t value = (int32_t)read32();
        uint16_t changed;
        assert(!sie_scroll(&list, &last, 8, index, &changed));
        void *selected;
        assert(!sil_get(&list, UINT32_MAX, &selected) && selected);
        assert(!sie_set(&banks[0], selected, kind, value));
        write32((uint32_t)list.current);
        write32((uint32_t)last);
        write32(changed);
        for (unsigned j = 0; j < 3; j++) emit(&banks[j]);
    }
    assert(getchar() == EOF);
    return 0;
}
static void boundaries(void) {
    struct te_list defaults, image, save_defaults, save_image;
    te_reset(&defaults);
    te_reset(&image);
    assert(!te_add(&defaults, 2, 17) && !te_add(&image, 2, -29));
    int32_t out = 99;
    assert(!sie_get(&defaults, &image, 1, 2, &out) && out == -29);
    assert(!sie_get(&defaults, &image, 0, 2, &out) && out == 17);
    assert(!sie_get(&defaults, NULL, 1, 2, &out) && out == 0);
    assert(!sie_get(&defaults, NULL, 1, 6, &out) && out == 100);
    for (unsigned side = 0; side < 2; side++) {
        te_reset(&defaults);
        te_reset(&image);
        struct te_list *full = side ? &image : &defaults;
        for (unsigned i = 0; i < TE_CAPACITY; i++) assert(!te_add(full, 4, 1));
        save_defaults = defaults;
        save_image = image;
        assert(sie_set(&defaults, &image, 2, 7) == TE_MEMORY);
        assert(!memcmp(&defaults, &save_defaults, sizeof(defaults)));
        assert(!memcmp(&image, &save_image, sizeof(image)));
        assert(!sie_set(&defaults, &image, 4, -7));
        assert(defaults.count == 1 && image.count == 1);
    }
    save_defaults = defaults;
    save_image = image;
    const uint32_t unsupported[] = {0, 1, 5, 6, 11, UINT32_MAX};
    for (unsigned i = 0; i < sizeof(unsupported) / sizeof(*unsupported); i++)
        assert(sie_set(&defaults, &image, unsupported[i], 1) == TE_BADVALUE);
    assert(sie_set(&defaults, &defaults, 2, 1) == TE_BADVALUE);
    assert(sie_set(&defaults, (struct te_list *)((unsigned char *)&defaults + 4), 2, 1) == TE_BADVALUE);
    assert(sie_set(NULL, &image, 2, 1) == TE_BADVALUE);
    assert(sie_set((struct te_list *)(UINTPTR_MAX-3), &image, 2, 1) == TE_BADVALUE);
    assert(sie_set(&defaults, (struct te_list *)(UINTPTR_MAX-3), 2, 1) == TE_BADVALUE);
    out = 99;
    assert(sie_get(&defaults, &image, 2, 2, &out) == TE_BADVALUE && out == 99);
    assert(sie_get(&defaults, &image, 1, 11, &out) == TE_BADVALUE && out == 99);
    assert(sie_get(&defaults, &image, 1, 2, NULL) == TE_BADVALUE);
    assert(sie_get(&defaults, &image, 1, 2, (int32_t *)&defaults) == TE_BADVALUE);
    assert(sie_get(&defaults, &image, 1, 2, (int32_t *)&image) == TE_BADVALUE);
    assert(sie_get(&defaults, &image, 1, 2, (int32_t *)(UINTPTR_MAX-1)) == TE_BADVALUE);
    assert(!memcmp(&defaults, &save_defaults, sizeof(defaults)));
    assert(!memcmp(&image, &save_image, sizeof(image)));
    image.count = TE_CAPACITY + 1;
    assert(sie_set(&defaults, &image, 2, 1) == TE_BADVALUE);
    assert(sie_get(&defaults, &image, 1, 2, &out) == TE_BADVALUE && out == 99);
    struct sil_list list;
    void *items[2];
    assert(!sil_initialize(&list, items, 2));
    assert(!sil_add(&list, &defaults) && !sil_add(&list, &image));
    struct sil_list before = list;
    int32_t last = 1;
    uint16_t changed = 99;
    assert(sie_scroll(&list, &last, 8, 2, &changed) == TE_BADVALUE);
    assert(last == 1 && changed == 99 && !memcmp(&list, &before, sizeof(list)));
    assert(sie_scroll(&list, &list.current, 8, 0, &changed) == TE_BADVALUE);
    assert(sie_scroll(&list, &last, 8, 0, (uint16_t *)&last) == TE_BADVALUE);
    assert(sie_scroll(&list, (int32_t *)items, 8, 0, &changed) == TE_BADVALUE);
    assert(sie_scroll(&list, &last, 8, 0, (uint16_t *)items) == TE_BADVALUE);
    assert(sie_scroll(&list, NULL, 8, 0, &changed) == TE_BADVALUE);
    assert(sie_scroll(&list, &last, 8, 0, NULL) == TE_BADVALUE);
    assert(!memcmp(&list, &before, sizeof(list)));
    list.uncertain = 1;
    assert(sie_scroll(&list, &last, 8, 0, &changed) == 5 && last == 1 && changed == 99);
}
int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--vectors")) return replay();
    if (argc == 2 && !strcmp(argv[1], "--scrolls")) return scrolls();
    if (argc == 2 && !strcmp(argv[1], "--chain")) return chain();
    assert(argc == 1);
    boundaries();
    puts("PASS per-image edit routing ownership, budgets and atomicity; synthetic only");
    return 0;
}
