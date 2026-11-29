/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wdf_path.h"
#include "wdf_preinstall.h"

struct wf_inf_context {
    void *inf, *current_inf;
    uint32_t section, line;
};
_Static_assert(sizeof(struct wf_inf_context) == 2 * sizeof(void *) + 8, "INFCONTEXT");

__declspec(dllimport) uint32_t __stdcall GetLastError(void);
__declspec(dllimport) int __stdcall CompareStringOrdinal(const uint16_t *, int, const uint16_t *, int, int);
__declspec(dllimport) void *__stdcall SetupOpenInfFileW(const uint16_t *, const uint16_t *, uint32_t, uint32_t *);
__declspec(dllimport) void __stdcall SetupCloseInfFile(void *);
__declspec(dllimport) int __stdcall SetupDiGetActualSectionToInstallW(void *, const uint16_t *, uint16_t *,
                                                                   uint32_t, uint32_t *, uint16_t **);
__declspec(dllimport) int32_t __stdcall SetupGetLineCountW(void *, const uint16_t *);
__declspec(dllimport) int __stdcall SetupGetLineByIndexW(void *, const uint16_t *, uint32_t, struct wf_inf_context *);
__declspec(dllimport) uint32_t __stdcall SetupGetFieldCount(struct wf_inf_context *);
__declspec(dllimport) int __stdcall SetupGetStringFieldW(struct wf_inf_context *, uint32_t, uint16_t *, uint32_t,
                                                        uint32_t *);

enum {
    WF_INVALID_DATA = 13, WF_INVALID_PARAMETER = 87, WF_NOT_FOUND = 1168, WF_REVISION_MISMATCH = 1306,
    WF_INF_WIN4 = 2, WF_EQUAL_STRINGS = 2, WF_SECTION_CAPACITY = 256, WF_SERVICE_CAPACITY = 32,
};

static int same_name(const uint16_t *left, const uint16_t *right)
{
    return CompareStringOrdinal(left, -1, right, -1, 1) == WF_EQUAL_STRINGS;
}

static uint32_t service_section(void *inf, const uint16_t *wdf, const uint16_t *service,
                                uint16_t selected[WF_SECTION_CAPACITY])
{
    int32_t lines = SetupGetLineCountW(inf, wdf);
    if (lines < 0)
        return GetLastError();
    int found = 0;
    for (int32_t i = 0; i < lines; i++) {
        uint16_t key[WF_SECTION_CAPACITY], name[WF_SERVICE_CAPACITY];
        struct wf_inf_context line;
        if (!SetupGetLineByIndexW(inf, wdf, (uint32_t)i, &line) ||
            !SetupGetStringFieldW(&line, 0, key, WF_SECTION_CAPACITY, 0))
            return GetLastError();
        if (!same_name(key, u"KmdfService"))
            continue;
        if (!SetupGetStringFieldW(&line, 1, name, WF_SERVICE_CAPACITY, 0))
            return GetLastError();
        if (!same_name(name, service))
            continue;
        if (found || SetupGetFieldCount(&line) != 2)
            return WF_INVALID_DATA;
        if (!SetupGetStringFieldW(&line, 2, selected, WF_SECTION_CAPACITY, 0))
            return GetLastError();
        if (!selected[0])
            return WF_INVALID_DATA;
        found = 1;
    }
    return found ? 0 : WF_NOT_FOUND;
}

static uint32_t library_version(void *inf, const uint16_t *section, struct wf_version *required)
{
    int32_t lines = SetupGetLineCountW(inf, section);
    if (lines < 0)
        return GetLastError();
    int found = 0;
    for (int32_t i = 0; i < lines; i++) {
        uint16_t key[WF_SECTION_CAPACITY], version[15];
        uint32_t units;
        struct wf_inf_context line;
        if (!SetupGetLineByIndexW(inf, section, (uint32_t)i, &line) ||
            !SetupGetStringFieldW(&line, 0, key, WF_SECTION_CAPACITY, 0))
            return GetLastError();
        if (!same_name(key, u"KmdfLibraryVersion"))
            continue;
        if (found || SetupGetFieldCount(&line) != 1)
            return WF_INVALID_DATA;
        if (!SetupGetStringFieldW(&line, 1, version, 15, &units))
            return GetLastError();
        if (!units || units > 15 || wf_decode_version(version, units - 1, 0, 0, required))
            return WF_INVALID_DATA;
        found = 1;
    }
    return found ? 0 : WF_NOT_FOUND;
}

uint32_t wf_windows_inf_version(const uint16_t *path, const uint16_t *install_section,
                               const uint16_t *service, struct wf_version *required)
{
    if (!wf_path_is_absolute(path) || !install_section || !install_section[0] || !service || !service[0] || !required)
        return WF_INVALID_PARAMETER;
    void *inf = SetupOpenInfFileW(path, 0, WF_INF_WIN4, 0);
    if (inf == (void *)(intptr_t)-1)
        return GetLastError();
    uint16_t resolved[WF_SECTION_CAPACITY], selected[WF_SECTION_CAPACITY];
    static const uint16_t suffix[] = u".Wdf";
    uint32_t units, status;
    struct wf_version parsed;
    if (!SetupDiGetActualSectionToInstallW(inf, install_section, resolved, WF_SECTION_CAPACITY - 4, &units, 0)) {
        status = GetLastError();
    } else if (!units || units > WF_SECTION_CAPACITY - 4) {
        status = WF_INVALID_DATA;
    } else {
        for (unsigned i = 0; i < sizeof(suffix) / sizeof(*suffix); i++)
            resolved[units - 1 + i] = suffix[i];
        status = service_section(inf, resolved, service, selected);
        if (!status)
            status = library_version(inf, selected, &parsed);
    }
    SetupCloseInfFile(inf);
    if (!status)
        *required = parsed;
    return status;
}

uint32_t wf_windows_assess_inf(const uint16_t *path, const uint16_t *install_section,
                              const uint16_t *service, const struct wf_version *candidate,
                              int equal_eligible, struct wf_preinstall_plan *plan)
{
    if (!candidate || !plan)
        return WF_INVALID_PARAMETER;
    struct wf_version required;
    uint32_t result = wf_windows_inf_version(path, install_section, service, &required);
    if (result)
        return result;
    if (required.major != candidate->major || required.minor > candidate->minor)
        return WF_REVISION_MISMATCH;
    return wf_windows_assess_preinstall(candidate, equal_eligible, plan);
}
