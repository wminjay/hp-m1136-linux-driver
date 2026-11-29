/* SPDX-License-Identifier: GPL-2.0-or-later */
#define WIN32_LEAN_AND_MEAN
#include <Windows.h>
#include <SetupAPI.h>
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
