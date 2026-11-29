/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Exercise the Windows synchronization path used by the print processor. */
#include <stddef.h>
#include <stdint.h>

#define WIN_IMPORT __declspec(dllimport)
typedef int (__stdcall *sleep_condition)(void **, void **, uint32_t, uint32_t);
typedef intptr_t (__stdcall *win_proc)(void);

WIN_IMPORT void __stdcall AcquireSRWLockExclusive(void **);
WIN_IMPORT void __stdcall ReleaseSRWLockExclusive(void **);
WIN_IMPORT void __stdcall WakeAllConditionVariable(void **);
WIN_IMPORT int __stdcall SleepConditionVariableSRW(void **, void **, uint32_t, uint32_t);
WIN_IMPORT void * __stdcall LoadLibraryExW(const wchar_t *, void *, uint32_t);
WIN_IMPORT win_proc __stdcall GetProcAddress(void *, const char *);
WIN_IMPORT int __stdcall FreeLibrary(void *);
WIN_IMPORT uint32_t __stdcall GetLastError(void);
WIN_IMPORT void * __stdcall GetStdHandle(uint32_t);
WIN_IMPORT int __stdcall WriteFile(void *, const void *, uint32_t, uint32_t *, void *);
WIN_IMPORT __declspec(noreturn) void __stdcall ExitProcess(uint32_t);

enum { LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x800, ERROR_TIMEOUT = 1460 };

static int report(const char *message, uint32_t length) {
    uint32_t wrote = 0;
    return WriteFile(GetStdHandle((uint32_t)-11), message, length, &wrote, NULL) && wrote == length;
}

static int wait_times_out(sleep_condition wait) {
    void *lock = NULL;
    void *condition = NULL;
    AcquireSRWLockExclusive(&lock);
    int woke = wait(&condition, &lock, 0, 0);
    uint32_t status = woke ? 0 : GetLastError();
    ReleaseSRWLockExclusive(&lock);
    WakeAllConditionVariable(&condition);
    return !woke && status == ERROR_TIMEOUT;
}

void __cdecl m1136_print_sync_probe_main(void) {
    if (!wait_times_out(SleepConditionVariableSRW)) {
        ExitProcess(1);
    }
    static const char static_pass[] = "PASS KERNEL32 synchronization imports and zero-timeout wait\r\n";
    if (!report(static_pass, sizeof(static_pass) - 1)) {
        ExitProcess(2);
    }
    void *module = LoadLibraryExW(L"api-ms-win-core-synch-l1-2-0.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!module) {
        ExitProcess(3);
    }
    sleep_condition wait = (sleep_condition)(uintptr_t)GetProcAddress(module, "SleepConditionVariableSRW");
    int passed = wait && wait_times_out(wait);
    if (!FreeLibrary(module)) {
        ExitProcess(4);
    }
    if (!passed) {
        ExitProcess(5);
    }
    static const char dynamic_pass[] = "PASS API set l1-2-0 loaded, waited, and released\r\n";
    ExitProcess(report(dynamic_pass, sizeof(dynamic_pass) - 1) ? 0 : 6);
}
