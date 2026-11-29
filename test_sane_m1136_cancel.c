/* SPDX-License-Identifier: GPL-2.0-or-later */
#define _POSIX_C_SOURCE 200809L
#include <sane/sane.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

SANE_Status sane_m1136_open(SANE_String_Const, SANE_Handle *);
void sane_m1136_close(SANE_Handle);
SANE_Status sane_m1136_control_option(SANE_Handle, SANE_Int, SANE_Action, void *, SANE_Int *);
SANE_Status sane_m1136_get_parameters(SANE_Handle, SANE_Parameters *);
SANE_Status sane_m1136_start(SANE_Handle);
SANE_Status sane_m1136_read(SANE_Handle, SANE_Byte *, SANE_Int, SANE_Int *);
void sane_m1136_cancel(SANE_Handle);

static void check(int passed, const char *description) {
    if (passed) return;
    fprintf(stderr, "FAIL: %s\n", description);
    exit(1);
}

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
    sane_m1136_close(handle);
    puts("Confirmed cancellation, preserved worker failure, and verified exact pixels on the next scan.");
    puts("Verified 75 dpi geometry, 600 dpi crop forwarding and full-bed pixel-budget rejection.");
    return 0;
}
