/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wdf_path.h"

__declspec(dllimport) uint32_t __stdcall GetWindowsDirectoryW(uint16_t *output, uint32_t capacity);
__declspec(dllimport) void *__stdcall GetStdHandle(uint32_t id);
__declspec(dllimport) int __stdcall WriteFile(void *file, const void *buffer, uint32_t length,
                                            uint32_t *written, void *overlapped);
__declspec(dllimport) __attribute__((noreturn)) void __stdcall ExitProcess(uint32_t result);

static void print(const char *message)
{
    uint32_t length = 0, written;
    while (message[length])
        length++;
    if (!WriteFile(GetStdHandle((uint32_t)-11), message, length, &written, 0) || written != length)
        ExitProcess(8);
}

void mainCRTStartup(void)
{
    static const uint16_t suffix[] = u"\\system32\\drivers\\wdf01000.sys";
    enum { CAP = 512, DRIVER_FILE_LENGTH = sizeof(u"wdf01000.sys") / sizeof(uint16_t) - 1 };
    uint16_t directory[CAP], actual[CAP + 1];
    uint32_t root_length = GetWindowsDirectoryW(directory, CAP);
    uint32_t suffix_length = sizeof(suffix) / sizeof(*suffix) - 1;
    uint32_t length = root_length + suffix_length;
    if (!root_length || root_length >= CAP - suffix_length) {
        print("FAIL GetWindowsDirectoryW\r\n");
        ExitProcess(1);
    }
    for (uint32_t i = 0; i <= suffix_length; i++)
        directory[root_length + i] = suffix[i];

    /* Exercise every output boundary from zero capacity through exact fit. */
    for (uint32_t capacity = 0; capacity <= length + 1; capacity++) {
        actual[capacity] = 0x55aa;
        uint32_t status = wf_windows_driver_path(1, 9, actual, capacity);
        uint32_t expected = !capacity ? 87 : capacity <= length - DRIVER_FILE_LENGTH ? 122 : capacity <= length ? 111 : 0;
        if (status != expected || actual[capacity] != 0x55aa) {
            print("FAIL directory or path capacity status\r\n");
            ExitProcess(2);
        }
        if (!capacity)
            continue;
        uint32_t prefix = capacity <= root_length ? 0 : capacity - 1;
        for (uint32_t i = 0; i < prefix; i++) {
            if (actual[i] != directory[i]) {
                print("FAIL directory or path prefix\r\n");
                ExitProcess(3);
            }
        }
        if (actual[prefix]) {
            print("FAIL directory or path terminator\r\n");
            ExitProcess(4);
        }
    }
    if (wf_windows_driver_path(1, 46656, actual, CAP) != 87 || actual[0]) {
        print("FAIL out-of-range version\r\n");
        ExitProcess(5);
    }
    if (wf_version_base36(1, 9, actual, CAP) || actual[0] != '0' || actual[1] != '1' ||
        actual[2] != '0' || actual[3] != '0' || actual[4] != '9' || actual[5]) {
        print("FAIL package version\r\n");
        ExitProcess(6);
    }
    print(sizeof(void *) == 8 ? "PASS WDF path Win32 x64\r\n" : "PASS WDF path Win32 x86\r\n");
    ExitProcess(0);
}
