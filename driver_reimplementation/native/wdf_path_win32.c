/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wdf_path.h"

__declspec(dllimport) uint32_t __stdcall GetWindowsDirectoryW(uint16_t *output, uint32_t capacity);
__declspec(dllimport) uint32_t __stdcall GetLastError(void);

static uint32_t windows_directory(uint16_t *output, uint32_t capacity, uint32_t *last_error)
{
    uint32_t count = GetWindowsDirectoryW(output, capacity);
    if (!count)
        *last_error = GetLastError();
    return count;
}

uint32_t wf_windows_driver_path(uint32_t major, uint32_t minor, uint16_t *output, uint32_t capacity)
{
    return wf_driver_path(major, minor, output, capacity, windows_directory);
}
