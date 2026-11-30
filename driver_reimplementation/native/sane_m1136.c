/* SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include "scan_contrast.h"
#include <sane/sane.h>
#include <sane/saneopts.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <spawn.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

#ifndef M1136_SANE_WORKER
#define M1136_SANE_WORKER "/usr/bin/m1136-sane-capture-worker"
#endif
#ifndef M1136_SANE_FULL_PLATEN_600
#define M1136_SANE_FULL_PLATEN_600 0
#endif
#ifndef M1136_SANE_FULL_PLATEN_600_GRAY
#define M1136_SANE_FULL_PLATEN_600_GRAY 0
#endif
#ifndef M1136_SANE_1200_GRAY_ROI
#define M1136_SANE_1200_GRAY_ROI 0
#endif

/* Keep these bounds in sync with scanner_capture_profile.py. The package
 * builds this separate candidate only when explicitly requested. */
enum { FULL_WIDTH_MIN = 5000, FULL_WIDTH_MAX = 5200, FULL_ROWS_MIN = 6900, FULL_ROWS_MAX = 7100,
       FULL_PIXEL_LIMIT = 36u * 1024u * 1024u, FULL_SPOOL_BYTES = 112u * 1024u * 1024u };

#define API(name) sane_m1136_##name
enum { COUNT, MODE, RESOLUTION, LEFT, TOP, RIGHT, BOTTOM, SOURCE, THRESHOLD, PREVIEW, BRIGHTNESS, CONTRAST,
#if M1136_SANE_1200_GRAY_ROI
       PREPARE_1200,
#endif
       OPTION_COUNT };
enum { PREVIEW_MAX_DPI = 150 };
enum scan_mode { MODE_GRAY, MODE_COLOR, MODE_LINEART };
_Static_assert(ATOMIC_INT_LOCK_FREE == 2, "SANE cancellation requires a signal-safe flag");

static const SANE_Device device = {"flatbed", "HP", "LaserJet M1136 MFP (independent)", "flatbed scanner"};
static const SANE_Device *const devices[] = {&device, NULL};
static const SANE_Device *const no_devices[] = {NULL};
static const SANE_String_Const modes[] = {
    SANE_VALUE_SCAN_MODE_GRAY, SANE_VALUE_SCAN_MODE_COLOR, SANE_VALUE_SCAN_MODE_LINEART, NULL,
};
static const SANE_String_Const sources[] = {"Flatbed", NULL};
static const SANE_Word resolutions[] = {4, 75, 150, 300, 600};
static const SANE_Range x_range = {0, SANE_FIX(215.9), 0};
static const SANE_Range y_range = {0, SANE_FIX(296.926), 0};
static const SANE_Range threshold_range = {0, 100, 1};
static const SANE_Range tone_range = {SANE_FIX(-100), SANE_FIX(100), 0};
#define OPTIONS (SANE_CAP_SOFT_SELECT | SANE_CAP_SOFT_DETECT)
#define COORD(name, label, description, limit) \
    {name, label, description, SANE_TYPE_FIXED, SANE_UNIT_MM, sizeof(SANE_Word), OPTIONS, SANE_CONSTRAINT_RANGE, {.range = limit}}
#define LINEART_THRESHOLD(capabilities) \
    {SANE_NAME_THRESHOLD, SANE_TITLE_THRESHOLD, SANE_DESC_THRESHOLD, SANE_TYPE_INT, SANE_UNIT_PERCENT, \
     sizeof(SANE_Word), capabilities, SANE_CONSTRAINT_RANGE, {.range = &threshold_range}}
#define IMAGE_TONE(name, title, description, capabilities) \
    {name, title, description, SANE_TYPE_FIXED, SANE_UNIT_PERCENT, sizeof(SANE_Word), capabilities, \
     SANE_CONSTRAINT_RANGE, {.range = &tone_range}}
#if M1136_SANE_1200_GRAY_ROI
#define PREPARE_1200_OPTION(capabilities) \
    {"gray-1200-roi", "Set the fixed 1200 dpi Gray8 scan area", \
     "Set the one-inch square at x=25.4 mm, y=25.4 mm. Choose the resolution separately.", \
     SANE_TYPE_BUTTON, SANE_UNIT_NONE, 0, capabilities, SANE_CONSTRAINT_NONE, {0}}
#define PREPARE_1200_CAPABILITIES (OPTIONS | SANE_CAP_ADVANCED)
#endif
static const SANE_Option_Descriptor options[] = {
    {"", "Number of options", "Number of options", SANE_TYPE_INT, SANE_UNIT_NONE, sizeof(SANE_Word), SANE_CAP_SOFT_DETECT, SANE_CONSTRAINT_NONE, {0}},
    {SANE_NAME_SCAN_MODE, SANE_TITLE_SCAN_MODE, SANE_DESC_SCAN_MODE, SANE_TYPE_STRING, SANE_UNIT_NONE, sizeof(SANE_VALUE_SCAN_MODE_LINEART), OPTIONS, SANE_CONSTRAINT_STRING_LIST, {.string_list = modes}},
    {SANE_NAME_SCAN_RESOLUTION, SANE_TITLE_SCAN_RESOLUTION, SANE_DESC_SCAN_RESOLUTION, SANE_TYPE_INT, SANE_UNIT_DPI, sizeof(SANE_Word), OPTIONS, SANE_CONSTRAINT_WORD_LIST, {.word_list = resolutions}},
    COORD(SANE_NAME_SCAN_TL_X, SANE_TITLE_SCAN_TL_X, SANE_DESC_SCAN_TL_X, &x_range),
    COORD(SANE_NAME_SCAN_TL_Y, SANE_TITLE_SCAN_TL_Y, SANE_DESC_SCAN_TL_Y, &y_range),
    COORD(SANE_NAME_SCAN_BR_X, SANE_TITLE_SCAN_BR_X, SANE_DESC_SCAN_BR_X, &x_range),
    COORD(SANE_NAME_SCAN_BR_Y, SANE_TITLE_SCAN_BR_Y, SANE_DESC_SCAN_BR_Y, &y_range),
    {SANE_NAME_SCAN_SOURCE, SANE_TITLE_SCAN_SOURCE, SANE_DESC_SCAN_SOURCE, SANE_TYPE_STRING, SANE_UNIT_NONE, 8, OPTIONS, SANE_CONSTRAINT_STRING_LIST, {.string_list = sources}},
    LINEART_THRESHOLD(OPTIONS),
    {SANE_NAME_PREVIEW, SANE_TITLE_PREVIEW, "Use up to 150 dpi for a preview scan.", SANE_TYPE_BOOL, SANE_UNIT_NONE,
     sizeof(SANE_Word), OPTIONS, SANE_CONSTRAINT_NONE, {0}},
    IMAGE_TONE(SANE_NAME_BRIGHTNESS, SANE_TITLE_BRIGHTNESS, SANE_DESC_BRIGHTNESS, OPTIONS),
    IMAGE_TONE(SANE_NAME_CONTRAST, SANE_TITLE_CONTRAST, SANE_DESC_CONTRAST, OPTIONS),
#if M1136_SANE_1200_GRAY_ROI
    PREPARE_1200_OPTION(PREPARE_1200_CAPABILITIES),
#endif
};
static const SANE_Option_Descriptor inactive_threshold = LINEART_THRESHOLD(OPTIONS | SANE_CAP_INACTIVE);
static const SANE_Option_Descriptor inactive_brightness =
    IMAGE_TONE(SANE_NAME_BRIGHTNESS, SANE_TITLE_BRIGHTNESS, SANE_DESC_BRIGHTNESS, OPTIONS | SANE_CAP_INACTIVE);
static const SANE_Option_Descriptor inactive_contrast =
    IMAGE_TONE(SANE_NAME_CONTRAST, SANE_TITLE_CONTRAST, SANE_DESC_CONTRAST, OPTIONS | SANE_CAP_INACTIVE);
#if M1136_SANE_1200_GRAY_ROI
static const SANE_Option_Descriptor inactive_prepare_1200 =
    PREPARE_1200_OPTION(PREPARE_1200_CAPABILITIES | SANE_CAP_INACTIVE);
static const SANE_Word resolutions_1200[] = {5, 75, 150, 300, 600, 1200};
static const SANE_Option_Descriptor resolution_1200 = {
    SANE_NAME_SCAN_RESOLUTION, SANE_TITLE_SCAN_RESOLUTION, SANE_DESC_SCAN_RESOLUTION, SANE_TYPE_INT,
    SANE_UNIT_DPI, sizeof(SANE_Word), OPTIONS, SANE_CONSTRAINT_WORD_LIST, {.word_list = resolutions_1200},
};
/* Keep the returned image bounds in sync with scanner_capture_profile.py. */
enum { ROI_1200_MIN_EDGE = 100, ROI_1200_MAX_EDGE = 200, ROI_1200_MAX_SIDE = 1280,
       ROI_1200_PIXEL_LIMIT = ROI_1200_MAX_SIDE * ROI_1200_MAX_SIDE };
#endif

struct scanner {
    enum scan_mode mode;
    int dpi, edges[4], threshold;
    unsigned inexact_edges;
    SANE_Bool preview;
#if M1136_SANE_1200_GRAY_ROI
    SANE_Bool selected_1200;
#endif
    SANE_Word brightness, contrast;
    atomic_int cancelled;
    SANE_Parameters parameters;
    int image_fd;
    size_t bytes, offset;
};

#if M1136_SANE_1200_GRAY_ROI
static int can_prepare_1200(const struct scanner *s) {
    return s->mode == MODE_GRAY && !s->preview;
}

static int qualifies_1200(const struct scanner *s) {
    return s->selected_1200 && can_prepare_1200(s) && !s->inexact_edges &&
        s->edges[0] == ROI_1200_MIN_EDGE && s->edges[1] == ROI_1200_MIN_EDGE &&
        s->edges[2] == ROI_1200_MAX_EDGE && s->edges[3] == ROI_1200_MAX_EDGE;
}
#endif

static void discard(struct scanner *s) {
    if (s->image_fd >= 0) close(s->image_fd);
    s->image_fd = -1;
    s->bytes = s->offset = 0;
}

SANE_Status API(init)(SANE_Int *version, SANE_Auth_Callback authenticate) {
    (void)authenticate;
    if (version) *version = SANE_VERSION_CODE(SANE_CURRENT_MAJOR, 0, 1);
    return SANE_STATUS_GOOD;
}

void API(exit)(void) {}

SANE_Status API(get_devices)(const SANE_Device ***out, SANE_Bool local_only) {
    (void)local_only;
    if (!out) return SANE_STATUS_INVAL;
    *out = (const SANE_Device **)(access(M1136_SANE_WORKER, X_OK) == 0 ? devices : no_devices);
    return SANE_STATUS_GOOD;
}

SANE_Status API(open)(SANE_String_Const name, SANE_Handle *out) {
    if (!name || !out || (*name && strcmp(name, device.name))) return SANE_STATUS_INVAL;
    *out = NULL;
    if (access(M1136_SANE_WORKER, X_OK) != 0) return SANE_STATUS_INVAL;
    struct scanner *s = calloc(1, sizeof(*s));
    if (!s) return SANE_STATUS_NO_MEM;
    atomic_init(&s->cancelled, 0);
    s->image_fd = -1;
    s->dpi = 150;
    s->threshold = 50;
    s->edges[2] = 826;
    s->edges[3] = 1169;
    *out = s;
    return SANE_STATUS_GOOD;
}

void API(close)(SANE_Handle handle) {
    struct scanner *s = handle;
    if (!s) return;
    discard(s);
    free(s);
}

const SANE_Option_Descriptor *API(get_option_descriptor)(SANE_Handle handle, SANE_Int option) {
    struct scanner *s = handle;
    if (!s || option < 0 || option >= OPTION_COUNT) return NULL;
    if (option == THRESHOLD && s->mode != MODE_LINEART) return &inactive_threshold;
    if (option == BRIGHTNESS && s->mode == MODE_LINEART) return &inactive_brightness;
    if (option == CONTRAST && s->mode == MODE_LINEART) return &inactive_contrast;
#if M1136_SANE_1200_GRAY_ROI
    if (option == RESOLUTION && qualifies_1200(s)) return &resolution_1200;
    if (option == PREPARE_1200 && !can_prepare_1200(s)) return &inactive_prepare_1200;
#endif
    return &options[option];
}

static SANE_Word fixed_mm(int hundredths) {
    return (SANE_Word)((int64_t)hundredths * 254 * 65536 / 1000);
}

SANE_Status API(control_option)(SANE_Handle handle, SANE_Int index, SANE_Action action, void *value, SANE_Int *info) {
    struct scanner *s = handle;
    const SANE_Option_Descriptor *option = API(get_option_descriptor)(s, index);
    if (info) *info = 0;
#if M1136_SANE_1200_GRAY_ROI
    if (index == PREPARE_1200 && option) {
        if (action != SANE_ACTION_SET_VALUE || (option->cap & SANE_CAP_INACTIVE)) return SANE_STATUS_INVAL;
        if (s->image_fd >= 0 && s->offset < s->bytes && !s->cancelled) return SANE_STATUS_DEVICE_BUSY;
        s->edges[0] = s->edges[1] = ROI_1200_MIN_EDGE;
        s->edges[2] = s->edges[3] = ROI_1200_MAX_EDGE;
        s->inexact_edges = 0;
        s->selected_1200 = SANE_TRUE;
        discard(s);
        if (info) *info = SANE_INFO_RELOAD_OPTIONS | SANE_INFO_RELOAD_PARAMS;
        return SANE_STATUS_GOOD;
    }
#endif
    if (!option || !value || (option->cap & SANE_CAP_INACTIVE)) return SANE_STATUS_INVAL;
    SANE_Word *word = value;
    if (action == SANE_ACTION_GET_VALUE) {
        switch (index) {
        case COUNT: *word = OPTION_COUNT; break;
        case MODE: strcpy(value, modes[s->mode]); break;
        case SOURCE: strcpy(value, sources[0]); break;
        case RESOLUTION: *word = s->dpi; break;
        case THRESHOLD: *word = s->threshold; break;
        case PREVIEW: *word = s->preview; break;
        case BRIGHTNESS: *word = s->brightness; break;
        case CONTRAST: *word = s->contrast; break;
        default: *word = fixed_mm(s->edges[index - LEFT]); break;
        }
        return SANE_STATUS_GOOD;
    }
    if (action != SANE_ACTION_SET_VALUE || !(option->cap & SANE_CAP_SOFT_SELECT)) return SANE_STATUS_INVAL;
    if (s->image_fd >= 0 && s->offset < s->bytes && !s->cancelled) return SANE_STATUS_DEVICE_BUSY;
    if (index == THRESHOLD || index == BRIGHTNESS || index == CONTRAST) {
        const SANE_Range *range = option->constraint.range;
        if (*word < range->min || *word > range->max) return SANE_STATUS_INVAL;
        if (index == THRESHOLD) s->threshold = *word;
        else if (index == BRIGHTNESS) s->brightness = *word;
        else s->contrast = *word;
        return SANE_STATUS_GOOD;
    }
#if M1136_SANE_1200_GRAY_ROI
    int was_qualified = qualifies_1200(s);
    int could_prepare_1200 = can_prepare_1200(s);
#endif
    if (index == SOURCE || index == MODE) {
        if (!memchr(value, 0, option->size)) return SANE_STATUS_INVAL;
        if (index == SOURCE) return strcmp(value, sources[0]) ? SANE_STATUS_INVAL : SANE_STATUS_GOOD;
#if M1136_SANE_1200_GRAY_ROI
        if (s->dpi == 1200 && strcmp(value, modes[MODE_GRAY])) return SANE_STATUS_INVAL;
#endif
        int was_lineart = s->mode == MODE_LINEART;
        if (!strcmp(value, modes[MODE_GRAY])) s->mode = MODE_GRAY;
        else if (!strcmp(value, modes[MODE_COLOR])) s->mode = MODE_COLOR;
        else if (!strcmp(value, modes[MODE_LINEART])) s->mode = MODE_LINEART;
        else return SANE_STATUS_INVAL;
        if (info && was_lineart != (s->mode == MODE_LINEART)) *info |= SANE_INFO_RELOAD_OPTIONS;
    } else if (index == RESOLUTION) {
        int supported = 0;
#if M1136_SANE_1200_GRAY_ROI
        const SANE_Word *allowed = option->constraint.word_list;
        for (SANE_Word i = 1; i <= allowed[0]; ++i) supported |= *word == allowed[i];
#else
        for (SANE_Word i = 1; i <= resolutions[0]; ++i) supported |= *word == resolutions[i];
#endif
        if (!supported) return SANE_STATUS_INVAL;
        s->dpi = *word;
    } else if (index == PREVIEW) {
        if (*word != SANE_FALSE && *word != SANE_TRUE) return SANE_STATUS_INVAL;
#if M1136_SANE_1200_GRAY_ROI
        if (s->dpi == 1200 && *word) return SANE_STATUS_INVAL;
#endif
        s->preview = *word;
    } else {
        const SANE_Range *range = option->constraint.range;
        SANE_Word constrained = *word < range->min ? range->min : *word > range->max ? range->max : *word;
        int64_t quantum = (int64_t)254 * 65536;
        int ticks = ((int64_t)constrained * 1000 + quantum / 2) / quantum;
        unsigned axis = (unsigned)(index - LEFT);
#if M1136_SANE_1200_GRAY_ROI
        if (s->dpi == 1200 && *word != fixed_mm(s->edges[axis])) return SANE_STATUS_INVAL;
#endif
        s->edges[axis] = ticks;
        SANE_Word exact = fixed_mm(ticks);
        int inexact = exact != *word;
        if (M1136_SANE_FULL_PLATEN_600 || M1136_SANE_FULL_PLATEN_600_GRAY || M1136_SANE_1200_GRAY_ROI) {
            /* Retain whether these ticks came from the exact fixed word. */
            s->inexact_edges &= ~(1u << axis);
            s->inexact_edges |= (unsigned)inexact << axis;
        }
        if (info && inexact) *info |= SANE_INFO_INEXACT;
        *word = exact;
    }
    discard(s);
    if (info) *info |= SANE_INFO_RELOAD_PARAMS;
#if M1136_SANE_1200_GRAY_ROI
    if (info && (was_qualified != qualifies_1200(s) || could_prepare_1200 != can_prepare_1200(s)))
        *info |= SANE_INFO_RELOAD_OPTIONS;
#endif
    return SANE_STATUS_GOOD;
}

static void parameters(struct scanner *s, int width, int height, SANE_Parameters *out) {
    int color = s->mode == MODE_COLOR;
    int lineart = s->mode == MODE_LINEART;
    *out = (SANE_Parameters){
        .format = color ? SANE_FRAME_RGB : SANE_FRAME_GRAY, .last_frame = SANE_TRUE,
        .bytes_per_line = lineart ? (width + 7) / 8 : width * (color ? 3 : 1),
        .pixels_per_line = width, .lines = height, .depth = lineart ? 1 : 8,
    };
}

static int scan_dpi(const struct scanner *s) {
    return s->preview && s->dpi > PREVIEW_MAX_DPI ? PREVIEW_MAX_DPI : s->dpi;
}

SANE_Status API(get_parameters)(SANE_Handle handle, SANE_Parameters *out) {
    struct scanner *s = handle;
    if (!s || !out) return SANE_STATUS_INVAL;
    if (s->image_fd >= 0 && !s->cancelled) *out = s->parameters;
    else {
        int width = s->edges[2] - s->edges[0], height = s->edges[3] - s->edges[1];
        int dpi = scan_dpi(s);
        parameters(s, width > 0 ? (width * dpi + 99) / 100 : 0,
                  height > 0 ? (height * dpi + 99) / 100 : 0, out);
    }
    return SANE_STATUS_GOOD;
}

static void notify_cancel(struct scanner *s, pid_t child, int *sent) {
    if (s->cancelled && !*sent) {
        *sent = 1;
        (void)kill(child, SIGTERM);
    }
}

static ssize_t read_pipe(struct scanner *s, pid_t child, int *sent, int fd, void *buf, size_t size) {
    size_t count = 0;
    while (count < size) {
        notify_cancel(s, child, sent);
        struct pollfd p = {.fd = fd, .events = POLLIN};
        int ready = poll(&p, 1, 100);
        if (ready < 0 && errno != EINTR) return -1;
        if (ready <= 0) continue;
        ssize_t n = read(fd, (unsigned char *)buf + count, size - count);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) return -1;
        if (!n) break;
        count += (size_t)n;
    }
    return (ssize_t)count;
}

static int open_spool(void) {
    int fd = open("/var/tmp", O_TMPFILE | O_RDWR | O_CLOEXEC, 0600);
    if (fd >= 0) return fd;
    char name[] = "/var/tmp/m1136-sane-XXXXXX";
    fd = mkostemp(name, O_CLOEXEC);
    if (fd >= 0 && unlink(name) != 0) {
        close(fd);
        return -1;
    }
    return fd;
}

static int write_spool(int fd, const unsigned char *data, size_t size) {
    while (size) {
        ssize_t n = write(fd, data, size);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return -1;
        data += n;
        size -= (size_t)n;
    }
    return 0;
}

struct lineart_state {
    size_t column;
    unsigned bit, packed;
};

static size_t pack_lineart(unsigned char *block, size_t size, size_t width, unsigned cutoff,
                           struct lineart_state *line) {
    size_t written = 0;
    /* SANE depth 1 puts black at 1 and the leftmost pixel at bit 7. Keep
       the partial byte across reads and pad each row separately. */
    for (size_t pos = 0; pos < size; ++pos) {
        if (block[pos] < cutoff) line->packed |= 0x80u >> line->bit;
        ++line->column;
        ++line->bit;
        if (line->bit == 8 || line->column == width) {
            block[written++] = (unsigned char)line->packed;
            line->bit = line->packed = 0;
        }
        if (line->column == width) line->column = 0;
    }
    return written;
}

static int tone_level(SANE_Word percentage) {
    const int half = SANE_FIX(1) / 2;
    int scaled = percentage * 10;
    return (scaled + (scaled < 0 ? -half : half)) / SANE_FIX(1);
}

static int brightness_offset(const struct scanner *s) {
    if (s->mode == MODE_LINEART) return 0;
    int level = tone_level(s->brightness);
    /* Match the original TWAIN MEMORY interpolation before clipping pixels. */
    if (s->mode == MODE_GRAY) return (level * 128 + (level > 0 ? 500 : 0)) / 1000;
    return (level * 255 + 500) / 1000;
}

static int spool_image(struct scanner *s, pid_t child, int *sent, int input, int spool,
                       size_t width, size_t remaining) {
    unsigned char block[16 * 1024];
    unsigned char tone[256];
    struct lineart_state line = {0};
    unsigned cutoff = (s->threshold * 256u + 50u) / 100u;
    int offset = brightness_offset(s);
    int contrast = s->mode == MODE_LINEART ? 0 : tone_level(s->contrast);
    if (offset || contrast) {
        uint32_t levels[256];
        if (contrast && sc_contrast_table(contrast, 256, levels, 256)) return -1;
        /* SANE Gray8 exposes display samples directly, with no palette. */
        for (int i = 0; i < 256; ++i) {
            int sample = i + offset;
            sample = sample < 0 ? 0 : sample > 255 ? 255 : sample;
            tone[i] = (unsigned char)(contrast ? levels[sample] : (uint32_t)sample);
        }
    }
    while (remaining) {
        size_t n = remaining < sizeof(block) ? remaining : sizeof(block);
        if (read_pipe(s, child, sent, input, block, n) != (ssize_t)n) return -1;
        remaining -= n;
        if (s->mode == MODE_LINEART) n = pack_lineart(block, n, width, cutoff, &line);
        else if (offset || contrast) {
            for (size_t i = 0; i < n; ++i) block[i] = tone[block[i]];
        }
        if (write_spool(spool, block, n) != 0) return -1;
    }
    return 0;
}

static uint32_t big_word(const unsigned char *p) {
    return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}

static int spawn_worker(pid_t *child, const posix_spawn_file_actions_t *actions, char **args, char **env) {
    posix_spawnattr_t attributes;
    int error = posix_spawnattr_init(&attributes);
    if (error) return error;

    /* A frontend may block signals in the thread that starts the scan. */
    sigset_t mask, defaults;
    sigemptyset(&mask);
    sigemptyset(&defaults);
    sigaddset(&defaults, SIGTERM);
    error = posix_spawnattr_setsigmask(&attributes, &mask);
    if (!error) error = posix_spawnattr_setsigdefault(&attributes, &defaults);
    if (!error) error = posix_spawnattr_setflags(&attributes, POSIX_SPAWN_SETSIGMASK | POSIX_SPAWN_SETSIGDEF);
    if (!error) error = posix_spawn(child, M1136_SANE_WORKER, actions, &attributes, args, env);
    posix_spawnattr_destroy(&attributes);
    return error;
}

static SANE_Status acquire(struct scanner *s, int resolution, size_t limit, int full_platen) {
    char dpi[16], edges[4][16];
    snprintf(dpi, sizeof(dpi), "%d", resolution);
    for (size_t i = 0; i < 4; ++i)
        snprintf(edges[i], sizeof(edges[i]), "%d", s->edges[i]);
    unsigned components = s->mode == MODE_COLOR ? 3 : 1;
    char *args[] = {M1136_SANE_WORKER, components == 3 ? "RGB8" : "Gray8", dpi, edges[1], edges[0], edges[3], edges[2],
                    NULL, NULL, NULL};
#if M1136_SANE_1200_GRAY_ROI
    if (resolution == 1200) {
        args[7] = "--profile";
        args[8] = "gray-1200-roi-service-v1";
    }
#endif
    char *env[] = {"PATH=/usr/bin:/bin", "LANG=C", "LC_ALL=C", NULL};
    int spool = -1;
    if (full_platen) {
        args[7] = "--profile";
        args[8] = M1136_SANE_FULL_PLATEN_600_GRAY && components == 1 ?
            "full-platen-600-gray-v1" : "full-platen-600-rgb-v1";
        /* Lineart travels from the worker as Gray8, using the same envelope. */
        size_t spool_bytes = M1136_SANE_FULL_PLATEN_600_GRAY && components == 1 ?
            FULL_PIXEL_LIMIT : FULL_SPOOL_BYTES;
        spool = open_spool();
        if (spool < 0 || posix_fallocate(spool, 0, spool_bytes) != 0) {
            if (spool >= 0) close(spool);
            return SANE_STATUS_IO_ERROR;
        }
    }
    int output[2];
    if (pipe2(output, O_CLOEXEC) != 0) {
        if (spool >= 0) close(spool);
        return SANE_STATUS_IO_ERROR;
    }
    posix_spawn_file_actions_t actions;
    int error = posix_spawn_file_actions_init(&actions);
    pid_t child;
    if (!error) {
        error = posix_spawn_file_actions_adddup2(&actions, output[1], STDOUT_FILENO);
        if (!error) error = posix_spawn_file_actions_addopen(&actions, STDIN_FILENO, "/dev/null", O_RDONLY, 0);
        /* The pipe itself has CLOEXEC; dup2 only exposes its write end as stdout. */
        if (!error) error = spawn_worker(&child, &actions, args, env);
        posix_spawn_file_actions_destroy(&actions);
    }
    close(output[1]);
    if (error) {
        close(output[0]);
        if (spool >= 0) close(spool);
        return SANE_STATUS_IO_ERROR;
    }

    SANE_Status result = SANE_STATUS_IO_ERROR;
    unsigned char header[16], extra;
    int sent = 0, status = 0;
    SANE_Parameters frame;
    if (read_pipe(s, child, &sent, output[0], header, sizeof(header)) == sizeof(header) &&
        !memcmp(header, "M113", 4) && big_word(header + 12) == components) {
        uint32_t width = big_word(header + 4), height = big_word(header + 8);
        int candidate_geometry = width >= FULL_WIDTH_MIN && width <= FULL_WIDTH_MAX &&
                                 height >= FULL_ROWS_MIN && height <= FULL_ROWS_MAX;
        if (width && width <= 65536 && height && height <= 10000 && width <= limit / height &&
#if M1136_SANE_1200_GRAY_ROI
            (resolution != 1200 || (width <= ROI_1200_MAX_SIDE && height <= ROI_1200_MAX_SIDE)) &&
#endif
            (!full_platen || candidate_geometry)) {
            size_t size = (size_t)width * height * components;
            if (spool < 0) spool = open_spool();
            if (spool >= 0 &&
                spool_image(s, child, &sent, output[0], spool, width, size) == 0 &&
                read_pipe(s, child, &sent, output[0], &extra, 1) == 0 &&
                (!full_platen || ftruncate(spool, (off_t)size) == 0)) {
                parameters(s, width, height, &frame);
                result = SANE_STATUS_GOOD;
            }
        }
    }
    close(output[0]);

    pid_t waited;
    for (;;) {
        notify_cancel(s, child, &sent);
        waited = waitpid(child, &status, WNOHANG);
        if (waited > 0 || (waited < 0 && errno != EINTR)) break;
        if (!waited) (void)poll(NULL, 0, 100);
    }
    if (waited != child || !WIFEXITED(status)) result = SANE_STATUS_IO_ERROR;
    else if (WEXITSTATUS(status)) {
        switch (WEXITSTATUS(status)) {
        case 3: result = SANE_STATUS_DEVICE_BUSY; break;
        case 4: result = SANE_STATUS_ACCESS_DENIED; break;
        case 5: result = SANE_STATUS_INVAL; break;
        case 130: result = SANE_STATUS_CANCELLED; break;
        default: result = SANE_STATUS_IO_ERROR; break;
        }
    } else if (result == SANE_STATUS_GOOD && s->cancelled) {
        result = SANE_STATUS_CANCELLED;
    }
    if (result == SANE_STATUS_GOOD) {
        s->image_fd = spool;
        s->parameters = frame;
        s->bytes = (size_t)frame.bytes_per_line * frame.lines;
    } else if (spool >= 0) {
        close(spool);
    }
    return result;
}

SANE_Status API(start)(SANE_Handle handle) {
    struct scanner *s = handle;
    if (!s) return SANE_STATUS_INVAL;
    if (s->image_fd >= 0 && s->offset < s->bytes && !s->cancelled) return SANE_STATUS_DEVICE_BUSY;
    discard(s);
    s->cancelled = 0;
    SANE_Parameters plan;
    API(get_parameters)(s, &plan);
    int dpi = scan_dpi(s);
    int full_platen = ((M1136_SANE_FULL_PLATEN_600 && s->mode == MODE_COLOR) ||
                      (M1136_SANE_FULL_PLATEN_600_GRAY && s->mode != MODE_COLOR)) && dpi == 600 && !s->inexact_edges &&
                      s->edges[0] == 0 && s->edges[1] == 0 && s->edges[2] == 850 && s->edges[3] == 1169;
    size_t limit = full_platen ? FULL_PIXEL_LIMIT : (dpi >= 300 ? 9u : 4u) * 1024u * 1024u;
#if M1136_SANE_1200_GRAY_ROI
    if (s->dpi == 1200) {
        if (!qualifies_1200(s)) return SANE_STATUS_INVAL;
        limit = ROI_1200_PIXEL_LIMIT;
    }
#endif
    if (!plan.pixels_per_line || !plan.lines || (size_t)plan.pixels_per_line > limit / (unsigned)plan.lines)
        return SANE_STATUS_INVAL;
    return acquire(s, dpi, limit, full_platen);
}

SANE_Status API(read)(SANE_Handle handle, SANE_Byte *data, SANE_Int maximum, SANE_Int *length) {
    struct scanner *s = handle;
    if (!length) return SANE_STATUS_INVAL;
    *length = 0;
    if (!s || maximum < 0 || (maximum && !data)) return SANE_STATUS_INVAL;
    if (s->cancelled) return SANE_STATUS_CANCELLED;
    if (s->image_fd < 0) return SANE_STATUS_INVAL;
    size_t count = s->bytes - s->offset;
    if (!count) return SANE_STATUS_EOF;
    if (count > (size_t)maximum) count = maximum;
    size_t copied = 0;
    while (copied < count) {
        ssize_t n = pread(s->image_fd, data + copied, count - copied, (off_t)(s->offset + copied));
        if (s->cancelled) return SANE_STATUS_CANCELLED;
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) {
            discard(s);
            return SANE_STATUS_IO_ERROR;
        }
        copied += (size_t)n;
    }
    s->offset += count;
    *length = (SANE_Int)count;
    return SANE_STATUS_GOOD;
}

void API(cancel)(SANE_Handle handle) {
    struct scanner *s = handle;
    if (s) s->cancelled = 1;
}

SANE_Status API(set_io_mode)(SANE_Handle handle, SANE_Bool nonblocking) {
    if (!handle || ((struct scanner *)handle)->image_fd < 0) return SANE_STATUS_INVAL;
    return nonblocking ? SANE_STATUS_UNSUPPORTED : SANE_STATUS_GOOD;
}

SANE_Status API(get_select_fd)(SANE_Handle handle, SANE_Int *fd) {
    (void)handle;
    (void)fd;
    return SANE_STATUS_UNSUPPORTED;
}
