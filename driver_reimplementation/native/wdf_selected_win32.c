/* SPDX-License-Identifier: GPL-2.0-or-later */
#define WIN32_LEAN_AND_MEAN
#include <Windows.h>
#include <SetupAPI.h>
#include "wdf_path.h"
#include "wdf_preinstall.h"

_Static_assert(sizeof(SP_DRVINFO_DETAIL_DATA_W) == (sizeof(void *) == 8 ? 0x630 : 0x622),
               "SetupAPI driver detail ABI");

static int terminated(const WCHAR *text, unsigned capacity)
{
    for (unsigned i = 0; i < capacity; i++)
        if (!text[i])
            return 1;
    return 0;
}

uint32_t wf_windows_assess_selected_driver(void *device_set, void *device, const uint16_t *service,
                                           const struct wf_version *candidate, int equal_eligible,
                                           struct wf_preinstall_plan *plan)
{
    if (!device_set || device_set == INVALID_HANDLE_VALUE || !service || !service[0] || !candidate || !plan)
        return ERROR_INVALID_PARAMETER;

    SP_DRVINFO_DATA_W selected;
    selected.cbSize = sizeof(selected);
    if (!SetupDiGetSelectedDriverW(device_set, device, &selected))
        return GetLastError();

    SP_DRVINFO_DETAIL_DATA_W detail;
    detail.cbSize = sizeof(detail);
    if (!SetupDiGetDriverInfoDetailW(device_set, device, &selected, &detail, sizeof(detail), NULL)) {
        DWORD status = GetLastError();
        /* SetupAPI fills the fixed fields even when the trailing ID list is too long. */
        if (status != ERROR_INSUFFICIENT_BUFFER)
            return status;
    }
    if (!terminated(detail.InfFileName, MAX_PATH) || !terminated(detail.SectionName, LINE_LEN))
        return ERROR_INVALID_DATA;
    return wf_windows_assess_inf(detail.InfFileName, detail.SectionName, service, candidate, equal_eligible, plan);
}

uint32_t wf_windows_assess_device_inf(void *device_set, void *device, const uint16_t *path,
                                     const uint16_t *service, const struct wf_version *candidate,
                                     struct wf_preinstall_plan *plan)
{
    if (!device_set || device_set == INVALID_HANDLE_VALUE || !device || !wf_path_is_absolute(path) ||
        !service || !service[0] || !candidate || !plan)
        return ERROR_INVALID_PARAMETER;

    SP_DRVINFO_DATA_W driver;
    driver.cbSize = sizeof(driver);
    if (SetupDiGetSelectedDriverW(device_set, device, &driver))
        return ERROR_INVALID_STATE;
    DWORD status = GetLastError();
    if (status != ERROR_NO_DRIVER_SELECTED)
        return status;

    SP_DEVINSTALL_PARAMS_W params;
    params.cbSize = sizeof(params);
    if (!SetupDiGetDeviceInstallParamsW(device_set, device, &params))
        return GetLastError();
    if (params.FlagsEx & DI_FLAGSEX_DIDCOMPATINFO)
        return ERROR_INVALID_STATE;
    params.Flags = (params.Flags & ~DI_COMPAT_FROM_CLASS) | DI_ENUMSINGLEINF;
    params.FlagsEx = (params.FlagsEx & ~DI_FLAGSEX_APPENDDRIVERLIST) | DI_FLAGSEX_ALLOWEXCLUDEDDRVS;
    unsigned i = 0;
    while (i + 1 < MAX_PATH && path[i]) {
        params.DriverPath[i] = path[i];
        i++;
    }
    if (path[i])
        return ERROR_INSUFFICIENT_BUFFER;
    params.DriverPath[i] = 0;
    if (!SetupDiSetDeviceInstallParamsW(device_set, device, &params) ||
        !SetupDiBuildDriverInfoList(device_set, device, SPDIT_COMPATDRIVER))
        return GetLastError();

    if (!SetupDiEnumDriverInfoW(device_set, device, SPDIT_COMPATDRIVER, 0, &driver)) {
        status = GetLastError();
    } else {
        SP_DRVINFO_DATA_W extra;
        extra.cbSize = sizeof(extra);
        if (SetupDiEnumDriverInfoW(device_set, device, SPDIT_COMPATDRIVER, 1, &extra)) {
            status = ERROR_DUP_NAME;
        } else {
            status = GetLastError();
            if (status == ERROR_NO_MORE_ITEMS) {
                if (SetupDiSetSelectedDriverW(device_set, device, &driver))
                    status = wf_windows_assess_selected_driver(device_set, device, service, candidate, -1, plan);
                else
                    status = GetLastError();
            }
        }
    }
    if (status && !SetupDiDestroyDriverInfoList(device_set, device, SPDIT_COMPATDRIVER))
        return GetLastError();
    return status;
}
