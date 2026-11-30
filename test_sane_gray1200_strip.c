/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Device-free C entry point and worker fixture for the optional right strip. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { WIDTH = 1200, ROWS = 14028, SPOOL_BYTES = 1280 * 14200 };
static const char profile[] = "gray-1200-right-strip-capture-v1";

static unsigned char pixel(size_t offset) {
    return (unsigned char)(13 * (offset / WIDTH) + 7 * (offset % WIDTH) + (offset >> 8));
}

#ifdef FIXTURE_WORKER
#include <limits.h>
#include <signal.h>

static void word(unsigned char *target, unsigned value) {
    for (int shift = 24; shift >= 0; shift -= 8)
        *target++ = (unsigned char)(value >> shift);
}

int main(int argc, char **argv) {
    unsigned width = WIDTH, rows = ROWS;
    int strip = argc == 9 && !strcmp(argv[8], profile);
    if (strip) {
        const char *expected[] = {"Gray8", "1200", "0", "750", "1169", "850", "--profile", profile};
        for (int index = 1; index < argc; ++index) assert(!strcmp(argv[index], expected[index - 1]));
    } else {
        assert((argc == 7 && !strcmp(argv[1], "Gray8") && !strcmp(argv[2], "150")) ||
               (argc == 9 && !strcmp(argv[8], "gray-1200-roi-service-v1")));
        width = 12; rows = 10001;
    }
    char path[PATH_MAX], scenario[40];
    const char *last = strrchr(argv[0], '/');
    assert(last && snprintf(path, sizeof(path), "%.*s/case", (int)(last - argv[0]), argv[0]) < (int)sizeof(path));
    FILE *control = fopen(path, "r");
    assert(control && fgets(scenario, sizeof(scenario), control));
    fclose(control);
    if (!strcmp(scenario, "too-wide")) width = 1281;
    if (!strcmp(scenario, "too-narrow")) width = 1099;
    if (!strcmp(scenario, "too-tall")) rows = 14201;
    if (!strcmp(scenario, "too-short")) rows = 13799;

    signal(SIGPIPE, SIG_IGN);
    unsigned char header[16] = {'M', '1', '1', '3'};
    word(header + 4, width); word(header + 8, rows); word(header + 12, 1);
    assert(fwrite(header, 1, sizeof(header), stdout) == sizeof(header));
    if (!strip || !strcmp(scenario, "too-wide") || !strcmp(scenario, "too-narrow") ||
        !strcmp(scenario, "too-tall") || !strcmp(scenario, "too-short")) return 0;

    size_t size = (size_t)width * rows;
    if (!strcmp(scenario, "short-wire")) --size;
    else if (!strcmp(scenario, "trailing-wire")) ++size;
    for (size_t offset = 0; offset < size;) {
        unsigned char block[16013];
        size_t count = size - offset < sizeof(block) ? size - offset : sizeof(block);
        for (size_t i = 0; i < count; ++i) block[i] = pixel(offset + i);
        if (fwrite(block, 1, count, stdout) != count) return 2;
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

#define API(name) sane_m1136_##name
SANE_Status API(open)(SANE_String_Const, SANE_Handle *);
void API(close)(SANE_Handle);
SANE_Status API(start)(SANE_Handle);
SANE_Status API(read)(SANE_Handle, SANE_Byte *, SANE_Int, SANE_Int *);
SANE_Status API(get_parameters)(SANE_Handle, SANE_Parameters *);
const SANE_Option_Descriptor *API(get_option_descriptor)(SANE_Handle, SANE_Int);
SANE_Status API(control_option)(SANE_Handle, SANE_Int, SANE_Action, void *, SANE_Int *);

static int reserved_fd = -1, reservations, spawns, fail_reservation;
static unsigned spool_reads;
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

int __real_posix_spawn(pid_t *, const char *, const posix_spawn_file_actions_t *,
                      const posix_spawnattr_t *, char *const[], char *const[]);
int __wrap_posix_spawn(pid_t *pid, const char *path, const posix_spawn_file_actions_t *actions,
                      const posix_spawnattr_t *attributes, char *const args[], char *const env[]) {
    ++spawns;
    if (args[7] && !strcmp(args[8], profile)) {
        struct stat actual;
        assert(reserved_fd >= 0 && fstat(reserved_fd, &actual) == 0 && actual.st_size == SPOOL_BYTES);
        assert(actual.st_ino == spool.st_ino && actual.st_dev == spool.st_dev);
    }
    return __real_posix_spawn(pid, path, actions, attributes, args, env);
}

ssize_t __real_pread(int, void *, size_t, off_t);
ssize_t __wrap_pread(int fd, void *buffer, size_t length, off_t offset) {
    struct stat actual;
    assert(fstat(fd, &actual) == 0 && actual.st_size == WIDTH * ROWS);
    assert(fd == reserved_fd && actual.st_ino == spool.st_ino && actual.st_dev == spool.st_dev);
    ++spool_reads;
    return __real_pread(fd, buffer, length, offset);
}

static int option(SANE_Handle handle, const char *name) {
    for (int index = 1;; ++index) {
        const SANE_Option_Descriptor *descriptor = API(get_option_descriptor)(handle, index);
        if (!descriptor) return -1;
        if (!strcmp(descriptor->name, name)) return index;
    }
}

static SANE_Status set(SANE_Handle handle, const char *name, void *value, SANE_Int *info) {
    int index = option(handle, name);
    assert(index >= 0);
    return API(control_option)(handle, index, SANE_ACTION_SET_VALUE, value, info);
}

static SANE_Status setting(SANE_Handle handle, const char *name, SANE_Word value) {
    return set(handle, name, &value, NULL);
}

static SANE_Word get_word(SANE_Handle handle, const char *name) {
    SANE_Word value;
    assert(API(control_option)(handle, option(handle, name), SANE_ACTION_GET_VALUE, &value, NULL) == SANE_STATUS_GOOD);
    return value;
}

static int highest_resolution(SANE_Handle handle) {
    const SANE_Word *list = API(get_option_descriptor)(handle, option(handle, "resolution"))->constraint.word_list;
    return list[list[0]];
}

static void set_case(const char *path, const char *scenario) {
    FILE *file = fopen(path, "w");
    assert(file && fputs(scenario, file) >= 0 && fclose(file) == 0);
}

int main(int argc, char **argv) {
    assert(argc == 2);
    SANE_Handle handle;
    assert(API(open)("flatbed", &handle) == SANE_STATUS_GOOD);
    const char *strip = "gray-1200-right-strip", *square = "gray-1200-roi";
    assert(highest_resolution(handle) == 600);
    assert(setting(handle, "resolution", 1200) == SANE_STATUS_INVAL);
    set_case(argv[1], "ordinary");
    assert(API(start)(handle) == SANE_STATUS_IO_ERROR && spawns == 1 && !reservations);

    char color[8] = "Color", lineart[8] = "Lineart", gray[8] = "Gray";
    assert(set(handle, "mode", color, NULL) == SANE_STATUS_GOOD);
    assert(set(handle, strip, NULL, NULL) == SANE_STATUS_INVAL);
    assert(set(handle, "mode", lineart, NULL) == SANE_STATUS_GOOD);
    assert(set(handle, strip, NULL, NULL) == SANE_STATUS_INVAL);
    assert(set(handle, "mode", gray, NULL) == SANE_STATUS_GOOD);
    assert(setting(handle, "preview", 1) == SANE_STATUS_GOOD);
    assert(set(handle, strip, NULL, NULL) == SANE_STATUS_INVAL);
    assert(setting(handle, "preview", 0) == SANE_STATUS_GOOD);

    const char *edges[] = {"tl-x", "tl-y", "br-x", "br-y"};
    const int ticks[] = {750, 0, 850, 1169};
    SANE_Word fixed[4];
    for (size_t i = 0; i < 4; ++i) {
        fixed[i] = (SANE_Word)((int64_t)ticks[i] * 254 * 65536 / 1000);
        assert(setting(handle, edges[i], fixed[i]) == SANE_STATUS_GOOD);
    }
    assert(highest_resolution(handle) == 600 && setting(handle, "resolution", 1200) == SANE_STATUS_INVAL);
    SANE_Int info = 0;
    assert(set(handle, strip, NULL, &info) == SANE_STATUS_GOOD);
    assert(info == (SANE_INFO_RELOAD_OPTIONS | SANE_INFO_RELOAD_PARAMS));
    assert(highest_resolution(handle) == 1200);
    assert(setting(handle, "tl-x", fixed[0] + 1) == SANE_STATUS_GOOD);
    assert(highest_resolution(handle) == 600);
    assert(setting(handle, "tl-x", fixed[0]) == SANE_STATUS_GOOD);
    assert(setting(handle, "resolution", 1200) == SANE_STATUS_GOOD);
    assert(setting(handle, "preview", 1) == SANE_STATUS_INVAL);
    assert(set(handle, "mode", color, NULL) == SANE_STATUS_INVAL);
    assert(setting(handle, "br-y", fixed[3] - 1) == SANE_STATUS_INVAL);
    assert(set(handle, square, NULL, NULL) == SANE_STATUS_INVAL);
    for (size_t i = 0; i < 4; ++i) assert(get_word(handle, edges[i]) == fixed[i]);

    fail_reservation = 1;
    assert(API(start)(handle) == SANE_STATUS_IO_ERROR && reservations == 1 && spawns == 1);
    assert(fcntl(reserved_fd, F_GETFD) == -1 && errno == EBADF);
    fail_reservation = 0;

    const char *bad[] = {"too-wide", "too-narrow", "too-tall", "too-short", "trailing-wire", "short-wire"};
    for (size_t i = 0; i < sizeof(bad) / sizeof(*bad); ++i) {
        set_case(argv[1], bad[i]);
        assert(API(start)(handle) == SANE_STATUS_IO_ERROR);
        SANE_Byte byte;
        SANE_Int got;
        assert(API(read)(handle, &byte, 1, &got) == SANE_STATUS_INVAL && got == 0);
        assert(fcntl(reserved_fd, F_GETFD) == -1 && errno == EBADF);
    }
    set_case(argv[1], "valid");
    assert(API(start)(handle) == SANE_STATUS_GOOD && reservations == 8 && spawns == 8);
    SANE_Parameters frame;
    assert(API(get_parameters)(handle, &frame) == SANE_STATUS_GOOD);
    assert(frame.format == SANE_FRAME_GRAY && frame.last_frame && frame.depth == 8);
    assert(frame.pixels_per_line == WIDTH && frame.bytes_per_line == WIDTH && frame.lines == ROWS);

    for (size_t offset = 0;;) {
        unsigned char block[16009];
        SANE_Int count;
        SANE_Status status = API(read)(handle, block, sizeof(block), &count);
        if (status == SANE_STATUS_EOF) {
            assert(count == 0 && offset == WIDTH * ROWS && spool_reads > 1);
            break;
        }
        assert(status == SANE_STATUS_GOOD && count > 0);
        for (int i = 0; i < count; ++i) assert(block[i] == pixel(offset++));
    }
    assert(setting(handle, "resolution", 600) == SANE_STATUS_GOOD);
    assert(set(handle, square, NULL, NULL) == SANE_STATUS_GOOD);
    assert(setting(handle, "resolution", 1200) == SANE_STATUS_GOOD);
    assert(set(handle, square, NULL, NULL) == SANE_STATUS_GOOD);
    assert(set(handle, strip, NULL, NULL) == SANE_STATUS_INVAL);
    assert(API(start)(handle) == SANE_STATUS_IO_ERROR && reservations == 8 && spawns == 9);
    API(close)(handle);
    puts("Exact 1200x14028 strip, pre-spawn reservation, caps and EOF verified");
    return 0;
}
#endif
