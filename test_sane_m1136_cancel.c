/* SPDX-License-Identifier: GPL-2.0-or-later */
#define _POSIX_C_SOURCE 200809L
#include <sane/sane.h>
#include <sane/saneopts.h>
#include <dirent.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

SANE_Status sane_m1136_open(SANE_String_Const, SANE_Handle *);
void sane_m1136_close(SANE_Handle);
const SANE_Option_Descriptor *sane_m1136_get_option_descriptor(SANE_Handle, SANE_Int);
SANE_Status sane_m1136_control_option(SANE_Handle, SANE_Int, SANE_Action, void *, SANE_Int *);
SANE_Status sane_m1136_get_parameters(SANE_Handle, SANE_Parameters *);
SANE_Status sane_m1136_start(SANE_Handle);
SANE_Status sane_m1136_read(SANE_Handle, SANE_Byte *, SANE_Int, SANE_Int *);
SANE_Status sane_m1136_set_io_mode(SANE_Handle, SANE_Bool);
void sane_m1136_cancel(SANE_Handle);

static void check(int passed, const char *description) {
    if (passed) return;
    fprintf(stderr, "FAIL: %s\n", description);
    exit(1);
}

static void marker(const char *name) {
    FILE *file = fopen(name, "w");
    check(file && fclose(file) == 0, "enable synthetic worker mode");
}

static unsigned descriptor_count(void) {
    DIR *directory = opendir("/proc/self/fd");
    check(directory != NULL, "list frontend descriptors");
    unsigned count = 0;
    while (readdir(directory)) ++count;
    check(closedir(directory) == 0, "close descriptor listing");
    return count;
}

static void check_spool(SANE_Handle handle) {
    char color[8] = "Color";
    check(sane_m1136_control_option(handle, 1, SANE_ACTION_SET_VALUE, color, NULL) == SANE_STATUS_GOOD,
          "release the previous frame before checking spool resources");
    unsigned descriptors = descriptor_count();
    unsigned char pixels[4096];
    SANE_Int count;
    const char *faults[] = {"worker.after-output-failure", "worker.trailing"};
    for (size_t fault = 0; fault < sizeof(faults) / sizeof(faults[0]); ++fault) {
        marker(faults[fault]);
        check(sane_m1136_start(handle) == SANE_STATUS_IO_ERROR &&
              sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_INVAL && !count,
              "complete payload is withheld after worker failure or trailing data");
        check(descriptor_count() == descriptors && unlink(faults[fault]) == 0,
              "discard the invalid frame spool");
    }

    struct rlimit original;
    check(getrlimit(RLIMIT_FSIZE, &original) == 0, "read file size limit");
    struct rlimit small_files = original;
    small_files.rlim_cur = 4;
    void (*preceding_signal)(int) = signal(SIGXFSZ, SIG_IGN);
    check(preceding_signal != SIG_ERR && setrlimit(RLIMIT_FSIZE, &small_files) == 0, "force a short spool write");
    SANE_Status result = sane_m1136_start(handle);
    check(setrlimit(RLIMIT_FSIZE, &original) == 0 && signal(SIGXFSZ, preceding_signal) != SIG_ERR,
          "restore file limit and signal");
    check(result == SANE_STATUS_IO_ERROR &&
          sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_INVAL && !count &&
          descriptor_count() == descriptors, "short spool write exposes no frame or descriptor");

    marker("worker.cancel-delivery");
    check(sane_m1136_start(handle) == SANE_STATUS_CANCELLED &&
          sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_INVAL && !count &&
          descriptor_count() == descriptors && unlink("worker.cancel-delivery") == 0,
          "worker cancellation after a partial delivery exposes no frame or descriptor");

    marker("worker.large");
    struct rusage before, after;
    check(getrusage(RUSAGE_SELF, &before) == 0, "measure peak memory before large frame");
    check(sane_m1136_start(handle) == SANE_STATUS_GOOD, "capture a large synthetic frame");
    SANE_Parameters parameters;
    check(sane_m1136_get_parameters(handle, &parameters) == SANE_STATUS_GOOD &&
          parameters.format == SANE_FRAME_RGB && parameters.depth == 8 && parameters.lines == 2277 &&
          parameters.pixels_per_line == 4093 && parameters.bytes_per_line == 4093 * 3,
          "publish validated worker dimensions");
    size_t size = (size_t)parameters.bytes_per_line * parameters.lines;
    check(descriptor_count() == descriptors + 1 &&
          sane_m1136_read(handle, NULL, 0, &count) == SANE_STATUS_GOOD && !count &&
          descriptor_count() == descriptors + 1, "zero-length read does not retire the live spool");
    for (size_t offset = 0; offset < size; offset += (size_t)count) {
        size_t expected = size - offset < sizeof(pixels) ? size - offset : sizeof(pixels);
        check(sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_GOOD &&
              count == (SANE_Int)expected, "read full spool blocks");
        for (SANE_Int byte = 0; byte < count; ++byte)
            check(pixels[byte] == (unsigned char)((offset + (size_t)byte) & 255u), "check the large RGB stream");
    }
    check(descriptor_count() == descriptors, "last successful read releases the spool with the handle still open");
    SANE_Parameters completed;
    check(sane_m1136_get_parameters(handle, &completed) == SANE_STATUS_GOOD &&
          completed.format == parameters.format && completed.depth == parameters.depth &&
          completed.lines == parameters.lines && completed.pixels_per_line == parameters.pixels_per_line &&
          completed.bytes_per_line == parameters.bytes_per_line && completed.last_frame == parameters.last_frame,
          "actual parameters survive spool retirement");
    check(sane_m1136_set_io_mode(handle, SANE_FALSE) == SANE_STATUS_GOOD &&
          sane_m1136_set_io_mode(handle, SANE_TRUE) == SANE_STATUS_UNSUPPORTED,
          "completed frame preserves blocking mode contract");
    check(sane_m1136_read(handle, NULL, 0, &count) == SANE_STATUS_EOF && !count &&
          sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_EOF && !count &&
          getrusage(RUSAGE_SELF, &after) == 0 && unlink("worker.large") == 0, "large frame reaches stable EOF");
    printf("Verified %zu bytes with %ld KiB additional frontend peak RSS.\n", size, after.ru_maxrss - before.ru_maxrss);
    check(after.ru_maxrss - before.ru_maxrss < 8192, "frontend RSS does not scale with the frame");
    check(sane_m1136_start(handle) == SANE_STATUS_GOOD && descriptor_count() == descriptors + 1 &&
          sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_GOOD && count == 12 &&
          descriptor_count() == descriptors, "repeat scan on the same handle releases its own spool");
    check(sane_m1136_control_option(handle, 1, SANE_ACTION_SET_VALUE, color, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_INVAL && !count,
          "new settings retire the completed frame metadata");
    for (int partially_read = 0; partially_read < 2; ++partially_read) {
        check(sane_m1136_start(handle) == SANE_STATUS_GOOD && descriptor_count() == descriptors + 1,
              "start a complete spooled frame for delivery cancellation");
        if (partially_read)
            check(sane_m1136_read(handle, pixels, 3, &count) == SANE_STATUS_GOOD && count == 3 &&
                  !memcmp(pixels, "012", 3), "deliver only the prefix before cancellation");
        sane_m1136_cancel(handle);
        check(descriptor_count() == descriptors + 1, "cancel notification does not close the file asynchronously");
        memset(pixels, 0xea, sizeof(pixels));
        check(sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_CANCELLED && !count &&
              pixels[0] == 0xea && descriptor_count() == descriptors,
              "canceled read retires the unread image spool with no output");
        check(sane_m1136_read(handle, NULL, 0, &count) == SANE_STATUS_CANCELLED && !count &&
              descriptor_count() == descriptors, "repeated canceled read is stable");
    }
    check(sane_m1136_start(handle) == SANE_STATUS_GOOD &&
          sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_GOOD && count == 12 &&
          !memcmp(pixels, "0123456789ab", 12) && descriptor_count() == descriptors,
          "normal scan after dropping an unread canceled frame");
    puts("Canceled delivery discards its unread spool; repeat scan returns exact pixels.");
}

#if M1136_SANE_FULL_PLATEN_600_GRAY
static struct stat anonymous_spool(void) {
    DIR *directory = opendir("/proc/self/fd");
    check(directory != NULL, "list frontend spool descriptors");
    struct stat spool = {.st_size = -1};
    struct dirent *entry;
    while ((entry = readdir(directory))) {
        struct stat facts;
        check(fstatat(dirfd(directory), entry->d_name, &facts, 0) == 0,
              "read open frontend descriptors");
        if (S_ISREG(facts.st_mode) && !facts.st_nlink) {
            check(spool.st_size == -1, "one anonymous spool");
            spool = facts;
        }
    }
    check(closedir(directory) == 0, "close frontend spool descriptor listing");
    return spool;
}

static void check_full_platen_lineart_spool(void) {
    SANE_Handle handle;
    check(sane_m1136_open("flatbed", &handle) == SANE_STATUS_GOOD, "open full-platen lineart handle");
    char mode[8] = "Lineart";
    SANE_Word dpi = 600, right = SANE_FIX(215.9), bottom = SANE_FIX(296.926);
    check(sane_m1136_control_option(handle, 1, SANE_ACTION_SET_VALUE, mode, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, 2, SANE_ACTION_SET_VALUE, &dpi, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, 5, SANE_ACTION_SET_VALUE, &right, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, 6, SANE_ACTION_SET_VALUE, &bottom, NULL) == SANE_STATUS_GOOD,
          "set the exact 600 dpi full-platen Lineart region");
    marker("worker.full-lineart");
    SANE_Parameters parameters;
    check(sane_m1136_start(handle) == SANE_STATUS_GOOD &&
          sane_m1136_get_parameters(handle, &parameters) == SANE_STATUS_GOOD &&
          parameters.format == SANE_FRAME_GRAY && parameters.depth == 1 && parameters.lines == 6900 &&
          parameters.pixels_per_line == 5001 && parameters.bytes_per_line == 626,
          "publish the actual full-platen lineart parameters");
    struct stat spool = anonymous_spool();
    printf("Full-platen Lineart spool: %lld bytes, %lld allocated.\n",
           (long long)spool.st_size, 512LL * spool.st_blocks);
    check(spool.st_size == (off_t)parameters.bytes_per_line * parameters.lines,
          "reserved lineart spool ends at the packed image length");
    unsigned char row[626], expected[626];
    memset(expected, 0xff, sizeof(expected));
    expected[sizeof(expected) - 1] = 0x80;
    SANE_Int length;
    for (SANE_Int line = 0; line < parameters.lines; ++line) {
        check(sane_m1136_read(handle, row, sizeof(row), &length) == SANE_STATUS_GOOD &&
              length == (SANE_Int)sizeof(row) && !memcmp(row, expected, sizeof(row)),
              "full-platen Lineart rows keep their bits and padding");
    }
    check(anonymous_spool().st_size == -1, "full-platen Lineart spool is released on the last successful row");
    check(sane_m1136_read(handle, row, sizeof(row), &length) == SANE_STATUS_EOF && !length,
          "full-platen Lineart reaches exact EOF");
    sane_m1136_close(handle);
    check(unlink("worker.full-lineart") == 0, "remove full-platen fixture marker");
}
#endif

static void *cancel_once_ready(void *handle) {
    const struct timespec pause = {.tv_nsec = 10000000};
    for (unsigned attempt = 0; attempt < 1200; ++attempt) {
        if (access("worker.ready", F_OK) == 0) {
            sane_m1136_cancel(handle);
            return NULL;
        }
        nanosleep(&pause, NULL);
    }
    check(0, "synthetic worker did not start");
    return NULL;
}

static SANE_Int find_option(SANE_Handle handle, const char *name) {
    SANE_Int count;
    check(sane_m1136_control_option(handle, 0, SANE_ACTION_GET_VALUE, &count, NULL) == SANE_STATUS_GOOD,
          "read SANE option count");
    for (SANE_Int index = 1; index < count; ++index) {
        const SANE_Option_Descriptor *descriptor = sane_m1136_get_option_descriptor(handle, index);
        if (descriptor && !strcmp(descriptor->name, name)) return index;
    }
    check(0, name);
    return -1;
}

static void check_preview(void) {
    SANE_Handle handle;
    check(sane_m1136_open("flatbed", &handle) == SANE_STATUS_GOOD, "open independent preview handle");
    SANE_Int index = find_option(handle, SANE_NAME_PREVIEW), info = 0;
    const SANE_Option_Descriptor *option = sane_m1136_get_option_descriptor(handle, index);
    check(option->type == SANE_TYPE_BOOL && option->size == sizeof(SANE_Word) &&
          SANE_OPTION_IS_SETTABLE(option->cap) && SANE_OPTION_IS_ACTIVE(option->cap),
          "discover the standard settable preview boolean");
    SANE_Word value;
    check(sane_m1136_control_option(handle, index, SANE_ACTION_GET_VALUE, &value, NULL) == SANE_STATUS_GOOD &&
          value == SANE_FALSE, "preview defaults to false");
    value = 2;
    check(sane_m1136_control_option(handle, index, SANE_ACTION_SET_VALUE, &value, NULL) == SANE_STATUS_INVAL,
          "reject an invalid preview boolean");
    char color[8] = "Color";
    SANE_Word resolution = 600;
    check(sane_m1136_control_option(handle, 1, SANE_ACTION_SET_VALUE, color, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, 2, SANE_ACTION_SET_VALUE, &resolution, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_start(handle) == SANE_STATUS_INVAL, "600 dpi default A4 remains outside the regular budget");
    value = SANE_TRUE;
    check(sane_m1136_control_option(handle, index, SANE_ACTION_SET_VALUE, &value, &info) == SANE_STATUS_GOOD &&
          info == SANE_INFO_RELOAD_PARAMS, "enable preview and reload only parameters");
    SANE_Parameters parameters;
    check(sane_m1136_get_parameters(handle, &parameters) == SANE_STATUS_GOOD &&
          parameters.format == SANE_FRAME_RGB && parameters.pixels_per_line == 1239 && parameters.lines == 1754 &&
          sane_m1136_control_option(handle, 2, SANE_ACTION_GET_VALUE, &resolution, NULL) == SANE_STATUS_GOOD &&
          resolution == 600, "150 dpi A4 preview estimate with the original option value preserved");
    marker("worker.preview");
    check(sane_m1136_start(handle) == SANE_STATUS_GOOD, "send the 150 dpi A4 preview request");
    value = SANE_FALSE;
    check(sane_m1136_control_option(handle, index, SANE_ACTION_SET_VALUE, &value, NULL) == SANE_STATUS_DEVICE_BUSY,
          "preview cannot be changed while pixels are pending");
    unsigned char pixels[12];
    SANE_Int count;
    check(sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_GOOD &&
          count == (SANE_Int)sizeof(pixels) && !memcmp(pixels, "0123456789ab", sizeof(pixels)) &&
          sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_EOF && !count,
          "preview pixels reach the caller and then EOF");
    SANE_Word left = SANE_FIX(12.7), top = SANE_FIX(25.4);
    SANE_Word right = SANE_FIX(38.1), bottom = SANE_FIX(76.2);
    resolution = 75;
    check(sane_m1136_control_option(handle, 3, SANE_ACTION_SET_VALUE, &left, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, 4, SANE_ACTION_SET_VALUE, &top, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, 5, SANE_ACTION_SET_VALUE, &right, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, 6, SANE_ACTION_SET_VALUE, &bottom, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, 2, SANE_ACTION_SET_VALUE, &resolution, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_get_parameters(handle, &parameters) == SANE_STATUS_GOOD &&
          parameters.pixels_per_line == 75 && parameters.lines == 150 &&
          sane_m1136_start(handle) == SANE_STATUS_GOOD &&
          sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_GOOD &&
          count == (SANE_Int)sizeof(pixels) && !memcmp(pixels, "0123456789ab", sizeof(pixels)),
          "preview honors an explicit 75 dpi offset selection");
    resolution = 600;
    check(sane_m1136_control_option(handle, 2, SANE_ACTION_SET_VALUE, &resolution, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, index, SANE_ACTION_SET_VALUE, &value, &info) == SANE_STATUS_GOOD &&
          info == SANE_INFO_RELOAD_PARAMS &&
          sane_m1136_get_parameters(handle, &parameters) == SANE_STATUS_GOOD &&
          parameters.pixels_per_line == 600 && parameters.lines == 1200 &&
          sane_m1136_start(handle) == SANE_STATUS_GOOD &&
          sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_GOOD &&
          count == (SANE_Int)sizeof(pixels) && !memcmp(pixels, "0123456789ab", sizeof(pixels)),
          "disable preview and forward the full resolution with the same selection");
    check(unlink("worker.preview") == 0, "disable the synthetic preview checks");
    sane_m1136_close(handle);
}

static void check_lineart(SANE_Handle handle) {
    SANE_Int index = find_option(handle, SANE_NAME_THRESHOLD), info = 0;
    SANE_Word value = 50;
    check(sane_m1136_get_option_descriptor(handle, index)->cap & SANE_CAP_INACTIVE,
          "threshold inactive outside lineart");
    check(sane_m1136_control_option(handle, index, SANE_ACTION_GET_VALUE, &value, NULL) == SANE_STATUS_INVAL &&
          sane_m1136_control_option(handle, index, SANE_ACTION_SET_VALUE, &value, NULL) == SANE_STATUS_INVAL,
          "inactive threshold cannot be read or set");
    char lineart[8] = "Lineart";
    check(sane_m1136_control_option(handle, 1, SANE_ACTION_SET_VALUE, lineart, &info) == SANE_STATUS_GOOD &&
          (info & SANE_INFO_RELOAD_OPTIONS), "switch to lineart and reload options");
    const SANE_Option_Descriptor *descriptor = sane_m1136_get_option_descriptor(handle, index);
    check(!(descriptor->cap & SANE_CAP_INACTIVE) && descriptor->type == SANE_TYPE_INT &&
          descriptor->unit == SANE_UNIT_PERCENT && descriptor->constraint_type == SANE_CONSTRAINT_RANGE &&
          descriptor->constraint.range->min == 0 && descriptor->constraint.range->max == 100,
          "lineart exposes percentage threshold");
    check(sane_m1136_control_option(handle, index, SANE_ACTION_GET_VALUE, &value, NULL) == SANE_STATUS_GOOD &&
          value == 50, "default threshold preserves the existing cutoff");
    value = 101;
    check(sane_m1136_control_option(handle, index, SANE_ACTION_SET_VALUE, &value, NULL) == SANE_STATUS_INVAL,
          "threshold rejects values outside zero to one hundred");
    marker("worker.lineart");
    const struct {
        SANE_Word threshold;
        unsigned char pixels[4];
    } cases[] = {
        {50, {0xf0, 0x40, 0x41, 0xe0}},
        {25, {0xc0, 0x40, 0x40, 0x60}},
        {0, {0, 0, 0, 0}},
        {100, {0xff, 0xe0, 0xff, 0xe0}},
        {75, {0xfc, 0x40, 0x47, 0xe0}},
    };
    for (size_t case_index = 0; case_index < sizeof(cases) / sizeof(cases[0]); ++case_index) {
        value = cases[case_index].threshold;
        check(sane_m1136_control_option(handle, index, SANE_ACTION_SET_VALUE, &value, &info) == SANE_STATUS_GOOD &&
              !info && sane_m1136_start(handle) == SANE_STATUS_GOOD, "capture with requested threshold");
        SANE_Parameters parameters;
        check(sane_m1136_get_parameters(handle, &parameters) == SANE_STATUS_GOOD &&
              parameters.depth == 1 && parameters.pixels_per_line == 11 && parameters.lines == 2 &&
              parameters.bytes_per_line == 2, "lineart dimensions and depth");
        value = 20;
        check(sane_m1136_control_option(handle, index, SANE_ACTION_SET_VALUE, &value, NULL) == SANE_STATUS_DEVICE_BUSY,
              "keep threshold unchanged while an image is being read");
        unsigned char pixels[4];
        SANE_Int count;
        check(sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_GOOD &&
              count == (SANE_Int)sizeof(pixels) && !memcmp(pixels, cases[case_index].pixels, sizeof(pixels)),
              "exact black polarity, cutoff comparison and per-row padding");
        check(sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_EOF && !count,
              "lineart terminal read");
    }
    char gray[8] = "Gray";
    check(sane_m1136_control_option(handle, 1, SANE_ACTION_SET_VALUE, gray, &info) == SANE_STATUS_GOOD &&
          (info & SANE_INFO_RELOAD_OPTIONS) &&
          (sane_m1136_get_option_descriptor(handle, index)->cap & SANE_CAP_INACTIVE),
          "switch away and deactivate threshold");
    check(sane_m1136_control_option(handle, 1, SANE_ACTION_SET_VALUE, lineart, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, index, SANE_ACTION_GET_VALUE, &value, NULL) == SANE_STATUS_GOOD &&
          value == 75, "same handle retains lineart threshold across mode changes");

    marker("worker.wide");
    value = 50;
    check(sane_m1136_control_option(handle, index, SANE_ACTION_SET_VALUE, &value, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_start(handle) == SANE_STATUS_GOOD, "capture lineart spanning multiple spool blocks");
    const unsigned width = 32771, stride = (width + 7) / 8;
    unsigned char packed;
    SANE_Int count;
    for (unsigned y = 0; y < 3; ++y) {
        for (unsigned byte = 0; byte < stride; ++byte) {
            unsigned expected = 0;
            for (unsigned bit = 0; bit < 8; ++bit) {
                unsigned x = 8 * byte + bit;
                if (x < width && ((x + 13 * y) % 256) < 128) expected |= 0x80u >> bit;
            }
            check(sane_m1136_read(handle, &packed, 1, &count) == SANE_STATUS_GOOD &&
                  count == 1 && packed == expected, "lineart packing matches across chunks and row boundaries");
        }
    }
    check(sane_m1136_read(handle, &packed, 1, &count) == SANE_STATUS_EOF && count == 0,
          "wide packed frame has no trailing data");
}

static void check_brightness_frame(SANE_Handle handle, const unsigned char *expected, SANE_Int size,
                                   SANE_Int width, SANE_Int depth, SANE_Frame format) {
    SANE_Parameters parameters;
    unsigned char pixels[12];
    SANE_Int count;
    check(sane_m1136_start(handle) == SANE_STATUS_GOOD &&
          sane_m1136_get_parameters(handle, &parameters) == SANE_STATUS_GOOD &&
          parameters.pixels_per_line == width && parameters.lines == 1 && parameters.depth == depth &&
          parameters.format == format && parameters.bytes_per_line == size,
          "brightness delivers the exact frame shape");
    check(sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_GOOD &&
          count == size && !memcmp(pixels, expected, (size_t)size), "brightness delivers exact clipped samples");
    check(sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_EOF && !count,
          "brightness frame ends at the expected byte");
}

static void check_brightness(void) {
    SANE_Handle handle;
    check(sane_m1136_open("flatbed", &handle) == SANE_STATUS_GOOD, "open independent brightness handle");
    SANE_Int index = find_option(handle, SANE_NAME_BRIGHTNESS);
    SANE_Int threshold = find_option(handle, SANE_NAME_THRESHOLD), info = 0;
    const SANE_Option_Descriptor *option = sane_m1136_get_option_descriptor(handle, index);
    check(!(option->cap & SANE_CAP_INACTIVE) && option->type == SANE_TYPE_FIXED &&
          option->unit == SANE_UNIT_PERCENT && option->constraint_type == SANE_CONSTRAINT_RANGE &&
          option->constraint.range->min == SANE_FIX(-100) && option->constraint.range->max == SANE_FIX(100) &&
          !option->constraint.range->quant, "brightness exposes the full signed percentage range");
    SANE_Word value = 1;
    check(sane_m1136_control_option(handle, index, SANE_ACTION_GET_VALUE, &value, NULL) == SANE_STATUS_GOOD &&
          !value, "new handle has neutral brightness");
    value = SANE_FIX(100) + 1;
    check(sane_m1136_control_option(handle, index, SANE_ACTION_SET_VALUE, &value, NULL) == SANE_STATUS_INVAL,
          "brightness rejects values outside the signed range");

    marker("worker.brightness");
    const struct {
        SANE_Word brightness;
        unsigned char pixels[11];
    } gray[] = {
        {0,               {0, 1, 63, 64, 126, 127, 128, 191, 192, 254, 255}},
        {SANE_FIX(-100),  {0, 0, 0, 0, 0, 0, 0, 63, 64, 126, 127}},
        {SANE_FIX(100),   {128, 129, 191, 192, 254, 255, 255, 255, 255, 255, 255}},
        {SANE_FIX(-0.76), {0, 0, 62, 63, 125, 126, 127, 190, 191, 253, 254}},
    };
    for (size_t i = 0; i < sizeof(gray) / sizeof(gray[0]); ++i) {
        value = gray[i].brightness;
        check(sane_m1136_control_option(handle, index, SANE_ACTION_SET_VALUE, &value, NULL) == SANE_STATUS_GOOD,
              "accept Gray8 brightness");
        check_brightness_frame(handle, gray[i].pixels, 11, 11, 8, SANE_FRAME_GRAY);
    }

    char color[8] = "Color";
    check(sane_m1136_control_option(handle, 1, SANE_ACTION_SET_VALUE, color, NULL) == SANE_STATUS_GOOD,
          "switch brightness fixture to RGB8");
    const struct {
        SANE_Word brightness;
        unsigned char pixels[12];
    } rgb[] = {
        {SANE_FIX(-0.56), {0, 0, 124, 125, 126, 127, 128, 189, 253, 254, 49, 199}},
        {SANE_FIX(100),   {255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255}},
        {SANE_FIX(-100),  {0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0}},
    };
    for (size_t i = 0; i < sizeof(rgb) / sizeof(rgb[0]); ++i) {
        value = rgb[i].brightness;
        check(sane_m1136_control_option(handle, index, SANE_ACTION_SET_VALUE, &value, NULL) == SANE_STATUS_GOOD,
              "accept RGB8 brightness");
        check_brightness_frame(handle, rgb[i].pixels, 12, 4, 8, SANE_FRAME_RGB);
    }

    char lineart[8] = "Lineart";
    check(sane_m1136_control_option(handle, 1, SANE_ACTION_SET_VALUE, lineart, &info) == SANE_STATUS_GOOD &&
          (info & SANE_INFO_RELOAD_OPTIONS) &&
          (sane_m1136_get_option_descriptor(handle, index)->cap & SANE_CAP_INACTIVE) &&
          sane_m1136_control_option(handle, index, SANE_ACTION_GET_VALUE, &value, NULL) == SANE_STATUS_INVAL &&
          sane_m1136_control_option(handle, index, SANE_ACTION_SET_VALUE, &value, NULL) == SANE_STATUS_INVAL,
          "lineart deactivates the brightness option");
    check(sane_m1136_control_option(handle, threshold, SANE_ACTION_GET_VALUE, &value, NULL) == SANE_STATUS_GOOD &&
          value == 50, "brightness preserves the default lineart threshold");
    check_brightness_frame(handle, (unsigned char[]){0xfc, 0}, 2, 11, 1, SANE_FRAME_GRAY);
    value = 75;
    check(sane_m1136_control_option(handle, threshold, SANE_ACTION_SET_VALUE, &value, NULL) == SANE_STATUS_GOOD,
          "set an independent lineart threshold");
    check_brightness_frame(handle, (unsigned char[]){0xff, 0}, 2, 11, 1, SANE_FRAME_GRAY);

    char gray_mode[8] = "Gray";
    check(sane_m1136_control_option(handle, 1, SANE_ACTION_SET_VALUE, gray_mode, &info) == SANE_STATUS_GOOD &&
          (info & SANE_INFO_RELOAD_OPTIONS) &&
          sane_m1136_control_option(handle, index, SANE_ACTION_GET_VALUE, &value, NULL) == SANE_STATUS_GOOD &&
          value == SANE_FIX(-100), "same handle preserves brightness after leaving lineart");
    check_brightness_frame(handle, gray[1].pixels, 11, 11, 8, SANE_FRAME_GRAY);
    check(sane_m1136_control_option(handle, 1, SANE_ACTION_SET_VALUE, lineart, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, threshold, SANE_ACTION_GET_VALUE, &value, NULL) == SANE_STATUS_GOOD &&
          value == 75, "same handle preserves threshold after gray brightness");
    sane_m1136_close(handle);
    check(unlink("worker.brightness") == 0, "remove brightness fixture marker");
}

static void check_contrast(void) {
    SANE_Handle handle;
    check(sane_m1136_open("flatbed", &handle) == SANE_STATUS_GOOD, "open contrast handle");
    const SANE_Int contrast = find_option(handle, SANE_NAME_CONTRAST);
    const SANE_Int brightness = find_option(handle, SANE_NAME_BRIGHTNESS);
    const SANE_Option_Descriptor *option = sane_m1136_get_option_descriptor(handle, contrast);
    check(SANE_OPTION_IS_ACTIVE(option->cap) && SANE_OPTION_IS_SETTABLE(option->cap) &&
          option->type == SANE_TYPE_FIXED && option->unit == SANE_UNIT_PERCENT &&
          option->constraint_type == SANE_CONSTRAINT_RANGE &&
          option->constraint.range->min == SANE_FIX(-100) && option->constraint.range->max == SANE_FIX(100),
          "contrast exposes the full fixed signed percentage range");
    SANE_Word value = 1;
    check(sane_m1136_control_option(handle, contrast, SANE_ACTION_GET_VALUE, &value, NULL) == SANE_STATUS_GOOD &&
          value == 0, "new handle has neutral contrast");
    value = SANE_FIX(-100) - 1;
    check(sane_m1136_control_option(handle, contrast, SANE_ACTION_SET_VALUE, &value, NULL) == SANE_STATUS_INVAL,
          "contrast rejects values outside the signed range");
    marker("worker.brightness");
    SANE_Word gain = SANE_FIX(50), reduction = SANE_FIX(-68.34);
    check(sane_m1136_control_option(handle, brightness, SANE_ACTION_SET_VALUE, &gain, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, contrast, SANE_ACTION_SET_VALUE, &reduction, NULL) == SANE_STATUS_GOOD,
          "set brightness and fractional contrast");
    /* Pinned -683 LUT applied after the Gray MEMORY offset (+64). */
    const unsigned char gray[] = {63, 63, 102, 103, 142, 143, 144, 183, 183, 183, 183};
    check_brightness_frame(handle, gray, sizeof(gray), 11, 8, SANE_FRAME_GRAY);

    char color[8] = "Color";
    SANE_Word neutral = 0, maximum = SANE_FIX(100);
    check(sane_m1136_control_option(handle, 1, SANE_ACTION_SET_VALUE, color, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, brightness, SANE_ACTION_SET_VALUE, &neutral, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, contrast, SANE_ACTION_SET_VALUE, &maximum, NULL) == SANE_STATUS_GOOD,
          "set positive RGB contrast");
    const unsigned char rgb[] = {0, 0, 179, 181, 183, 185, 187, 255, 255, 255, 35, 255};
    check_brightness_frame(handle, rgb, sizeof(rgb), 4, 8, SANE_FRAME_RGB);
    check(sane_m1136_start(handle) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, contrast, SANE_ACTION_SET_VALUE, &neutral, NULL) == SANE_STATUS_DEVICE_BUSY,
          "contrast cannot change while a frame has unread pixels");
    sane_m1136_cancel(handle);

    char lineart[8] = "Lineart";
    SANE_Int info = 0;
    check(sane_m1136_control_option(handle, 1, SANE_ACTION_SET_VALUE, lineart, &info) == SANE_STATUS_GOOD &&
          (info & SANE_INFO_RELOAD_OPTIONS) &&
          !SANE_OPTION_IS_ACTIVE(sane_m1136_get_option_descriptor(handle, contrast)->cap) &&
          sane_m1136_control_option(handle, contrast, SANE_ACTION_GET_VALUE, &value, NULL) == SANE_STATUS_INVAL &&
          sane_m1136_control_option(handle, contrast, SANE_ACTION_SET_VALUE, &neutral, NULL) == SANE_STATUS_INVAL,
          "lineart deactivates contrast");
    const unsigned char packed[] = {0xfc, 0};
    check_brightness_frame(handle, packed, sizeof(packed), 11, 1, SANE_FRAME_GRAY);
    check(sane_m1136_control_option(handle, 1, SANE_ACTION_SET_VALUE, color, &info) == SANE_STATUS_GOOD &&
          (info & SANE_INFO_RELOAD_OPTIONS) &&
          sane_m1136_control_option(handle, contrast, SANE_ACTION_GET_VALUE, &value, NULL) == SANE_STATUS_GOOD &&
          value == maximum, "leaving lineart restores the preceding contrast");
    check_brightness_frame(handle, rgb, sizeof(rgb), 4, 8, SANE_FRAME_RGB);
    sane_m1136_close(handle);
    check(unlink("worker.brightness") == 0, "remove contrast fixture marker");
}

int main(int argc, char **argv) {
    check(argc == 2 && chdir(argv[1]) == 0, "private work directory");
    sigset_t term, observed;
    sigemptyset(&term);
    sigaddset(&term, SIGTERM);
    check(pthread_sigmask(SIG_BLOCK, &term, NULL) == 0, "block SIGTERM in frontend");
    check(signal(SIGTERM, SIG_IGN) != SIG_ERR, "ignore frontend SIGTERM");

    SANE_Handle handle;
    check(sane_m1136_open("flatbed", &handle) == SANE_STATUS_GOOD, "open SANE device");
    pthread_t canceller;
    check(pthread_create(&canceller, NULL, cancel_once_ready, handle) == 0, "spawn canceller");
    check(sane_m1136_start(handle) == SANE_STATUS_CANCELLED, "start reports cancellation");
    check(pthread_join(canceller, NULL) == 0, "join canceller");
    check(access("worker.term", F_OK) == 0, "worker handled SIGTERM");
    check(access("worker.default", F_OK) == 0, "worker started with SIGTERM default disposition");
    check(pthread_sigmask(SIG_SETMASK, NULL, &observed) == 0 && sigismember(&observed, SIGTERM),
          "frontend signal mask preserved");
    check(signal(SIGTERM, SIG_IGN) == SIG_IGN, "frontend signal disposition preserved");

    unsigned char pixels[12];
    SANE_Int count;
    check(sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_CANCELLED && !count,
          "cancelled job yields no pixels");
    check(unlink("worker.ready") == 0 && unlink("worker.term") == 0, "reset worker markers");
    FILE *failure = fopen("worker.fail", "w");
    check(failure && fclose(failure) == 0, "configure unresolved cancellation");
    check(pthread_create(&canceller, NULL, cancel_once_ready, handle) == 0, "spawn failure-path canceller");
    check(sane_m1136_start(handle) == SANE_STATUS_IO_ERROR, "worker failure survives concurrent cancellation");
    check(pthread_join(canceller, NULL) == 0, "join failure-path canceller");
    check(access("worker.term", F_OK) == 0, "failing worker handled SIGTERM");
    char mode[8] = "Color";
    check(sane_m1136_control_option(handle, 1, SANE_ACTION_SET_VALUE, mode, NULL) == SANE_STATUS_GOOD,
          "set RGB mode for next job");
    check(sane_m1136_start(handle) == SANE_STATUS_GOOD, "restart scan on same device handle");
    check(sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_GOOD && count == (SANE_Int)sizeof(pixels),
          "complete next image");
    check(memcmp(pixels, "0123456789ab", sizeof(pixels)) == 0, "exact RGB bytes");
    check(sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_EOF && !count,
          "terminal image read");
    SANE_Word dpi = 75;
    SANE_Parameters parameters;
    check(sane_m1136_control_option(handle, 2, SANE_ACTION_SET_VALUE, &dpi, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_get_parameters(handle, &parameters) == SANE_STATUS_GOOD &&
          parameters.pixels_per_line == 620 && parameters.lines == 877, "75 dpi default A4 geometry");
    dpi = 600;
    check(sane_m1136_control_option(handle, 2, SANE_ACTION_SET_VALUE, &dpi, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_start(handle) == SANE_STATUS_INVAL, "reject 600 dpi full platen before spawning");
    SANE_Word right = SANE_FIX(25.4), bottom = SANE_FIX(50.8);
    check(sane_m1136_control_option(handle, 5, SANE_ACTION_SET_VALUE, &right, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_control_option(handle, 6, SANE_ACTION_SET_VALUE, &bottom, NULL) == SANE_STATUS_GOOD &&
          sane_m1136_get_parameters(handle, &parameters) == SANE_STATUS_GOOD &&
          parameters.pixels_per_line == 600 && parameters.lines == 1200, "600 dpi crop geometry");
    check(sane_m1136_start(handle) == SANE_STATUS_GOOD && access("worker.600", F_OK) == 0 &&
          sane_m1136_read(handle, pixels, sizeof(pixels), &count) == SANE_STATUS_GOOD &&
          count == (SANE_Int)sizeof(pixels) && memcmp(pixels, "0123456789ab", sizeof(pixels)) == 0,
          "600 dpi worker receives the current crop and returns exact bytes");
    check_spool(handle);
    check_lineart(handle);
    sane_m1136_close(handle);
    check_preview();
    check_brightness();
    check_contrast();
#if M1136_SANE_FULL_PLATEN_600_GRAY
    check_full_platen_lineart_spool();
#endif
    puts("Confirmed cancellation, preserved worker failure, and verified exact pixels on the next scan.");
    puts("Verified 75 dpi geometry, 600 dpi crop forwarding and full-bed pixel-budget rejection.");
    puts("Verified configurable lineart threshold, mode visibility and exact packed pixels.");
    puts("Verified preview DPI, selectable region, exact pixels and ordinary scan restoration.");
    puts("Verified Gray8 and RGB8 brightness rounding, clipping and isolation from lineart.");
    puts("Verified fractional contrast, brightness before contrast, and unchanged lineart.");
    return 0;
}
