/* SPDX-License-Identifier: GPL-2.0-or-later */
#define WIN32_LEAN_AND_MEAN
#include <Windows.h>
#include <SetupAPI.h>
#include "wdf_path.h"

enum { STORE_CAPACITY = 512 };

struct store_probe {
    DWORD stage, verify, remove;
    WCHAR published[MAX_PATH];
};

static int oem_name(const WCHAR *name)
{
    if ((name[0] | 32) != 'o' || (name[1] | 32) != 'e' || (name[2] | 32) != 'm')
        return 0;
    unsigned i = 3;
    while (name[i] >= '0' && name[i] <= '9')
        i++;
    return i > 3 && name[i] == '.' && (name[i+1] | 32) == 'i' &&
           (name[i+2] | 32) == 'n' && (name[i+3] | 32) == 'f' && !name[i+4];
}

static int member_name(const WCHAR *name)
{
    if (!name[0] || name[0] == '.' || name[0] == '\\')
        return 0;
    for (unsigned i = 0; name[i]; i++) {
        WCHAR c = name[i];
        if (c == '\\') {
            if (!name[i+1] || name[i+1] == '\\' || name[i+1] == '.')
                return 0;
        } else if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                     (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-')) {
            return 0;
        }
    }
    return 1;
}

static DWORD sibling(const WCHAR *inf, const WCHAR *name, WCHAR out[STORE_CAPACITY])
{
    unsigned prefix = 0;
    for (unsigned i = 0; inf[i]; i++)
        if (inf[i] == '\\' || inf[i] == '/')
            prefix = i + 1;
    if (!prefix || prefix >= STORE_CAPACITY)
        return ERROR_INVALID_NAME;
    for (unsigned i = 0; i < prefix; i++)
        out[i] = inf[i];
    for (unsigned i = 0; prefix + i < STORE_CAPACITY; i++) {
        out[prefix+i] = name[i];
        if (!name[i])
            return ERROR_SUCCESS;
    }
    return ERROR_INSUFFICIENT_BUFFER;
}

static DWORD compare_files(const WCHAR *expected, const WCHAR *actual)
{
    HANDLE first = CreateFileW(expected, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (first == INVALID_HANDLE_VALUE)
        return GetLastError();
    HANDLE second = CreateFileW(actual, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    DWORD status = ERROR_SUCCESS;
    if (second == INVALID_HANDLE_VALUE) {
        status = GetLastError();
    } else {
        BYTE left[256], right[256];
        DWORD a, b;
        for (;;) {
            if (!ReadFile(first, left, sizeof(left), &a, NULL) || !ReadFile(second, right, sizeof(right), &b, NULL)) {
                status = GetLastError();
                break;
            }
            if (a != b)
                status = ERROR_INVALID_DATA;
            for (DWORD i = 0; !status && i < a; i++)
                if (left[i] != right[i])
                    status = ERROR_INVALID_DATA;
            if (status || !a)
                break;
        }
        CloseHandle(second);
    }
    CloseHandle(first);
    return status;
}

static DWORD absent(const WCHAR *path)
{
    if (GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES)
        return ERROR_ALREADY_EXISTS;
    DWORD status = GetLastError();
    return status == ERROR_FILE_NOT_FOUND || status == ERROR_PATH_NOT_FOUND ? ERROR_SUCCESS : status;
}

static void probe_store(const WCHAR *inf, const WCHAR *const *members, int count, struct store_probe *result)
{
    result->stage = ERROR_INVALID_PARAMETER;
    result->verify = result->remove = ERROR_INVALID_STATE;
    result->published[0] = 0;
    if (!wf_path_is_absolute(inf) || count < 1)
        return;
    for (int i = 0; i < count; i++)
        if (!member_name(members[i]))
            return;
    WCHAR *filename = NULL;
    if (!SetupCopyOEMInfW(inf, NULL, SPOST_PATH, SP_COPY_NOOVERWRITE, result->published,
                         MAX_PATH, NULL, &filename)) {
        result->stage = GetLastError();
        result->published[0] = 0;
        return;
    }
    result->stage = ERROR_SUCCESS;
    if (!filename || !oem_name(filename)) {
        result->verify = ERROR_INVALID_NAME;
        return;
    }

    WCHAR store[STORE_CAPACITY], source[STORE_CAPACITY], destination[STORE_CAPACITY];
    if (!SetupGetInfDriverStoreLocationW(result->published, NULL, NULL, store, STORE_CAPACITY, NULL)) {
        result->verify = GetLastError();
    } else {
        result->verify = compare_files(inf, store);
        for (int i = 0; !result->verify && i < count; i++) {
            DWORD status = sibling(inf, members[i], source);
            if (!status)
                status = sibling(store, members[i], destination);
            if (!status)
                status = compare_files(source, destination);
            result->verify = status;
        }
    }
    /* Only remove the publication this call added, and recheck its identity. */
    result->remove = compare_files(inf, result->published);
    if (result->remove)
        return;
    if (!SetupUninstallOEMInfW(filename, 0, NULL)) {
        result->remove = GetLastError();
        return;
    }
    result->remove = absent(result->published);
    if (!result->remove && !result->verify)
        result->remove = absent(store);
}

__declspec(dllimport) PWSTR *WINAPI CommandLineToArgvW(PCWSTR, int *);

static void print_status(const char *label, DWORD number)
{
    char line[80], digits[10];
    unsigned used = 0, n = 0;
    while (label[used]) {
        line[used] = label[used];
        used++;
    }
    do {
        digits[n++] = (char)('0' + number % 10);
        number /= 10;
    } while (number);
    while (n)
        line[used++] = digits[--n];
    line[used++] = '\r';
    line[used++] = '\n';
    DWORD written;
    WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), line, used, &written, NULL);
}

void wdfStoreMain(void)
{
    int argc;
    PWSTR *argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!argv || argc < 3) {
        print_status("Usage: wdf-store <absolute-inf> <relative-member> [...]  error ", ERROR_INVALID_PARAMETER);
        ExitProcess(2);
    }
    struct store_probe probe;
    probe_store(argv[1], (const WCHAR *const *)&argv[2], argc - 2, &probe);
    LocalFree(argv);
    print_status("Stage status ", probe.stage);
    print_status("Store member verification status ", probe.verify);
    print_status("Rollback status ", probe.remove);
    if (probe.published[0]) {
        char output[4 * MAX_PATH + 2];
        int length = WideCharToMultiByte(CP_UTF8, 0, probe.published, -1, output, sizeof(output) - 2, NULL, NULL);
        DWORD written;
        if (length > 0) {
            output[length - 1] = '\r';
            output[length] = '\n';
            WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), output, (DWORD)length + 1, &written, NULL);
        }
    }
    ExitProcess(probe.stage ? 3 : probe.verify ? 4 : probe.remove ? 5 : 0);
}
