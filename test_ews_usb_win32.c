/* SPDX-License-Identifier: GPL-2.0-or-later */
#define WIN32_LEAN_AND_MEAN
#include <Windows.h>
#include <Cfgmgr32.h>
#include <SetupAPI.h>
#include "status_ews.h"

#define EWS_GET_TIMEOUT 0x22600cUL
#define EWS_SET_TIMEOUT 0x22a008UL
#define EWS_DEVICE_DESCRIPTOR 0x226020UL
#define EWS_WAIT_INTERRUPT 0x226404UL
#define EWS_REGISTER_EVENT 0x226408UL

__declspec(dllimport) PWSTR *WINAPI CommandLineToArgvW(PCWSTR, int *);

static const GUID ews_guid = {0x4cf4b43d, 0x4834, 0x4595,
    {0x9d, 0x59, 0x9f, 0x1f, 0xeb, 0x68, 0xb4, 0xd1}};
static const WCHAR parent_id[] = L"USB\\VID_03F0&PID_042A\\M1136LAB0001";
static struct nse_exchange exchanges[2];

enum probe_mode { BULK, INTERRUPT, INTERRUPT_IDLE, DISCONNECT, WRITE_TIMEOUT_ZERO, READ_TIMEOUT };

struct interrupt_probe {
    HANDLE device;
    HANDLE notification;
    OVERLAPPED operation;
    BYTE payload[8];
    uint16_t sequence;
    BOOL pending;
};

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
    if (!ok)
        report("WriteFile error ", GetLastError());
    *written = count;
    return ok != FALSE;
}

static int receive_bulk(void *handle, void *bytes, uint32_t size, uint32_t *read)
{
    DWORD count = 0;
    BOOL ok = ReadFile(handle, bytes, size, &count, NULL);
    if (!ok)
        report("ReadFile error ", GetLastError());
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

static DWORD arm_interrupt(struct interrupt_probe *probe)
{
    HANDLE completion = probe->operation.hEvent;
    if (!ResetEvent(completion))
        return GetLastError();
    OVERLAPPED next = {0};
    next.hEvent = completion;
    probe->operation = next;
    if (DeviceIoControl(probe->device, EWS_WAIT_INTERRUPT, NULL, 0, probe->payload,
                        sizeof(probe->payload), NULL, &probe->operation))
        return ERROR_INVALID_STATE;
    DWORD status = GetLastError();
    if (status != ERROR_IO_PENDING)
        return status;
    probe->pending = TRUE;
    return ERROR_SUCCESS;
}

static DWORD interrupt_completion(struct interrupt_probe *probe, DWORD *bytes, DWORD timeout)
{
    BOOL ok = GetOverlappedResultEx(probe->device, &probe->operation, bytes, timeout, FALSE);
    DWORD status = ok ? ERROR_SUCCESS : GetLastError();
    if (status != WAIT_TIMEOUT && status != ERROR_IO_INCOMPLETE)
        probe->pending = FALSE;
    return status;
}

static DWORD cancel_interrupt(struct interrupt_probe *probe)
{
    if (!CancelIoEx(probe->device, &probe->operation)) {
        DWORD status = GetLastError();
        if (status != ERROR_NOT_FOUND)
            return status;
    }
    DWORD bytes = 0;
    return interrupt_completion(probe, &bytes, 5000);
}

static DWORD register_notification(HANDLE handle, struct interrupt_probe *probe)
{
    DWORD bytes = 0;
    if (!DeviceIoControl(handle, EWS_REGISTER_EVENT, &probe->notification,
                         sizeof(probe->notification), NULL, 0, &bytes, NULL))
        return GetLastError();
    return bytes == 0 ? ERROR_SUCCESS : ERROR_INVALID_DATA;
}

static DWORD expect_event(HANDLE event, DWORD wait, DWORD expected)
{
    DWORD result = WaitForSingleObject(event, wait);
    if (result == WAIT_FAILED)
        return GetLastError();
    return result == expected ? ERROR_SUCCESS : ERROR_INVALID_STATE;
}

static DWORD verify_interrupt(struct interrupt_probe *probe, unsigned round)
{
    DWORD bytes = 0;
    DWORD status = interrupt_completion(probe, &bytes, 5000);
    if (status)
        return status;
    const BYTE *payload = probe->payload;
    uint16_t sequence = (uint16_t)(payload[6] | (payload[7] << 8));
    if (bytes != sizeof(probe->payload) || payload[0] != 'E' || payload[1] != 'W' ||
        payload[2] != 'S' || payload[3] != 'L' || payload[4] != 'A' ||
        payload[5] != 'B' || (round != 0 && sequence != (uint16_t)(probe->sequence + 1)))
        return ERROR_INVALID_DATA;
    probe->sequence = sequence;
    report("Interrupt payload bytes ", bytes);
    report("Interrupt sequence ", sequence);
    DWORD event = WaitForSingleObject(probe->notification, round == 0 ? 5000 : 500);
    report("Notification event wait result ", event);
    if (event == WAIT_FAILED)
        return GetLastError();
    if (event != (round == 0 ? WAIT_OBJECT_0 : WAIT_TIMEOUT))
        return ERROR_INVALID_STATE;
    return ResetEvent(probe->notification) ? ERROR_SUCCESS : GetLastError();
}

static DWORD exercise_read_timeout(HANDLE handle, DWORD read_ms)
{
    BYTE request[NSE_REQUEST_LIMIT], reply[512];
    uint32_t request_bytes;
    if (!nse_request(NSE_SERIAL, request, sizeof(request), &request_bytes))
        return ERROR_INVALID_DATA;
    DWORD written = 0;
    if (!WriteFile(handle, request, request_bytes, &written, NULL))
        return GetLastError();
    if (written != request_bytes)
        return ERROR_WRITE_FAULT;
    DWORD received = 0;
    ULONGLONG start = GetTickCount64();
    BOOL ok = ReadFile(handle, reply, sizeof(reply), &received, NULL);
    DWORD status = ok ? ERROR_SUCCESS : GetLastError();
    ULONGLONG elapsed = GetTickCount64() - start;
    report("Held read completion ", status);
    report("Held read transferred bytes ", received);
    report("Held read elapsed ms ", elapsed > MAXDWORD ? MAXDWORD : (DWORD)elapsed);
    if (status != ERROR_SEM_TIMEOUT)
        return status ? status : ERROR_INVALID_STATE;
    if (received || elapsed < read_ms - 100 || elapsed > read_ms + 4000)
        return ERROR_INVALID_DATA;
    return ERROR_SUCCESS;
}

static DWORD exercise(HANDLE handle, struct interrupt_probe *interrupt, enum probe_mode mode)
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

    if (interrupt) {
        DWORD status = arm_interrupt(interrupt);
        if (status)
            return status;
        status = cancel_interrupt(interrupt);
        report("Canceled interrupt completion ", status);
        if (status != ERROR_OPERATION_ABORTED)
            return status ? status : ERROR_INVALID_STATE;
    }

    DWORD original[3];
    for (DWORD i = 0; i < 3; ++i) {
        DWORD status = read_timeout(handle, i, &original[i]);
        if (status)
            return status;
    }
    const DWORD desired[] = {mode == READ_TIMEOUT ? 1000 : 3000,
                             mode == WRITE_TIMEOUT_ZERO ? 0 : 3000, 3000};
    DWORD status = set_timeout(handle, 3, 3000);
    for (DWORD i = 0; i < 3 && !status; ++i) {
        if (desired[i] != 3000)
            status = set_timeout(handle, i, desired[i]);
        DWORD actual;
        if (!status)
            status = read_timeout(handle, i, &actual);
        if (!status && actual != desired[i])
            status = ERROR_INVALID_DATA;
    }
    report("Timeout set and readback ", status);
    if (!status && mode == READ_TIMEOUT)
        status = exercise_read_timeout(handle, desired[0]);

    struct nse_transport transport = {handle, send_bulk, receive_bulk};
    for (unsigned i = 0; i < sizeof(exchanges) / sizeof(*exchanges) && !status; ++i) {
        if (interrupt) {
            status = arm_interrupt(interrupt);
            if (status)
                break;
            if (i == 0) {
                status = register_notification(handle, interrupt);
                if (status)
                    break;
            }
        }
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
        if (!status && interrupt)
            status = verify_interrupt(interrupt, i);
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

static DWORD exercise_disconnect(HANDLE handle, struct interrupt_probe *probe, WCHAR path[1024])
{
    DWORD status = arm_interrupt(probe);
    if (!status)
        status = register_notification(handle, probe);
    if (!status)
        status = expect_event(probe->operation.hEvent, 0, WAIT_TIMEOUT);
    if (!status)
        status = expect_event(probe->notification, 0, WAIT_TIMEOUT);
    if (status)
        return status;
    report("Interrupt pending. Disconnect virtual USB now. Status ", ERROR_SUCCESS);

    DWORD bytes = 0;
    status = interrupt_completion(probe, &bytes, 45000);
    report("Disconnect interrupt completion ", status);
    switch (status) {
    case ERROR_NOT_READY:
    case ERROR_DEVICE_NOT_CONNECTED:
    case ERROR_OPERATION_ABORTED:
    case ERROR_CRC:
    case ERROR_GEN_FAILURE:
        break;
    default:
        return status ? status : ERROR_INVALID_STATE;
    }

    status = expect_event(probe->notification, 5000, WAIT_OBJECT_0);
    report("Disconnect notification status ", status);
    if (status)
        return status;

    for (unsigned attempt = 0; attempt < 100; ++attempt) {
        status = fixture_interface(path);
        if (status)
            break;
        Sleep(50);
    }
    report("Interface lookup after disconnect ", status);
    if (status != ERROR_NO_MORE_ITEMS)
        return status ? status : ERROR_INVALID_STATE;

    BYTE descriptor[18];
    if (DeviceIoControl(handle, EWS_DEVICE_DESCRIPTOR, NULL, 0,
                        descriptor, sizeof(descriptor), &bytes, NULL))
        return ERROR_INVALID_STATE;
    report("Descriptor error on old handle ", GetLastError());
    return ERROR_SUCCESS;
}

static DWORD exercise_interrupt_idle(HANDLE handle, struct interrupt_probe *probe)
{
    DWORD original;
    DWORD status = read_timeout(handle, 2, &original);
    if (status)
        return status;

    const DWORD settings[] = {40, 120};
    for (unsigned i = 0; i < sizeof(settings) / sizeof(*settings) && !status; ++i) {
        DWORD actual = 0;
        status = set_timeout(handle, 2, settings[i]);
        if (!status)
            status = read_timeout(handle, 2, &actual);
        if (!status && actual != settings[i])
            status = ERROR_INVALID_DATA;
        if (!status)
            status = arm_interrupt(probe);
        if (status)
            break;

        DWORD bytes = 0;
        DWORD wait = interrupt_completion(probe, &bytes, 800);
        report("Interrupt selector 2 readback ms ", actual);
        report("Caller wait at 800 ms ", wait);
        if (wait != WAIT_TIMEOUT) {
            status = wait ? wait : ERROR_INVALID_STATE;
            break;
        }
        DWORD completion = cancel_interrupt(probe);
        report("Interrupt cancellation completion ", completion);
        if (completion != ERROR_OPERATION_ABORTED)
            status = completion ? completion : ERROR_INVALID_STATE;
    }

    DWORD cleanup = set_timeout(handle, 2, original);
    DWORD actual = 0;
    if (!cleanup)
        cleanup = read_timeout(handle, 2, &actual);
    if (!cleanup && actual != original)
        cleanup = ERROR_INVALID_DATA;
    report("Selector 2 restoration ", cleanup);
    return status ? status : cleanup;
}

static DWORD run(enum probe_mode mode)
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
    if (mode == INTERRUPT || mode == INTERRUPT_IDLE || mode == DISCONNECT) {
        // The request storage remains live through process exit if cleanup
        // cannot confirm completion in the isolated WinPE guest.
        static struct interrupt_probe probe;
        probe.device = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                                  NULL, OPEN_EXISTING, FILE_FLAG_OVERLAPPED, NULL);
        if (probe.device == INVALID_HANDLE_VALUE) {
            status = GetLastError();
        } else {
            probe.operation.hEvent = CreateEventW(NULL, TRUE, FALSE, NULL);
            probe.notification = CreateEventW(NULL, TRUE, FALSE, NULL);
            if (!probe.operation.hEvent || !probe.notification)
                status = ERROR_NOT_ENOUGH_MEMORY;
            else if (mode == INTERRUPT)
                status = exercise(handle, &probe, mode);
            else if (mode == INTERRUPT_IDLE)
                status = exercise_interrupt_idle(handle, &probe);
            else
                status = exercise_disconnect(handle, &probe, path);
            if (probe.pending) {
                DWORD cleanup = cancel_interrupt(&probe);
                report("Interrupt cleanup completion ", cleanup);
                if (!status)
                    status = ERROR_INVALID_STATE;
            }
            if (!CloseHandle(probe.device) && !status)
                status = GetLastError();
            if (!probe.pending && probe.operation.hEvent)
                CloseHandle(probe.operation.hEvent);
            if (probe.notification)
                CloseHandle(probe.notification);
        }
    } else {
        status = exercise(handle, NULL, mode);
    }
    if (!CloseHandle(handle) && !status)
        status = GetLastError();
    return status;
}

void ewsUsbMain(void)
{
    int argc;
    PWSTR *argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    DWORD status = ERROR_INVALID_PARAMETER;
    if (argv) {
        if (argc == 1)
            status = run(BULK);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--interrupt", -1, FALSE) == CSTR_EQUAL)
            status = run(INTERRUPT);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--interrupt-idle", -1, FALSE) == CSTR_EQUAL)
            status = run(INTERRUPT_IDLE);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--disconnect", -1, FALSE) == CSTR_EQUAL)
            status = run(DISCONNECT);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--write-timeout-zero", -1, FALSE) == CSTR_EQUAL)
            status = run(WRITE_TIMEOUT_ZERO);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--read-timeout", -1, FALSE) == CSTR_EQUAL)
            status = run(READ_TIMEOUT);
        LocalFree(argv);
    }
    report("EWS USB probe status ", status);
    ExitProcess(status ? 1 : 0);
}
