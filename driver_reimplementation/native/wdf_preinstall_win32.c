/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wdf_preinstall.h"
#include "wdf_path.h"

#if defined(_WIN32)
#define WF_IMPORT __declspec(dllimport)
#define WF_CALL __stdcall
#else
#define WF_IMPORT
#define WF_CALL
#endif

WF_IMPORT void *WF_CALL OpenSCManagerW(const uint16_t *, const uint16_t *, uint32_t);
WF_IMPORT void *WF_CALL OpenServiceW(void *, const uint16_t *, uint32_t);
WF_IMPORT int WF_CALL QueryServiceStatusEx(void *, uint32_t, void *, uint32_t, uint32_t *);
WF_IMPORT int WF_CALL CloseServiceHandle(void *);
WF_IMPORT uint32_t WF_CALL GetLastError(void);
WF_IMPORT uint32_t WF_CALL RegGetValueW(void *, const uint16_t *, const uint16_t *, uint32_t, uint32_t *, void *, uint32_t *);
WF_IMPORT uint32_t WF_CALL RegOpenKeyExW(void *, const uint16_t *, uint32_t, uint32_t, void **);
WF_IMPORT uint32_t WF_CALL RegCloseKey(void *);

struct wf_os_version {
    uint32_t size, major, minor, build, platform;
    uint16_t service_pack[128], sp_major, sp_minor, suite;
    uint8_t product, reserved;
};
_Static_assert(sizeof(struct wf_os_version) == 284, "OSVERSIONINFOEXW");
WF_IMPORT uint64_t WF_CALL VerSetConditionMask(uint64_t, uint32_t, uint8_t);
WF_IMPORT int WF_CALL VerifyVersionInfoW(struct wf_os_version *, uint32_t, uint64_t);

#define WF_HKLM ((void *)(intptr_t)(int32_t)0x80000002u)
enum {
    WF_FILE_NOT_FOUND = 2, WF_PATH_NOT_FOUND = 3, WF_INVALID_DATA = 13, WF_INVALID_PARAMETER = 87,
    WF_MODULE_NOT_FOUND = 126,
    WF_BUSY = 170, WF_OLD_WIN_VERSION = 1150, WF_SERVICE_DOES_NOT_EXIST = 1060, WF_CONNECT = 1, WF_QUERY_STATUS = 4,
    WF_KEY_QUERY_VALUE = 1, WF_KEY_READ = 0x20019, WF_RRF_SZ = 2, WF_RRF_DWORD = 16, WF_STOPPED = 1, WF_RUNNING = 4,
    WF_OS_MINOR = 1, WF_OS_MAJOR = 2, WF_OS_GREATER_EQUAL = 3,
    WF_SERVICE_NAME_CAPACITY = 20,
};

static uint32_t read_service_name(uint16_t name[WF_SERVICE_NAME_CAPACITY])
{
    uint32_t bytes = WF_SERVICE_NAME_CAPACITY * sizeof(*name);
    uint32_t status = RegGetValueW(WF_HKLM,
        u"System\\CurrentControlSet\\Control\\Wdf\\Kmdf\\KmdfLibrary\\Versions\\1",
        u"Service", WF_RRF_SZ, 0, name, &bytes);
    if (status == WF_FILE_NOT_FOUND || status == WF_PATH_NOT_FOUND) {
        static const uint16_t fallback[] = u"Wdf01000";
        for (unsigned i = 0; i < sizeof(fallback) / sizeof(*fallback); i++)
            name[i] = fallback[i];
        return 0;
    }
    if (status)
        return status;
    if (bytes < 4 * sizeof(*name) || bytes > WF_SERVICE_NAME_CAPACITY * sizeof(*name) || bytes % sizeof(*name))
        return WF_INVALID_DATA;
    unsigned units = bytes / sizeof(*name);
    if ((name[0] | 32) != 'w' || (name[1] | 32) != 'd' || (name[2] | 32) != 'f' || name[units - 1])
        return WF_INVALID_DATA;
    for (unsigned i = 0; i < units - 1; i++) {
        if (!name[i] || name[i] == '\\' || name[i] == '/')
            return WF_INVALID_DATA;
    }
    return 0;
}

static uint32_t read_parameters(const uint16_t *name, struct wf_version *version)
{
    static const uint16_t prefix[] = u"System\\CurrentControlSet\\Services\\";
    static const uint16_t suffix[] = u"\\Parameters";
    uint16_t key[sizeof(prefix) / 2 + WF_SERVICE_NAME_CAPACITY + sizeof(suffix) / 2];
    unsigned end = 0;
    for (unsigned i = 0; prefix[i]; i++)
        key[end++] = prefix[i];
    while (*name)
        key[end++] = *name++;
    for (unsigned i = 0; i < sizeof(suffix) / sizeof(*suffix); i++)
        key[end++] = suffix[i];

    void *parameters = 0;
    uint32_t status = RegOpenKeyExW(WF_HKLM, key, 0, WF_KEY_QUERY_VALUE, &parameters);
    if (status)
        return status;
    static const uint16_t *const fields[] = {u"MajorVersion", u"MinorVersion", u"BuildNumber"};
    uint32_t values[3];
    for (unsigned i = 0; i < 3; i++) {
        uint32_t bytes = sizeof(values[i]);
        status = RegGetValueW(parameters, 0, fields[i], WF_RRF_DWORD, 0, &values[i], &bytes);
        if (status || bytes != sizeof(values[i])) {
            if (!status)
                status = WF_INVALID_DATA;
            break;
        }
    }
    uint32_t closed = RegCloseKey(parameters);
    if (!status && !closed)
        *version = (struct wf_version){values[0], values[1], values[2], 1};
    return status ? status : closed;
}

static uint32_t query_state(void *service, uint32_t *state)
{
    uint32_t data[9], needed;
    if (!QueryServiceStatusEx(service, 0, data, sizeof(data), &needed))
        return GetLastError();
    *state = data[1];
    return 0;
}

uint32_t wf_windows_running_version(struct wf_running_version *output)
{
    if (!output)
        return WF_INVALID_PARAMETER;
    uint16_t name[WF_SERVICE_NAME_CAPACITY];
    uint32_t status = read_service_name(name);
    if (status)
        return status;
    void *manager = OpenSCManagerW(0, 0, WF_CONNECT);
    if (!manager)
        return GetLastError();
    void *service = OpenServiceW(manager, name, WF_QUERY_STATUS);
    struct wf_running_version observed = {0};
    if (!service) {
        status = GetLastError();
        if (status == WF_SERVICE_DOES_NOT_EXIST)
            status = 0;
    } else {
        uint32_t state = 0;
        status = query_state(service, &state);
        if (!status && state == WF_RUNNING) {
            observed.state = WF_SERVICE_RUNNING;
            status = read_parameters(name, &observed.version);
            if (!status) {
                status = query_state(service, &state);
                if (!status && state != WF_RUNNING)
                    status = WF_BUSY;
            }
        } else if (!status) {
            observed.state = WF_SERVICE_STOPPED;
            if (state != WF_STOPPED)
                status = WF_BUSY;
        }
        if (!CloseServiceHandle(service) && !status)
            status = GetLastError();
    }
    if (!CloseServiceHandle(manager) && !status)
        status = GetLastError();
    if (!status)
        *output = observed;
    return status;
}

static uint32_t check_equal_eligibility(const struct wf_version *candidate,
                                       const struct wf_running_version *running, int *eligible)
{
    struct wf_os_version vista;
    /* Keep this initialization freestanding for the WinPE probe. */
    volatile unsigned char *bytes = (volatile unsigned char *)&vista;
    for (unsigned i = 0; i < sizeof(vista); i++)
        bytes[i] = 0;
    vista.size = sizeof(vista);
    vista.major = 6;
    uint64_t condition = VerSetConditionMask(0, WF_OS_MAJOR, WF_OS_GREATER_EQUAL);
    condition = VerSetConditionMask(condition, WF_OS_MINOR, WF_OS_GREATER_EQUAL);
    if (!VerifyVersionInfoW(&vista, WF_OS_MAJOR | WF_OS_MINOR, condition)) {
        uint32_t status = GetLastError();
        if (status != WF_OLD_WIN_VERSION)
            return status;

        static const uint16_t prefix[] = u"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Wdf";
        enum { PREFIX_UNITS = sizeof(prefix) / sizeof(*prefix) - 1, VERSION_CAPACITY = 15 };
        uint16_t key[PREFIX_UNITS + VERSION_CAPACITY];
        for (unsigned i = 0; i < PREFIX_UNITS; i++)
            key[i] = prefix[i];
        status = wf_version_base36(candidate->major, candidate->minor, key + PREFIX_UNITS, VERSION_CAPACITY);
        if (status)
            return status;
        void *entry = 0;
        status = RegOpenKeyExW(WF_HKLM, key, 0, WF_KEY_READ, &entry);
        if (status == WF_FILE_NOT_FOUND || status == WF_PATH_NOT_FOUND) {
            *eligible = 0;
            return 0;
        }
        if (status)
            return status;
        status = RegCloseKey(entry);
        if (status)
            return status;
    }
    *eligible = running->state != WF_SERVICE_ABSENT;
    return 0;
}

uint32_t wf_windows_assess_preinstall(const struct wf_version *candidate, int equal_eligible,
                                     struct wf_preinstall_plan *plan)
{
    if (!candidate || !plan || candidate->major != 1 || equal_eligible < -1 || equal_eligible > 1)
        return WF_INVALID_PARAMETER;
    struct wf_version disk;
    uint32_t status = wf_windows_installed_version(candidate->major, candidate->minor, &disk);
    if (status == WF_FILE_NOT_FOUND || status == WF_MODULE_NOT_FOUND) {
        *plan = wf_plan_preinstall(candidate, 0, 0, equal_eligible);
        return 0;
    }
    if (status)
        return status;
    struct wf_running_version running;
    status = wf_windows_running_version(&running);
    if (!status && equal_eligible < 0 && wf_compare_version(&disk, candidate) == WF_VERSION_EQUAL)
        status = check_equal_eligibility(candidate, &running, &equal_eligible);
    if (!status)
        *plan = wf_plan_preinstall(candidate, &disk, &running, equal_eligible);
    return status;
}
