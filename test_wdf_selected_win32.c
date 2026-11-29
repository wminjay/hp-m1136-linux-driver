/* SPDX-License-Identifier: GPL-2.0-or-later */
#define WIN32_LEAN_AND_MEAN
#include <Windows.h>
#include <SetupAPI.h>
#include "wdf_preinstall.h"

uint32_t check_selected_driver(const uint16_t *path, const uint16_t *service, struct wf_version target)
{
    static const GUID usb_class = {0x36fc9e60, 0xc465, 0x11cf, {0x80, 0x56, 0x44, 0x45, 0x53, 0x54, 0x00, 0x00}};
    HDEVINFO set = SetupDiCreateDeviceInfoList(&usb_class, NULL);
    if (set == INVALID_HANDLE_VALUE)
        return GetLastError();

    struct wf_preinstall_plan plan = {WF_INSTALL_UNDETERMINED, WF_REBOOT_UNDETERMINED};
    DWORD status = wf_windows_assess_selected_driver(set, NULL, service, &target, -1, &plan);
    if (status != ERROR_NO_DRIVER_SELECTED) {
        if (!status)
            status = ERROR_INVALID_DATA;
        goto done;
    }
    SP_DEVINSTALL_PARAMS_W params;
    params.cbSize = sizeof(params);
    if (!SetupDiGetDeviceInstallParamsW(set, NULL, &params)) {
        status = GetLastError();
        goto done;
    }
    params.Flags = DI_ENUMSINGLEINF;
    params.FlagsEx = DI_FLAGSEX_ALLOWEXCLUDEDDRVS;
    unsigned i = 0;
    while (i + 1 < MAX_PATH && path[i]) {
        params.DriverPath[i] = path[i];
        i++;
    }
    if (path[i]) {
        status = ERROR_INSUFFICIENT_BUFFER;
        goto done;
    }
    params.DriverPath[i] = 0;

    SP_DRVINFO_DATA_W driver;
    driver.cbSize = sizeof(driver);
    if (!SetupDiSetDeviceInstallParamsW(set, NULL, &params) ||
        !SetupDiBuildDriverInfoList(set, NULL, SPDIT_CLASSDRIVER) ||
        !SetupDiEnumDriverInfoW(set, NULL, SPDIT_CLASSDRIVER, 0, &driver) ||
        !SetupDiSetSelectedDriverW(set, NULL, &driver)) {
        status = GetLastError();
        goto done;
    }
    struct wf_version older = target;
    older.minor--;
    status = wf_windows_assess_selected_driver(set, NULL, service, &older, -1, &plan);
    if (status != ERROR_REVISION_MISMATCH || plan.install != WF_INSTALL_UNDETERMINED ||
        plan.reboot != WF_REBOOT_UNDETERMINED) {
        if (!status || status == ERROR_REVISION_MISMATCH)
            status = ERROR_INVALID_DATA;
        goto done;
    }
    status = wf_windows_assess_selected_driver(set, NULL, service, &target, -1, &plan);
    if (!status && (plan.install != WF_INSTALL_CURRENT || plan.reboot != WF_REBOOT_CLEAR))
        status = ERROR_INVALID_DATA;
done:
    if (!SetupDiDestroyDeviceInfoList(set) && !status)
        status = GetLastError();
    return status;
}
