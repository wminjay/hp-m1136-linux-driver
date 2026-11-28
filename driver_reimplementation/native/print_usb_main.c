/* SPDX-License-Identifier: GPL-2.0-or-later
 * Dedicated process entry point. No device activity without all three guards.
 * These guards prevent accidents; they are NOT authorization or service locks.
 */
#ifdef __APPLE__
#define _DARWIN_C_SOURCE 1 /* Local test builds need O_NOFOLLOW and nanosecond stat fields. */
#endif
#include "print_usb_linux.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static volatile sig_atomic_t stopped;
static void stop_handler(int sig) { (void)sig; stopped = 1; }
static int number(const char *s, unsigned maximum, unsigned *out) {
    if (!s || !*s) return 0;
    unsigned value = 0;
    for (; *s; ++s) {
        if (*s < '0' || *s > '9' || value > (maximum - (unsigned)(*s - '0')) / 10) return 0;
        value = value * 10 + (unsigned)(*s - '0');
        if (value > maximum) return 0;
    }
    if (!value) return 0;
    *out = value; return 1;
}
static int ports(const char *s, struct pu_target *t) {
    char part[4];
    while (*s) {
        unsigned n = 0, value;
        while (*s && *s != '.') {
            if (n == 3) return 0;
            part[n++] = *s++;
        }
        part[n] = 0;
        if (!number(part, 255, &value) || t->port_count == PU_MAX_PORTS) return 0;
        t->ports[t->port_count++] = (unsigned char)value;
        if (*s == '.' && !*++s) return 0;
    }
    return t->port_count != 0;
}
static int unchanged(const struct stat *a, const struct stat *b) {
    if (a->st_dev != b->st_dev || a->st_ino != b->st_ino || a->st_mode != b->st_mode || a->st_size != b->st_size) return 0;
#ifdef __APPLE__
    return a->st_mtimespec.tv_sec == b->st_mtimespec.tv_sec && a->st_mtimespec.tv_nsec == b->st_mtimespec.tv_nsec &&
           a->st_ctimespec.tv_sec == b->st_ctimespec.tv_sec && a->st_ctimespec.tv_nsec == b->st_ctimespec.tv_nsec;
#else
    return a->st_mtim.tv_sec == b->st_mtim.tv_sec && a->st_mtim.tv_nsec == b->st_mtim.tv_nsec &&
           a->st_ctim.tv_sec == b->st_ctim.tv_sec && a->st_ctim.tv_nsec == b->st_ctim.tv_nsec;
#endif
}
static unsigned char *load_job(const char *path, size_t *length) {
    struct stat before, opened, after;
    /* off_t is signed and may be 32-bit, while PU_MAX_JOB is unsigned.
     * Reject nonpositive sizes before converting; keep the same 16 MiB cap. */
    if (lstat(path, &before) || !S_ISREG(before.st_mode) || before.st_size <= 0 ||
        (uintmax_t)before.st_size > (uintmax_t)PU_MAX_JOB) return NULL;
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return NULL;
    unsigned char *data = NULL;
    if (fstat(fd, &opened) || !unchanged(&before, &opened)) goto done;
    *length = (size_t)opened.st_size;
    data = malloc(*length);
    if (!data) goto done;
    size_t position = 0;
    while (position < *length) {
        if (stopped) goto failed;
        ssize_t n = read(fd, data + position, *length - position);
        if (n <= 0) goto failed; /* No retry after signal or unknown read failure. */
        position += (size_t)n;
    }
    unsigned char extra;
    if (read(fd, &extra, 1) != 0 || fstat(fd, &after) || !unchanged(&opened, &after)) goto failed;
    /* Envelope sanity only, NOT JBIG validation, authentication or a manifest
     * verifier. Caller supplies a stable reviewed offline-exported job. */
    static const unsigned char start[] = "\033E\033%-12345X@PJL ENTER LANGUAGE=ZJS\nJZJZ";
    static const unsigned char end[] = {0,0,0,16,0,0,0,1,0,0,0,0,0,0,0x5a,0x5a};
    if (*length < sizeof(start)-1+sizeof(end) || memcmp(data, start, sizeof(start)-1) ||
        memcmp(data+*length-sizeof(end), end, sizeof(end))) goto failed;
    goto done;
 failed:
    free(data); data = NULL;
 done:
    if (close(fd)) { free(data); data = NULL; } /* Never blindly retry close. */
    return data;
}
static void usage(FILE *f) {
    fputs("m1136-print-usb: Linux/libusb 1.0.26 one-shot PRINT OUT01 backend\n"
          "Default: no device access. --help is local only.\n"
          "Current CLI has no durable sink: production Linux refuses audit_required.\n"
          "Only explicit fake test builds may use this legacy unaudited route.\n"
          "Usage (ONLY after separately authorized preflight/service window):\n"
          "  m1136-print-usb --execute --service-window-confirmed --usb-lifecycle-ack\n"
          "    BUS ADDRESS PORTS SERIAL JOB_FILE CALL_MS TOTAL_MS\n"
          "PORTS is an exact decimal path, e.g. 1.2 (example, NOT a device default).\n"
          "JOB_FILE must be a stable reviewed offline-only.job; envelope check is not authentication.\n"
          "Open, serial/config/alt reads, claim, bulk OUT, release and close can affect the device.\n"
          "Release/close effects require kernel review; not a purely local operation.\n"
          "No detach/reset/clear-halt/configuration change, retry, resume or job abort.\n"
          "Timeouts are NOT a hard wall-clock bound. SIGINT/TERM stop between native calls.\n"
          "Exit 0 means host bytes confirmed/cleanup returned, NOT paper output.\n", f);
#ifdef PU_OFFLINE_TEST
    fputs("OFFLINE TEST BUILD: fake libusb symbols; never use as hardware evidence.\n", f);
#endif
}
int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--help")) { usage(stdout); return 0; }
    if (argc != 11 || strcmp(argv[1], "--execute") || strcmp(argv[2], "--service-window-confirmed") ||
        strcmp(argv[3], "--usb-lifecycle-ack")) { usage(stderr); return 2; }
    struct pu_target t = {0};
    size_t serial_len = strlen(argv[7]);
    if (!number(argv[4], 255, &t.bus) || !number(argv[5], 127, &t.address) || !ports(argv[6], &t) ||
        !serial_len || serial_len > PU_MAX_SERIAL || !number(argv[9], 30000, &t.call_timeout_ms) ||
        !number(argv[10], 300000, &t.total_timeout_ms)) { fputs("Invalid explicit target/budget\n", stderr); return 2; }
    memcpy(t.serial, argv[7], serial_len + 1);
    struct sigaction action;
    memset(&action, 0, sizeof(action)); action.sa_handler = stop_handler;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGINT, &action, NULL) || sigaction(SIGTERM, &action, NULL)) return 2;
    size_t length = 0;
    unsigned char *data = load_job(argv[8], &length);
    if (!data) { fputs("Job file rejected; no USB operation attempted\n", stderr); return 2; }
    struct pu_report r;
    int result = pu_send(&t, data, length, &stopped, &r);
    free(data); /* pu_send has returned; not an in-flight transfer cancellation. */
    printf("{\"transport_result\":\"%s\",\"result_code\":%d,\"native_rc\":%d,"
           "\"requested_bytes\":%zu,\"confirmed_bytes\":%zu,\"bulk_calls\":%u,"
           "\"bulk_attempted\":%d,\"all_bytes_confirmed\":%d,\"last_raw_count\":%d,"
           "\"last_count_known\":%d,\"uncertain_delivery\":%d,\"identity_checked\":%d,"
           "\"device_opened\":%d,\"claimed\":%d,\"claim_attempted\":%d,\"claim_rc\":%d,\"release_attempted\":%d,"
           "\"release_rc\":%d,\"release_returned\":%d,\"close_returned\":%d,\"exit_returned\":%d,"
           "\"digest_checked\":%d,\"digest_match\":%d,\"audit_failed\":%d,"
           "\"audit_callbacks\":%u,\"audit_delivered\":%u,\"audit_failed_sequence\":%u,"
           "\"device_print_verified\":false,\"offline_test_build\":%s}\n",
           pu_result_name(result), result, r.native_rc, r.requested_bytes, r.confirmed_bytes, r.bulk_calls,
           r.bulk_attempted, r.all_bytes_confirmed, r.last_raw_count, r.last_count_known, r.uncertain_delivery,
           r.identity_checked, r.device_opened, r.claimed, r.claim_attempted, r.claim_rc, r.release_attempted, r.release_rc,
           r.release_returned, r.close_returned, r.exit_returned,
           r.digest_checked, r.digest_match, r.audit_failed,
           r.audit_callbacks, r.audit_delivered, r.audit_failed_sequence,
#ifdef PU_OFFLINE_TEST
           "true"
#else
           "false"
#endif
    );
    if (fflush(stdout)) return 3; /* Report loss must not masquerade as success. */
    return result == PU_OK ? 0 : 1;
}
