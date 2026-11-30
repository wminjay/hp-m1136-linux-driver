/* SPDX-License-Identifier: GPL-2.0-or-later */
#define WIN32_LEAN_AND_MEAN
#include <Windows.h>
#include <Cfgmgr32.h>
#include <SetupAPI.h>
#include "status_ews.h"

#define EWS_GET_TIMEOUT 0x22600cUL
#define EWS_SET_TIMEOUT 0x22a008UL
#define EWS_DEVICE_DESCRIPTOR 0x226020UL

static const GUID ews_guid = {0x4cf4b43d, 0x4834, 0x4595,
    {0x9d, 0x59, 0x9f, 0x1f, 0xeb, 0x68, 0xb4, 0xd1}};
static const WCHAR parent_id[] = L"USB\\VID_03F0&PID_042A\\M1136LAB0001";
static struct nse_exchange exchanges[2];

static void report(const char *label, DWORD value)
{
    char line[80], digits[10];
    unsigned used = 0, count = 0;
    while (*label)
        line[used++] = *label++;
    do {
        digits[count++] = (char)('0' + value % 10);
        value /= 10;
    } while (value);
    while (count)
        line[used++] = digits[--count];
    line[used++] = '\r';
    line[used++] = '\n';
    DWORD ignored;
    WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), line, used, &ignored, NULL);
}

static DWORD fixture_interface(WCHAR path[1024])
{
    HDEVINFO list = SetupDiGetClassDevsW(&ews_guid, NULL, NULL, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE);
    if (list == INVALID_HANDLE_VALUE)
        return GetLastError();

    SP_DEVICE_INTERFACE_DATA data;
    data.cbSize = sizeof(data);
    SP_DEVINFO_DATA device;
    device.cbSize = sizeof(device);
    union {
        SP_DEVICE_INTERFACE_DETAIL_DATA_W info;
        WCHAR storage[1030];
    } detail;
    detail.info.cbSize = sizeof(detail.info);
    DWORD status;
    if (!SetupDiEnumDeviceInterfaces(list, NULL, &ews_guid, 0, &data) ||
        !SetupDiGetDeviceInterfaceDetailW(list, &data, &detail.info, sizeof(detail), NULL, &device)) {
        status = GetLastError();
    } else if (SetupDiEnumDeviceInterfaces(list, NULL, &ews_guid, 1, &data)) {
        status = ERROR_ALREADY_EXISTS;
    } else {
        status = GetLastError();
        if (status == ERROR_NO_MORE_ITEMS) {
            DEVINST parent;
            WCHAR id[MAX_DEVICE_ID_LEN];
            status = ERROR_NOT_SUPPORTED;
            if (CM_Get_Parent(&parent, device.DevInst, 0) == CR_SUCCESS &&
                CM_Get_Device_IDW(parent, id, MAX_DEVICE_ID_LEN, 0) == CR_SUCCESS &&
                CompareStringOrdinal(id, -1, parent_id, -1, TRUE) == CSTR_EQUAL) {
                const WCHAR *name = detail.storage +
                    offsetof(SP_DEVICE_INTERFACE_DETAIL_DATA_W, DevicePath) / sizeof(WCHAR);
                unsigned i = 0;
                while (i < 1024 && (path[i] = name[i]) != 0)
                    ++i;
                status = i && i < 1024 ? ERROR_SUCCESS : ERROR_INVALID_DATA;
            }
        }
    }
    if (!SetupDiDestroyDeviceInfoList(list) && !status)
        status = GetLastError();
    return status;
}

static int send_bulk(void *handle, const void *bytes, uint32_t size, uint32_t *written)
{
    DWORD count = 0;
    BOOL ok = WriteFile(handle, bytes, size, &count, NULL);
    *written = count;
    return ok != FALSE;
}

static int receive_bulk(void *handle, void *bytes, uint32_t size, uint32_t *read)
{
    DWORD count = 0;
    BOOL ok = ReadFile(handle, bytes, size, &count, NULL);
    *read = count;
    return ok != FALSE;
}

static DWORD read_timeout(HANDLE handle, DWORD selector, DWORD *value)
{
    DWORD count = 0;
    if (!DeviceIoControl(handle, EWS_GET_TIMEOUT, &selector, sizeof(selector),
                         value, sizeof(*value), &count, NULL))
        return GetLastError();
    return count == sizeof(*value) ? ERROR_SUCCESS : ERROR_INVALID_DATA;
}

static DWORD set_timeout(HANDLE handle, DWORD selector, DWORD timeout)
{
    DWORD arguments[] = {selector, timeout};
    DWORD count = 0;
    if (!DeviceIoControl(handle, EWS_SET_TIMEOUT, arguments, sizeof(arguments),
                         NULL, 0, &count, NULL))
        return GetLastError();
    return count == 0 ? ERROR_SUCCESS : ERROR_INVALID_DATA;
}

static DWORD exercise(HANDLE handle)
{
    BYTE descriptor[18];
    DWORD bytes;
    if (!DeviceIoControl(handle, EWS_DEVICE_DESCRIPTOR, NULL, 0,
                         descriptor, sizeof(descriptor), &bytes, NULL))
        return GetLastError();
    if (bytes != sizeof(descriptor) || descriptor[0] != 18 || descriptor[1] != 1 ||
        descriptor[8] != 0xf0 || descriptor[9] != 0x03 ||
        descriptor[10] != 0x2a || descriptor[11] != 0x04)
        return ERROR_INVALID_DATA;
    report("Device descriptor bytes ", bytes);

    DWORD original[3];
    for (DWORD i = 0; i < 3; ++i) {
        DWORD status = read_timeout(handle, i, &original[i]);
        if (status)
            return status;
    }
    DWORD status = set_timeout(handle, 3, 3000);
    for (DWORD i = 0; i < 3 && !status; ++i) {
        DWORD actual;
        status = read_timeout(handle, i, &actual);
        if (!status && actual != 3000)
            status = ERROR_INVALID_DATA;
    }
    report("Timeout set and readback ", status);

    struct nse_transport transport = {handle, send_bulk, receive_bulk};
    for (unsigned i = 0; i < sizeof(exchanges) / sizeof(*exchanges) && !status; ++i) {
        struct nse_exchange *exchange = &exchanges[i];
        if (!nse_run(exchange, &transport, NSE_SERIAL))
            status = exchange->error ? exchange->error : ERROR_INVALID_DATA;
        report("Bulk bytes written ", exchange->written);
        report("Bulk bytes received ", exchange->read_bytes);
        report("HTTP status ", exchange->response.status);
        uint32_t value, present;
        if (!status && (!nse_serial(&exchange->response, &value, &present) ||
                        !present || value != 11360001))
            status = ERROR_INVALID_DATA;
        if (!status)
            report("Synthetic consumable serial ", value);
    }

    DWORD restored = ERROR_SUCCESS;
    for (DWORD i = 0; i < 3; ++i) {
        DWORD result = set_timeout(handle, i, original[i]);
        DWORD actual;
        if (!result)
            result = read_timeout(handle, i, &actual);
        if (!result && actual != original[i])
            result = ERROR_INVALID_DATA;
        if (!restored)
            restored = result;
    }
    report("Timeout restoration ", restored);
    return status ? status : restored;
}

static DWORD run(void)
{
    HKEY key;
    DWORD status = RegOpenKeyExW(HKEY_LOCAL_MACHINE, L"SYSTEM\\CurrentControlSet\\Control\\MiniNT",
                                 0, KEY_QUERY_VALUE, &key);
    if (status)
        return status;
    RegCloseKey(key);

    static WCHAR path[1024];
    status = fixture_interface(path);
    report("Unique fixture interface ", status);
    if (status)
        return status;
    HANDLE handle = CreateFileW(path, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ,
                                NULL, OPEN_EXISTING, 0, NULL);
    if (handle == INVALID_HANDLE_VALUE)
        return GetLastError();
    status = exercise(handle);
    if (!CloseHandle(handle) && !status)
        status = GetLastError();
    return status;
}

void ewsUsbMain(void)
{
    DWORD status = run();
    report("EWS USB probe status ", status);
    ExitProcess(status ? 1 : 0);
}
