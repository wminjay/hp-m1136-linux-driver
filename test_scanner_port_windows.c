/* SPDX-License-Identifier: GPL-2.0-or-later. NULL-only ABI probe, no device. */
#include "scanner_capture_port_win32.h"
#include <stddef.h>
#define IMPORT __declspec(dllimport)
#define CALL __stdcall
IMPORT void *CALL LoadLibraryW(const uint16_t *);
IMPORT void *CALL GetProcAddress(void *,const char *);
IMPORT int CALL FreeLibrary(void *);
IMPORT void CALL ExitProcess(uint32_t);
typedef int (*acquire_fn)(struct cp_state **,const struct cp_request *,struct cp_page *,struct cp_result *,cp_callback,void *);
typedef int (*release_fn)(struct cp_state **);
void scanner_port_probe(void) {
    const uint16_t name[]=u"m1136_scanner_port_partial.dll";void *h=LoadLibraryW(name);if(!h) {ExitProcess(2);return;}
    acquire_fn acquire=(acquire_fn)GetProcAddress(h,"cp_acquire");release_fn release=(release_fn)GetProcAddress(h,"cp_release");
    int ok=acquire && release && acquire(NULL,NULL,NULL,NULL,NULL,NULL)==CP_ARGUMENT && release(NULL)==CP_ARGUMENT;
    if(!FreeLibrary(h)) {ExitProcess(3);return;}ExitProcess(ok?0:4);
}
