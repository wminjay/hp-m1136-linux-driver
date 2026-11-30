/* SPDX-License-Identifier: GPL-2.0-or-later */
#define _POSIX_C_SOURCE 200809L
#include <sane/sane.h>
#include <sane/saneopts.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define API(name) sane_m1136smoke_##name
#define OPTIONS (SANE_CAP_SOFT_SELECT | SANE_CAP_SOFT_DETECT)
#define EDGE(name, limits) \
    {name, name, name, SANE_TYPE_FIXED, SANE_UNIT_MM, sizeof(SANE_Word), OPTIONS, SANE_CONSTRAINT_RANGE, {.range = limits}}
enum { COUNT, MODE, DPI, LEFT, TOP, RIGHT, BOTTOM, SOURCE, OPTION_COUNT };
enum { GRAY, COLOR, LINEART };
enum scan_case { VALID, SHORT_FULL, SHORT_PARTIAL, EXTRA_FULL, EXTRA_PARTIAL, ZERO, DELAY };

static const SANE_Device device = {"flatbed", "Synthetic", "M1136Lineart7Smoke", "flatbed scanner"};
static const SANE_Device *devices[] = {&device, NULL};
static const SANE_String_Const modes[] = {"Gray", "Color", "Lineart", NULL};
static const SANE_String_Const sources[] = {"Flatbed", NULL};
static const SANE_Word dpi[] = {1, 150};
static const SANE_Range x_range = {0, SANE_FIX(215.9), 0};
static const SANE_Range y_range = {0, SANE_FIX(296.926), 0};
static const char *const cases[] = {"valid", "short-full", "short-partial", "extra-full", "extra-partial", "zero", "delay"};
static const SANE_Option_Descriptor options[] = {
    {"", "", "", SANE_TYPE_INT, SANE_UNIT_NONE, sizeof(SANE_Word), SANE_CAP_SOFT_DETECT, SANE_CONSTRAINT_NONE, {0}},
    {SANE_NAME_SCAN_MODE, "", "", SANE_TYPE_STRING, SANE_UNIT_NONE, 8, OPTIONS, SANE_CONSTRAINT_STRING_LIST, {.string_list = modes}},
    {SANE_NAME_SCAN_RESOLUTION, "", "", SANE_TYPE_INT, SANE_UNIT_DPI, sizeof(SANE_Word), OPTIONS, SANE_CONSTRAINT_WORD_LIST, {.word_list = dpi}},
    EDGE(SANE_NAME_SCAN_TL_X, &x_range),
    EDGE(SANE_NAME_SCAN_TL_Y, &y_range),
    EDGE(SANE_NAME_SCAN_BR_X, &x_range),
    EDGE(SANE_NAME_SCAN_BR_Y, &y_range),
    {SANE_NAME_SCAN_SOURCE, "", "", SANE_TYPE_STRING, SANE_UNIT_NONE, 8, OPTIONS, SANE_CONSTRAINT_STRING_LIST, {.string_list = sources}},
};

struct scan {
    int mode, scenario, cursor, length;
    int zero_emitted, delay_spent, active;
    SANE_Word edges[4];
};

SANE_Status API(init)(SANE_Int *version, SANE_Auth_Callback authenticate) {
    (void)authenticate;
    if (version) *version = SANE_VERSION_CODE(SANE_CURRENT_MAJOR, 0, 1);
    return SANE_STATUS_GOOD;
}
void API(exit)(void) {}
SANE_Status API(get_devices)(const SANE_Device ***list, SANE_Bool local_only) {
    (void)local_only;
    *list = devices;
    return SANE_STATUS_GOOD;
}
SANE_Status API(open)(SANE_String_Const name, SANE_Handle *handle) {
    if (*name && strcmp(name, device.name)) return SANE_STATUS_INVAL;
    struct scan *scan = calloc(1, sizeof(*scan));
    if (!scan) return SANE_STATUS_NO_MEM;
    scan->edges[2] = x_range.max;
    scan->edges[3] = y_range.max;
    *handle = scan;
    return SANE_STATUS_GOOD;
}
void API(close)(SANE_Handle handle) { free(handle); }
const SANE_Option_Descriptor *API(get_option_descriptor)(SANE_Handle handle, SANE_Int index) {
    return handle && index >= 0 && index < OPTION_COUNT ? &options[index] : NULL;
}
SANE_Status API(control_option)(SANE_Handle handle, SANE_Int index, SANE_Action action, void *value, SANE_Int *info) {
    struct scan *scan = handle;
    SANE_Word *word = value;
    if (info) *info = 0;
    if (!value || !API(get_option_descriptor)(handle, index)) return SANE_STATUS_INVAL;
    if (action == SANE_ACTION_GET_VALUE) {
        switch (index) {
        case COUNT: *word = OPTION_COUNT; break;
        case MODE: strcpy(value, modes[scan->mode]); break;
        case DPI: *word = dpi[1]; break;
        case SOURCE: strcpy(value, sources[0]); break;
        default: *word = scan->edges[index - LEFT]; break;
        }
        return SANE_STATUS_GOOD;
    }
    if (action != SANE_ACTION_SET_VALUE || index == COUNT) return SANE_STATUS_INVAL;
    if (index == MODE) {
        for (int mode = 0; modes[mode]; ++mode) {
            if (strcmp(value, modes[mode]) == 0) {
                scan->mode = mode;
                if (info) *info = SANE_INFO_RELOAD_PARAMS;
                return SANE_STATUS_GOOD;
            }
        }
        return SANE_STATUS_INVAL;
    }
    if (index == DPI) return *word == dpi[1] ? SANE_STATUS_GOOD : SANE_STATUS_INVAL;
    if (index == SOURCE) return !strcmp(value, sources[0]) ? SANE_STATUS_GOOD : SANE_STATUS_INVAL;
    scan->edges[index - LEFT] = *word;
    return SANE_STATUS_GOOD;
}
static int stride(const struct scan *scan) {
    return scan->mode == COLOR ? 9 : scan->mode == LINEART ? 1 : 3;
}
SANE_Status API(get_parameters)(SANE_Handle handle, SANE_Parameters *params) {
    const struct scan *scan = handle;
    *params = (SANE_Parameters){.format = scan->mode == COLOR ? SANE_FRAME_RGB : SANE_FRAME_GRAY,
        .last_frame = SANE_TRUE, .bytes_per_line = stride(scan), .pixels_per_line = 3,
        .lines = 2, .depth = scan->mode == LINEART ? 1 : 8};
    return SANE_STATUS_GOOD;
}
SANE_Status API(start)(SANE_Handle handle) {
    struct scan *scan = handle;
    const char *config = getenv("M1136_SMOKE_CASE_FILE");
    FILE *source = config ? fopen(config, "r") : NULL;
    if (!source) return SANE_STATUS_IO_ERROR;
    char name[32];
    int parsed = fscanf(source, "%31s", name);
    if (fclose(source) != 0 || parsed != 1) return SANE_STATUS_IO_ERROR;
    int chosen = 0;
    while ((size_t)chosen < sizeof(cases) / sizeof(cases[0]) && strcmp(name, cases[chosen]))
        ++chosen;
    if ((size_t)chosen == sizeof(cases) / sizeof(cases[0])) return SANE_STATUS_INVAL;
    scan->scenario = chosen;
    scan->cursor = scan->zero_emitted = scan->delay_spent = 0;
    scan->length = stride(scan) * 2;
    if (chosen == SHORT_FULL) scan->length -= stride(scan);
    if (chosen == SHORT_PARTIAL) scan->length -= stride(scan) - 1;
    if (chosen == EXTRA_FULL) scan->length += stride(scan);
    if (chosen == EXTRA_PARTIAL) ++scan->length;
    scan->active = 1;
    return SANE_STATUS_GOOD;
}
SANE_Status API(read)(SANE_Handle handle, SANE_Byte *data, SANE_Int maximum, SANE_Int *length) {
    struct scan *scan = handle;
    *length = 0;
    if (!scan->active) return SANE_STATUS_CANCELLED;
    if (scan->scenario == ZERO && !scan->zero_emitted++)
        return SANE_STATUS_GOOD;
    if (scan->scenario == DELAY && !scan->delay_spent++) {
        struct timespec delay = {.tv_sec = 17};
        while (nanosleep(&delay, &delay) < 0 && errno == EINTR) {}
    }
    int remaining = scan->length - scan->cursor;
    if (!remaining) return SANE_STATUS_EOF;
    int count = remaining < maximum ? remaining : maximum;
    static const unsigned char lineart[] = {0xa0, 0x40};
    for (int i = 0; i < count; ++i) {
        int offset = scan->cursor + i;
        data[i] = offset >= stride(scan) * 2 ? 0x6f
                : scan->mode == LINEART ? lineart[offset] : (unsigned char)(offset * 10);
    }
    scan->cursor += count;
    *length = count;
    return SANE_STATUS_GOOD;
}
void API(cancel)(SANE_Handle handle) { ((struct scan *)handle)->active = 0; }
SANE_Status API(set_io_mode)(SANE_Handle handle, SANE_Bool nonblocking) {
    (void)handle;
    return nonblocking ? SANE_STATUS_UNSUPPORTED : SANE_STATUS_GOOD;
}
SANE_Status API(get_select_fd)(SANE_Handle handle, SANE_Int *fd) {
    (void)handle; (void)fd;
    return SANE_STATUS_UNSUPPORTED;
}
