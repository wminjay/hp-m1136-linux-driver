/* SPDX-License-Identifier: GPL-2.0-or-later */
#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0600
#include <windows.h>
#include <winspool.h>
#include <stddef.h>

typedef DWORD (WINAPI *capabilities_fn)(PCWSTR, DWORD, PBYTE, DWORD, PDWORD);

_Static_assert(sizeof(PRINTPROCESSOR_CAPS_1) == 16 && sizeof(PRINTPROCESSOR_CAPS_2) == 36,
               "Print processor capability structure sizes");
_Static_assert(NORMAL_PRINT == 0 && offsetof(PRINTPROCESSOR_CAPS_2, dwNumberOfCopies) == 12 &&
               offsetof(PRINTPROCESSOR_CAPS_2, dwDuplexHandlingCaps) == 16 &&
               offsetof(PRINTPROCESSOR_CAPS_2, dwScalingCaps) == 32,
               "Print processor capability structure layout");

static BOOL check_datatype(capabilities_fn capabilities, PCWSTR datatype, DWORD copies)
{
    union {
        PRINTPROCESSOR_CAPS_1 v1;
        PRINTPROCESSOR_CAPS_2 v2;
        BYTE bytes[64];
    } output;
    for (DWORD size = 0; size <= sizeof(output.bytes); ++size) {
        for (DWORD i = 0; i < sizeof(output.bytes); ++i)
            output.bytes[i] = 0xa5;
        DWORD needed = 0;
        DWORD result = capabilities(datatype, PRINTER_ATTRIBUTE_LOCAL, output.bytes, size, &needed);
        DWORD written = 0;
        if (size < sizeof(output.v1)) {
            if (result != ERROR_MORE_DATA || needed != sizeof(output.v2))
                return FALSE;
        } else if (size < sizeof(output.v2)) {
            const PRINTPROCESSOR_CAPS_1 *caps = &output.v1;
            if (result || needed != sizeof(*caps) || caps->dwLevel != 1 || caps->dwNupOptions != 1 ||
                caps->dwPageOrderFlags != NORMAL_PRINT || caps->dwNumberOfCopies != copies)
                return FALSE;
            written = sizeof(*caps);
        } else {
            const PRINTPROCESSOR_CAPS_2 *caps = &output.v2;
            if (result || needed != sizeof(*caps) || caps->dwLevel != 2 || caps->dwNupOptions != 1 ||
                caps->dwPageOrderFlags != NORMAL_PRINT || caps->dwNumberOfCopies != copies ||
                caps->dwDuplexHandlingCaps || caps->dwNupDirectionCaps || caps->dwNupBorderCaps ||
                caps->dwBookletHandlingCaps || caps->dwScalingCaps)
                return FALSE;
            written = sizeof(*caps);
        }
        for (DWORD i = written; i < sizeof(output.bytes); ++i)
            if (output.bytes[i] != 0xa5)
                return FALSE;
    }
    return TRUE;
}

static void report(const char *line)
{
    DWORD length = 0, written;
    while (line[length])
        ++length;
    (void)WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), line, length, &written, NULL);
}

void print_caps_main(void)
{
    HMODULE module = LoadLibraryW(L"m1136_print_processor.dll");
    if (!module) {
        report("Could not load m1136_print_processor.dll\r\n");
        ExitProcess(2);
    }
    FARPROC export = GetProcAddress(module, "GetPrintProcessorCapabilities");
    capabilities_fn capabilities = (capabilities_fn)(void (*)(void))export;
    BOOL ok = capabilities && check_datatype(capabilities, L"RAW", 1) &&
        check_datatype(capabilities, L"iMf", 32767);
    BYTE data[sizeof(PRINTPROCESSOR_CAPS_2)] = {0xa5};
    DWORD needed = 0;
    ok = ok && capabilities(L"RAW", 0, NULL, 0, &needed) == ERROR_MORE_DATA && needed == sizeof(data) &&
        capabilities(L"EMF", 0, data, sizeof(data), &needed) == ERROR_INVALID_DATATYPE &&
        needed == sizeof(data) && data[0] == 0xa5 &&
        capabilities(L"RAW", 0, data, sizeof(data), NULL) == ERROR_INVALID_PARAMETER;
    if (!FreeLibrary(module))
        ok = FALSE;
    report(ok ? "RAW and IMF capability levels 1 and 2 passed (130 buffer checks)\r\n" :
        "Print processor capabilities check failed\r\n");
    ExitProcess(ok ? 0 : 1);
}
