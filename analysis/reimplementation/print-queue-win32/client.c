/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_queue_win32.h"
#include <stddef.h>

__declspec(dllimport) void *PQ_CALL LoadLibraryW(const uint16_t *);
__declspec(dllimport) void *PQ_CALL GetProcAddress(void *, const char *);
__declspec(dllimport) int PQ_CALL FreeLibrary(void *);
__declspec(dllimport) uint32_t PQ_CALL GetLastError(void);
int printf(const char *, ...);
_Noreturn void exit(int);

typedef int32_t (PQ_CALL *event_fn)(void *, void *, int32_t, uint32_t, void *, uint32_t, void *);
typedef int32_t (PQ_CALL *properties_fn)(void *, void *, uint16_t *, unsigned char *, unsigned char *, uint32_t);

void smoke_main(void) {
    static const uint16_t path[] = u".\\m1136_print_config.dll";
    void *module = LoadLibraryW(path);
    if (!module) {
        printf("LoadLibraryW failed: %u\n", GetLastError());
        exit(10);
    }
    event_fn event = (event_fn)GetProcAddress(module, "DrvDocumentEvent");
    properties_fn properties = (properties_fn)GetProcAddress(module, "DrvDocumentProperties");
    if (!event || !properties)
        exit(11);
    unsigned char *mode = NULL;
    int32_t no_queue = properties(NULL, NULL, NULL, NULL, NULL, 0);
    int32_t post = event(NULL, NULL, 2, sizeof(mode), &mode, 0, NULL);
    int32_t unsupported = event(NULL, NULL, 5, 0, NULL, 0, NULL);
    if (!FreeLibrary(module))
        exit(12);
    printf("{\"loaded\":true,\"exports\":2,\"no_queue\":%d,\"post\":%d,\"unsupported\":%d,\"unloaded\":true}\n",
           no_queue, post, unsupported);
    exit(no_queue == -1 && post == 1 && unsupported == 0 ? 0 : 13);
}
