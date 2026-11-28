/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifdef __APPLE__
#define _DARWIN_C_SOURCE 1
#endif
#include "print_first_page_handoff.h"
#include "print_sha256.h"
#include <fcntl.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

/* Parent record >8sIIIQQ32s. Decode bytes without alignment/ABI assumptions. */
enum { RECORD_SIZE = 68 };
static uint64_t be(const unsigned char *p, size_t n) {
    uint64_t v = 0;
    while (n--) v = (v << 8) | *p++;
    return v;
}

static int same(const struct stat *a, const struct stat *b) {
    return a->st_dev == b->st_dev && a->st_ino == b->st_ino && a->st_size == b->st_size &&
        a->st_uid == b->st_uid && a->st_gid == b->st_gid && a->st_mode == b->st_mode &&
        a->st_nlink == b->st_nlink &&
#ifdef __APPLE__
        a->st_mtimespec.tv_sec == b->st_mtimespec.tv_sec && a->st_mtimespec.tv_nsec == b->st_mtimespec.tv_nsec &&
        a->st_ctimespec.tv_sec == b->st_ctimespec.tv_sec && a->st_ctimespec.tv_nsec == b->st_ctimespec.tv_nsec;
#else
        a->st_mtim.tv_sec == b->st_mtim.tv_sec && a->st_mtim.tv_nsec == b->st_mtim.tv_nsec &&
        a->st_ctim.tv_sec == b->st_ctim.tv_sec && a->st_ctim.tv_nsec == b->st_ctim.tv_nsec;
#endif
}

int pfp_check_handoff(int root, const unsigned char *cap, size_t cn, const unsigned char *manifest,
                      size_t mn, const unsigned char *job, size_t jn, struct pfp_inputs *out) {
    static const char leaf[] = "parent.once";
    struct stat dir, named, held, after;
    unsigned char buf[RECORD_SIZE + 1], hash[32];
    if (!out) return -1;
    memset(out, 0, sizeof(*out));
    if (!cap || cn != PU_PLAN_SIZE || root < 3 || fstat(root, &dir) || !S_ISDIR(dir.st_mode) ||
        (dir.st_mode & 07777) != 0700 || dir.st_uid != geteuid() || !dir.st_nlink ||
        fstatat(root, leaf, &named, AT_SYMLINK_NOFOLLOW) || !S_ISREG(named.st_mode) ||
        (named.st_mode & 07777) != 0600 || named.st_nlink != 1 || named.st_uid != dir.st_uid ||
        named.st_size != RECORD_SIZE) return -1;
    int fd = openat(root, leaf, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return -1;
    int ok = !fstat(fd, &held) && same(&held, &named) && pread(fd, buf, sizeof(buf), 0) == RECORD_SIZE &&
             !fstat(fd, &after) && same(&held, &after) &&
             !fstatat(root, leaf, &after, AT_SYMLINK_NOFOLLOW) && same(&held, &after);
    if (close(fd) || !ok) return -1;
    if (memcmp(buf, "M1136S1\0", 8) || be(buf + 20, 8) != (uint64_t)dir.st_dev ||
        be(buf + 28, 8) != (uint64_t)dir.st_ino || pu_job_sha256(cap, cn, hash) ||
        memcmp(buf + 36, hash, sizeof(hash))) return -1;
    const struct pfp_expected expected = { .current_address = (unsigned)be(buf + 8, 4),
        .call_ms = (unsigned)be(buf + 12, 4), .total_ms = (unsigned)be(buf + 16, 4),
        .registry_dev = (uint64_t)dir.st_dev, .registry_ino = (uint64_t)dir.st_ino };
    return pfp_check_inputs(cap, cn, manifest, mn, job, jn, &expected, out) == PFP_INPUTS_MATCH ? 0 : -1;
}
