/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wdf_path.h"
#include "wdf_version.h"

__declspec(dllimport) void *__stdcall LoadLibraryExW(const uint16_t *, void *, uint32_t);
__declspec(dllimport) int __stdcall FreeLibrary(void *);
__declspec(dllimport) uint32_t __stdcall GetLastError(void);
__declspec(dllimport) int __stdcall LoadStringW(void *, uint32_t, uint16_t *, int);
__declspec(dllimport) void *__stdcall FindResourceW(void *, const uint16_t *, const uint16_t *);
__declspec(dllimport) uint32_t __stdcall SizeofResource(void *, void *);
__declspec(dllimport) void *__stdcall LoadResource(void *, void *);
__declspec(dllimport) const void *__stdcall LockResource(void *);

static int absolute_path(const uint16_t *path)
{
    if (!path || !path[0])
        return 0;
    uint16_t first = path[0] | 0x20;
    return ((first >= 'a' && first <= 'z') && path[1] == ':' && path[2] == '\\') ||
        (path[0] == '\\' && path[1] == '\\');
}

uint32_t wf_windows_version_from_file(const uint16_t *path, struct wf_version *version)
{
    enum { LOAD_AS_DATAFILE = 2, RCDATA = 10 };
    if (!version || !absolute_path(path))
        return 87;
    void *module = LoadLibraryExW(path, 0, LOAD_AS_DATAFILE);
    if (!module)
        return GetLastError();

    const uint16_t *text = 0;
    int units = LoadStringW(module, 100, (uint16_t *)&text, 0);
    void *resource = FindResourceW(module, u"KMDF_VERSION_RC", (const uint16_t *)(uintptr_t)RCDATA);
    uint32_t bytes = resource ? SizeofResource(module, resource) : 0;
    void *loaded = bytes == 12 ? LoadResource(module, resource) : 0;
    const unsigned char *binary = loaded ? LockResource(loaded) : 0;

    struct wf_version parsed;
    uint32_t result = wf_decode_version(text, units > 0 ? (uint32_t)units : 0, binary, bytes, &parsed);
    if (!FreeLibrary(module) && !result)
        return GetLastError();
    if (!result)
        *version = parsed;
    return result;
}

uint32_t wf_windows_installed_version(uint32_t major, uint32_t minor, struct wf_version *version)
{
    uint16_t path[260];
    uint32_t result = wf_windows_driver_path(major, minor, path, 260);
    return result ? result : wf_windows_version_from_file(path, version);
}
