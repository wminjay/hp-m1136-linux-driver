/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Private C SANE RGB strip fixture. Never launch a device worker. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>

enum { WIDTH = 10200, ROWS = 1200, IMAGE_BYTES = WIDTH * ROWS * 3, SPOOL_BYTES = 10400 * 1280 * 3 };
static const char profile[] = "rgb-1200-bottom-strip-capture-v1";

static unsigned char pixel(size_t offset) {
    size_t index = offset / 3;
    return (unsigned char)(31 * (offset % 3) + 13 * (index / WIDTH) + 7 * (index % WIDTH) + (index >> 8));
}

#ifdef FIXTURE_WORKER
#include <limits.h>

static void word(unsigned char *target, unsigned value) {
    for (int shift = 24; shift >= 0; shift -= 8)
        *target++ = (unsigned char)(value >> shift);
}

int main(int argc, char **argv) {
    const char *expected[] = {"RGB8", "1200", "1069", "0", "1169", "850", "--profile", profile};
    assert(argc == 9);
    for (int i = 1; i < argc; ++i) assert(!strcmp(argv[i], expected[i - 1]));

    char path[PATH_MAX], scenario[40];
    const char *last = strrchr(argv[0], '/');
    assert(last && snprintf(path, sizeof(path), "%.*s/case", (int)(last - argv[0]), argv[0]) < (int)sizeof(path));
    FILE *control = fopen(path, "r");
    assert(control && fgets(scenario, sizeof(scenario), control));
    assert(fclose(control) == 0);
    unsigned width = WIDTH, rows = ROWS, components = 3;
    size_t bytes = IMAGE_BYTES;
    if (!strcmp(scenario, "too-wide")) width = 10401;
    if (!strcmp(scenario, "too-narrow")) width = 9999;
    if (!strcmp(scenario, "too-tall")) rows = 1281;
    if (!strcmp(scenario, "too-short")) rows = 1099;
    if (!strcmp(scenario, "gray-header")) components = 1;
    if (!strcmp(scenario, "short-wire")) --bytes;
    if (!strcmp(scenario, "trailing-wire")) ++bytes;

    unsigned char header[16] = {'M', '1', '1', '3'};
    word(header + 4, width);
    word(header + 8, rows);
    word(header + 12, components);
    assert(fwrite(header, 1, sizeof(header), stdout) == sizeof(header));
    if (width != WIDTH || rows != ROWS || components != 3) return 0;
    for (size_t offset = 0; offset < bytes;) {
        unsigned char block[16013];
        size_t count = bytes - offset < sizeof(block) ? bytes - offset : sizeof(block);
        for (size_t i = 0; i < count; ++i) block[i] = pixel(offset + i);
        assert(fwrite(block, 1, count, stdout) == count);
        offset += count;
    }
    return 0;
}
#else
#include <fcntl.h>
#include <sane/sane.h>
#include <spawn.h>
#include <sys/stat.h>
#include <unistd.h>

static const char preset[] = "rgb-1200-bottom-strip";

#define API(name) sane_m1136_##name
SANE_Status API(open)(SANE_String_Const, SANE_Handle *);
void API(close)(SANE_Handle);
SANE_Status API(start)(SANE_Handle);
SANE_Status API(read)(SANE_Handle, SANE_Byte *, SANE_Int, SANE_Int *);
SANE_Status API(get_parameters)(SANE_Handle, SANE_Parameters *);
const SANE_Option_Descriptor *API(get_option_descriptor)(SANE_Handle, SANE_Int);
SANE_Status API(control_option)(SANE_Handle, SANE_Int, SANE_Action, void *, SANE_Int *);

static int reserved_fd = -1, reservations, spawns, fail_reservation;
static struct stat spool;

int __real_posix_fallocate(int, off_t, off_t);
int __wrap_posix_fallocate(int fd, off_t start, off_t size) {
    assert(start == 0 && size == SPOOL_BYTES);
    assert(fstat(fd, &spool) == 0 && S_ISREG(spool.st_mode) && spool.st_nlink == 0);
    assert((fcntl(fd, F_GETFD) & FD_CLOEXEC) != 0);
    ++reservations;
    reserved_fd = fd;
    return fail_reservation ? ENOSPC : __real_posix_fallocate(fd, start, size);
}

static void check_spool(int fd, off_t bytes) {
    struct stat actual;
    assert(fd == reserved_fd && fstat(fd, &actual) == 0);
    assert(actual.st_dev == spool.st_dev && actual.st_ino == spool.st_ino && actual.st_size == bytes);
}

int __real_posix_spawn(pid_t *, const char *, const posix_spawn_file_actions_t *,
                      const posix_spawnattr_t *, char *const[], char *const[]);
int __wrap_posix_spawn(pid_t *pid, const char *path, const posix_spawn_file_actions_t *actions,
                      const posix_spawnattr_t *attributes, char *const args[], char *const env[]) {
    assert(args[7] && !strcmp(args[8], profile));
    check_spool(reserved_fd, SPOOL_BYTES);
    ++spawns;
    return __real_posix_spawn(pid, path, actions, attributes, args, env);
}

ssize_t __real_pread(int, void *, size_t, off_t);
ssize_t __wrap_pread(int fd, void *buffer, size_t length, off_t offset) {
    check_spool(fd, IMAGE_BYTES);
    return __real_pread(fd, buffer, length, offset);
}

static int option(SANE_Handle handle, const char *name) {
    for (int index = 1;; ++index) {
        const SANE_Option_Descriptor *descriptor = API(get_option_descriptor)(handle, index);
        assert(descriptor);
        if (!strcmp(descriptor->name, name)) return index;
    }
}

static SANE_Status set(SANE_Handle handle, const char *name, void *value, SANE_Int *info) {
    return API(control_option)(handle, option(handle, name), SANE_ACTION_SET_VALUE, value, info);
}

static SANE_Word get(SANE_Handle handle, const char *name) {
    SANE_Word result;
    assert(API(control_option)(handle, option(handle, name), SANE_ACTION_GET_VALUE, &result, NULL) == SANE_STATUS_GOOD);
    return result;
}

static SANE_Status number(SANE_Handle handle, const char *name, SANE_Word value) {
    return set(handle, name, &value, NULL);
}

static void advertises_1200(SANE_Handle handle, int expected) {
    const SANE_Option_Descriptor *dpi = API(get_option_descriptor)(handle, option(handle, "resolution"));
    assert(dpi->constraint_type == SANE_CONSTRAINT_WORD_LIST);
    const SANE_Word *list = dpi->constraint.word_list;
    assert(list[list[0]] == (expected ? 1200 : 600));
}

static void control(const char *path, const char *scenario) {
    FILE *file = fopen(path, "w");
    assert(file && fputs(scenario, file) >= 0 && fclose(file) == 0);
}

int main(int argc, char **argv) {
    assert(argc == 2);
    SANE_Handle handle;
    SANE_Int info;
    char gray[8] = "Gray", color[8] = "Color", lineart[8] = "Lineart";
    assert(API(open)("flatbed", &handle) == SANE_STATUS_GOOD);
    advertises_1200(handle, 0);
    assert(set(handle, preset, NULL, NULL) == SANE_STATUS_INVAL);
    assert(set(handle, "mode", lineart, NULL) == SANE_STATUS_GOOD);
    assert(set(handle, preset, NULL, NULL) == SANE_STATUS_INVAL);
    assert(set(handle, "mode", color, &info) == SANE_STATUS_GOOD && (info & SANE_INFO_RELOAD_OPTIONS));
    assert(set(handle, "gray-1200-roi", NULL, NULL) == SANE_STATUS_INVAL);
    assert(set(handle, "gray-1200-right-strip", NULL, NULL) == SANE_STATUS_INVAL);
    assert(number(handle, "preview", SANE_TRUE) == SANE_STATUS_GOOD);
    assert(set(handle, preset, NULL, NULL) == SANE_STATUS_INVAL);
    assert(number(handle, "preview", SANE_FALSE) == SANE_STATUS_GOOD);

    assert(set(handle, preset, NULL, &info) == SANE_STATUS_GOOD && (info & SANE_INFO_RELOAD_OPTIONS));
    advertises_1200(handle, 1);
    const char *edges[] = {"tl-x", "tl-y", "br-x", "br-y"};
    const int ticks[] = {0, 1069, 850, 1169};
    for (size_t i = 0; i < sizeof(ticks) / sizeof(ticks[0]); ++i)
        assert(get(handle, edges[i]) == (long long)ticks[i] * 254 * 65536 / 1000);
    SANE_Word nonneutral = 1;
    for (size_t i = 0; i < 2; ++i) {
        const char *tone = i ? "contrast" : "brightness";
        assert(set(handle, tone, &nonneutral, &info) == SANE_STATUS_GOOD && (info & SANE_INFO_RELOAD_OPTIONS));
        advertises_1200(handle, 0);
        assert(set(handle, preset, NULL, NULL) == SANE_STATUS_INVAL);
        assert(number(handle, "resolution", 1200) == SANE_STATUS_INVAL);
        SANE_Word neutral = 0;
        assert(set(handle, tone, &neutral, &info) == SANE_STATUS_GOOD && (info & SANE_INFO_RELOAD_OPTIONS));
        advertises_1200(handle, 1);
    }

    SANE_Word bottom = get(handle, "br-y");
    assert(number(handle, "br-y", bottom + 1) == SANE_STATUS_GOOD);
    advertises_1200(handle, 0);
    assert(number(handle, "resolution", 1200) == SANE_STATUS_INVAL);
    assert(set(handle, preset, NULL, NULL) == SANE_STATUS_GOOD);
    assert(number(handle, "resolution", 1200) == SANE_STATUS_GOOD);
    assert(set(handle, preset, NULL, NULL) == SANE_STATUS_GOOD);
    assert(set(handle, "mode", color, NULL) == SANE_STATUS_GOOD);
    assert(set(handle, "mode", gray, NULL) == SANE_STATUS_INVAL);
    assert(number(handle, "preview", SANE_TRUE) == SANE_STATUS_INVAL);
    assert(number(handle, "br-y", bottom - 1) == SANE_STATUS_INVAL);
    assert(number(handle, "brightness", nonneutral) == SANE_STATUS_INVAL);
    assert(number(handle, "contrast", nonneutral) == SANE_STATUS_INVAL);
    assert(get(handle, "brightness") == 0 && get(handle, "contrast") == 0);
    assert(spawns == 0 && reservations == 0);

    fail_reservation = 1;
    assert(API(start)(handle) == SANE_STATUS_IO_ERROR);
    assert(reservations == 1 && spawns == 0);
    assert(fcntl(reserved_fd, F_GETFD) < 0 && errno == EBADF);
    fail_reservation = 0;

    const char *bad[] = {"too-wide", "too-narrow", "too-tall", "too-short", "gray-header", "short-wire", "trailing-wire"};
    for (size_t i = 0; i < sizeof(bad) / sizeof(bad[0]); ++i) {
        control(argv[1], bad[i]);
        assert(API(start)(handle) == SANE_STATUS_IO_ERROR);
        assert(fcntl(reserved_fd, F_GETFD) < 0 && errno == EBADF);
    }

    control(argv[1], "exact");
    assert(API(start)(handle) == SANE_STATUS_GOOD);
    assert(spawns == 8 && reservations == 9);
    SANE_Parameters params;
    assert(API(get_parameters)(handle, &params) == SANE_STATUS_GOOD);
    assert(params.last_frame && params.format == SANE_FRAME_RGB && params.depth == 8);
    assert(params.lines == ROWS && params.pixels_per_line == WIDTH && params.bytes_per_line == 3 * WIDTH);
    unsigned char block[32003];
    SANE_Int count;
    size_t offset = 0;
    while (API(read)(handle, block, sizeof(block), &count) == SANE_STATUS_GOOD) {
        assert(count > 0 && offset + (size_t)count <= IMAGE_BYTES);
        for (int i = 0; i < count; ++i) assert(block[i] == pixel(offset + (size_t)i));
        offset += (size_t)count;
    }
    assert(offset == IMAGE_BYTES && API(read)(handle, block, sizeof(block), &count) == SANE_STATUS_EOF && count == 0);
    API(close)(handle);
    assert(fcntl(reserved_fd, F_GETFD) < 0 && errno == EBADF);
    puts("Private RGB8 1200 dpi bottom strip passed exact preset, bounded reserve, and complete SANE frame");
}
#endif
