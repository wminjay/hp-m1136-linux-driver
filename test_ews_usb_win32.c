/* SPDX-License-Identifier: GPL-2.0-or-later */
#define WIN32_LEAN_AND_MEAN
#include <Windows.h>
#include <Cfgmgr32.h>
#include <SetupAPI.h>
#include <winioctl.h>
#include <initguid.h>
#include <usbprint.h>
#include "language_monitor_stream.h"
#include "print_job.h"
#include "scanner_capture_port_win32.h"
#include "scanner_usb_win32.h"
#include "status_ews.h"

#define EWS_GET_TIMEOUT 0x22600cUL
#define EWS_SET_TIMEOUT 0x22a008UL
#define EWS_RESET_PORT 0x22a014UL
#define EWS_CONFIGURATION 0x226018UL
#define EWS_RESET_PIPE 0x22a01cUL
#define EWS_DEVICE_DESCRIPTOR 0x226020UL
#define EWS_STRING 0x226024UL
#define EWS_ABORT_PIPE 0x22a028UL
#define EWS_WAIT_INTERRUPT 0x226404UL
#define EWS_REGISTER_EVENT 0x226408UL

__declspec(dllimport) PWSTR *WINAPI CommandLineToArgvW(PCWSTR, int *);

static const GUID ews_guid = {0x4cf4b43d, 0x4834, 0x4595,
    {0x9d, 0x59, 0x9f, 0x1f, 0xeb, 0x68, 0xb4, 0xd1}};
static const GUID scanner_guid = {0x6bdd1fc6, 0x810f, 0x11d0,
    {0xbe, 0xc7, 0x08, 0x00, 0x2b, 0xe2, 0x09, 0x2f}};
static const WCHAR *const parent_ids[] = {
    L"USB\\VID_03F0&PID_042A\\M1136LAB0001",
    L"USB\\VID_03F0&PID_042A\\M1136LAB0002",
};
static struct nse_exchange exchanges[2];

enum probe_mode {
    BULK, INTERRUPT, INTERRUPT_IDLE, DISCONNECT, WRITE_TIMEOUT_ZERO, READ_TIMEOUT,
    DESCRIPTORS, DESCRIPTORS_REFERENCE, PIPE_MAINTENANCE, PORT_RESET, PRINTER_CLASS,
    QUEUE_TOPOLOGY, TWO_QUEUE_TOPOLOGY, SCAN_SETTINGS_QUERY, SCAN_PAGE, SCAN_CANCEL,
    SCAN_CANCEL_IMAGE, WIA_SCAN, WIA_OWNER, WIA_COMPETE, WIA_RELEASE, PRINT_JOB, MONITOR_PRINT, MONITOR_PRINT_FAILURE
};

uint32_t exercise_queue_topology(const uint16_t *, const uint16_t *,
                                 void (*)(const char *, uint32_t));
uint32_t exercise_wia_usb(const uint16_t *,void (*)(const char *,uint32_t),int);
uint32_t exercise_wia_contention(const uint16_t *,void (*)(const char *,uint32_t),int);

struct async_probe {
    HANDLE device;
    HANDLE notification;
    OVERLAPPED operation;
    BYTE payload[8];
    uint16_t sequence;
    BOOL pending;
};

static void report(const char *label, uint32_t value)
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

static DWORD find_fixture_interfaces(WCHAR *const paths[], unsigned count, const GUID *guid,
                                     unsigned parent_depth)
{
    HDEVINFO list = SetupDiGetClassDevsW(guid, NULL, NULL, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE);
    if (list == INVALID_HANDLE_VALUE)
        return GetLastError();

    DWORD status = ERROR_SUCCESS;
    unsigned found = 0;
    for (unsigned index = 0; index <= count; ++index) {
        SP_DEVICE_INTERFACE_DATA data;
        data.cbSize = sizeof(data);
        if (!SetupDiEnumDeviceInterfaces(list, NULL, guid, index, &data)) {
            status = GetLastError();
            if (status == ERROR_NO_MORE_ITEMS && index == count)
                status = ERROR_SUCCESS;
            break;
        }
        if (index == count) {
            status = ERROR_ALREADY_EXISTS;
            break;
        }
        SP_DEVINFO_DATA device;
        device.cbSize = sizeof(device);
        union {
            SP_DEVICE_INTERFACE_DETAIL_DATA_W info;
            WCHAR storage[1030];
        } detail;
        detail.info.cbSize = sizeof(detail.info);
        if (!SetupDiGetDeviceInterfaceDetailW(list, &data, &detail.info, sizeof(detail), NULL, &device)) {
            status = GetLastError();
            break;
        }
        // USBPRINT can publish its interface from the printer child PDO.
        DEVINST parent = device.DevInst;
        unsigned target = count;
        for (unsigned depth = 0; depth < parent_depth && target == count; ++depth) {
            WCHAR id[MAX_DEVICE_ID_LEN];
            if (CM_Get_Parent(&parent, parent, 0) != CR_SUCCESS ||
                CM_Get_Device_IDW(parent, id, MAX_DEVICE_ID_LEN, 0) != CR_SUCCESS)
                break;
            for (unsigned i = 0; i < count; ++i)
                if (CompareStringOrdinal(id, -1, parent_ids[i], -1, TRUE) == CSTR_EQUAL)
                    target = i;
        }
        if (target == count || (found & (1u << target))) {
            status = ERROR_NOT_SUPPORTED;
            break;
        }
        const WCHAR *name = detail.storage +
            offsetof(SP_DEVICE_INTERFACE_DETAIL_DATA_W, DevicePath) / sizeof(WCHAR);
        unsigned i = 0;
        while (i < 1024 && (paths[target][i] = name[i]) != 0)
            ++i;
        if (!i || i == 1024) {
            status = ERROR_INVALID_DATA;
            break;
        }
        found |= 1u << target;
    }
    if (!SetupDiDestroyDeviceInfoList(list) && !status)
        status = GetLastError();
    return status;
}

static DWORD fixture_interface(WCHAR path[1024])
{
    return find_fixture_interfaces(&path, 1, &ews_guid, 1);
}

static DWORD scan_completed(struct sw_context *scanner, struct sw_result *result)
{
    if (result->code == SW_PENDING && sw_poll(scanner, 5000, result) == SW_PENDING) {
        sw_cancel(scanner, result);
        sw_poll(scanner, 5000, result);
    }
    report("USBSCAN operation ", result->kind);
    report("USBSCAN Win32 error ", result->error);
    report("USBSCAN bytes transferred ", result->actual);
    if (result->code != SW_OK)
        return result->error ? result->error : ERROR_IO_DEVICE;
    return result->actual_known ? ERROR_SUCCESS : ERROR_INVALID_DATA;
}

static DWORD scan_query(struct sw_context *scanner)
{
    static const BYTE request[32] = {0x41, 0x53, 0x50, 0x01, 0, 0, 0, 6};
    static const BYTE expected[132] = {
        0x41, 0x53, 0x50, 0x01, 0, 0, 0, 6, [23] = 100,
        [35] = 24, [39] = 6, [43] = 6, [46] = 2, [47] = 88,
        [95] = 2, [122] = 4, [123] = 145, [126] = 3, [127] = 82, [131] = 1,
    };
    struct sw_result result;
    sw_start(scanner, SW_WRITE, request, sizeof(request), &result);
    DWORD status = scan_completed(scanner, &result);
    if (status)
        return status;
    if (result.actual != sizeof(request) || sw_acknowledge(scanner) != SW_OK)
        return ERROR_INVALID_DATA;
    BYTE response[512];
    uint32_t copied;
    sw_start(scanner, SW_READ, NULL, sizeof(response), &result);
    status = scan_completed(scanner, &result);
    if (status)
        return status;
    if (sw_copy_read(scanner, response, sizeof(response), &copied) != SW_OK ||
        sw_acknowledge(scanner) != SW_OK || copied != sizeof(expected))
        return ERROR_INVALID_DATA;
    for (unsigned i = 0; i < sizeof(expected); ++i)
        if (response[i] != expected[i])
            return ERROR_INVALID_DATA;
    return ERROR_SUCCESS;
}

static DWORD find_scan_fixture(WCHAR *fixture_path, struct sw_path *selected)
{
    DWORD status = find_fixture_interfaces(&fixture_path, 1, &scanner_guid, 1);
    report("Unique scanner fixture interface ", status);
    if (status)
        return status;
    struct sw_result result;
    if (sw_find_path(0, selected, &result) != SW_OK) {
        report("USBSCAN discovery result ", result.code);
        return result.error ? result.error : ERROR_NOT_FOUND;
    }
    return CompareStringOrdinal(selected->text, -1, fixture_path, -1, TRUE) == CSTR_EQUAL
        ? ERROR_SUCCESS : ERROR_NOT_SUPPORTED;
}

static DWORD exercise_scan_settings(WCHAR *fixture_path)
{
    static struct sw_path selected;
    DWORD status = find_scan_fixture(fixture_path, &selected);
    if (status)
        return status;
    static struct sw_context *scanner;
    struct sw_result result;
    if (sw_open(&selected, &scanner, &result) != SW_OK)
        return result.error ? result.error : ERROR_OPEN_FAILED;
    sw_set_timeouts(scanner, 3, 3, 3, &result);
    status = scan_completed(scanner, &result);
    if (!status && sw_acknowledge(scanner) != SW_OK)
        status = ERROR_INVALID_DATA;
    for (unsigned i = 0; i < 2 && !status; ++i)
        status = scan_query(scanner);
    int closed = sw_close(&scanner, &result);
    report("USBSCAN close result ", closed);
    return status ? status : closed == SW_OK ? ERROR_SUCCESS : ERROR_IO_DEVICE;
}

struct scan_cancel_point {
    uint32_t minimum_rows, rows, pixels;
    BOOL requested;
};

static int cancel_scan(void *context, const struct cp_progress *progress)
{
    struct scan_cancel_point *point = context;
    if (!progress->scan_active || progress->rows < point->minimum_rows)
        return 0;
    point->rows = progress->rows;
    point->pixels = progress->pixel_bytes;
    point->requested = TRUE;
    return 1;
}

static DWORD exercise_scan_page(WCHAR *fixture_path, enum probe_mode mode)
{
    static struct sw_path selected;
    DWORD status = find_scan_fixture(fixture_path, &selected);
    if (status)
        return status;
    HANDLE file = CreateFileW(selected.text, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ,
                              NULL, OPEN_EXISTING, FILE_FLAG_OVERLAPPED, NULL);
    if (file == INVALID_HANDLE_VALUE)
        return GetLastError();
    HANDLE event = CreateEventW(NULL, TRUE, FALSE, NULL);
    if (!event) {
        status = GetLastError();
        CloseHandle(file);
        return status;
    }
    static struct cp_state *owner;
    const struct cp_request request = {
        .file = file, .event = event,
        .config = {.dpi = 150, .layout = AC_BRG8, .bottom = 14, .right = 20,
                   .expected_width = 3, .expected_rows = 2, .command_ms = 5000,
                   .idle_ms = 5000, .total_ms = 20000},
        .frame_capacity = 512, .source_capacity = 64, .pixel_capacity = 64,
    };
    static const BYTE pixels[] = {
        10, 40, 70, 20, 50, 80, 30, 60, 90, 11, 41, 71, 21, 51, 81, 31, 61, 91,
    };
    for (unsigned i = 0; i < 2 && !status; ++i) {
        struct cp_page page = {0};
        struct cp_result result = {0};
        struct scan_cancel_point point = {.minimum_rows = mode == SCAN_CANCEL_IMAGE ? 1 : 0};
        BOOL cancel = mode != SCAN_PAGE && i == 0;
        int outcome = cp_acquire(&owner, &request, &page, &result,
                                 cancel ? cancel_scan : NULL, &point);
        report("USBSCAN page result ", outcome);
        report("USBSCAN engine error ", result.engine_error);
        report("USBSCAN native error ", result.native.error);
        report("USBSCAN device ownership ", result.ownership);
        report("USBSCAN possible active job ", result.job_possible);
        report("USBSCAN pending I/O ", result.pending_io);
        if (outcome == CP_UNKNOWN)
            return ERROR_IO_INCOMPLETE; // Keep borrowed handles and context until process exit.
        if (cancel) {
            report("USBSCAN cancel observed active job ", point.requested);
            report("USBSCAN rows decoded before cancel ", point.rows);
            report("USBSCAN RGB bytes decoded before cancel ", point.pixels);
            report("USBSCAN cancelled page bytes ", page.bytes);
            if (outcome != CP_CANCELLED || !point.requested || point.rows != point.minimum_rows ||
                point.pixels != 9 * point.minimum_rows || owner || page.data ||
                page.bytes || result.ownership || result.job_possible || result.pending_io)
                status = ERROR_INVALID_DATA;
            if (outcome != CP_OK)
                continue;
        }
        if (outcome != CP_OK) {
            status = ERROR_IO_DEVICE;
            break;
        }
        report("USBSCAN image width ", page.width);
        report("USBSCAN image height ", page.height);
        report("USBSCAN RGB bytes ", page.bytes);
        if (!page.data || page.bytes != sizeof(pixels) || page.width != 3 || page.height != 2 ||
            page.stride != 9 || page.dpi != 150 || page.layout != AC_BRG8)
            status = ERROR_INVALID_DATA;
        for (unsigned x = 0; x < sizeof(pixels) && !status; ++x)
            if (page.data[x] != pixels[x])
                status = ERROR_INVALID_DATA;
        if (result.ownership || result.job_possible || result.pending_io)
            status = ERROR_INVALID_DATA;
        int released = cp_release(&owner);
        report("USBSCAN page release ", released);
        if (released != CP_OK || owner)
            return ERROR_IO_INCOMPLETE;
    }
    if (!CloseHandle(event) && !status)
        status = GetLastError();
    if (!CloseHandle(file) && !status)
        status = GetLastError();
    return status;
}

static DWORD exercise_printer_class(HANDLE handle)
{
    static const char identity[] =
        "MFG:Hewlett-Packard;MDL:HP LaserJet Professional M1136 MFP;"
        "CMD:ZJS,HBS,PJL,ACL,HTTP;CLS:PRINTER;DES:HP LaserJet Professional M1136 MFP;";
    BYTE id[1024];
    DWORD size;
    if (!DeviceIoControl(handle, IOCTL_USBPRINT_GET_1284_ID, NULL, 0,
                         id, sizeof(id), &size, NULL))
        return GetLastError();
    report("USBPRINT ID bytes ", size);
    // Validate the payload and byte count. Usbprint.sys may rewrite the wire prefix.
    if (size != sizeof(identity) + 1 &&
        (size != sizeof(identity) + 2 || id[size - 1] != 0))
        return ERROR_INVALID_DATA;
    for (unsigned i = 0; i < sizeof(identity) - 1; ++i)
        if (id[i + 2] != (BYTE)identity[i])
            return ERROR_INVALID_DATA;
    // Windows 10 version 19041 reports one byte in the documented DWORD buffer.
    DWORD status = 0;
    if (!DeviceIoControl(handle, IOCTL_USBPRINT_GET_LPT_STATUS, NULL, 0,
                         &status, sizeof(status), &size, NULL))
        return GetLastError();
    report("USBPRINT port status bytes ", size);
    if (size != sizeof(BYTE) && size != sizeof(status))
        return ERROR_INVALID_DATA;
    report("USBPRINT port status ", status);
    return status == 0x18 ? ERROR_SUCCESS : ERROR_INVALID_DATA;
}

enum { PRINT_FIRST_WRITE = 257 };

struct monitor_print_port {
    HANDLE handle;
    unsigned calls;
};

static int LM_CALL monitor_print_write(void *opaque, const void *bytes, uint32_t size, uint32_t *done)
{
    struct monitor_print_port *port = opaque;
    if (port->calls++ == 0 && size > PRINT_FIRST_WRITE)
        size = PRINT_FIRST_WRITE;
    DWORD written = 0;
    BOOL ok = WriteFile(port->handle, bytes, size, &written, NULL);
    *done = written;
    return ok != FALSE;
}

static uint32_t monitor_error(void *context)
{
    (void)context;
    return GetLastError();
}

static void monitor_set_error(void *context, uint32_t error)
{
    (void)context;
    SetLastError(error);
}

static uint32_t monitor_tick(void *context)
{
    (void)context;
    return GetTickCount();
}

static int monitor_setting(void *context, struct lms_state *state, const char *name, uint32_t *value)
{
    (void)context;
    (void)state;
    (void)name;
    (void)value;
    return 0;
}

static void monitor_time(void *context, struct lms_time *time)
{
    (void)context;
    (void)time;
}

static DWORD exercise_monitor_print(HANDLE handle, const BYTE *job, uint32_t size, BOOL failure)
{
    static struct monitor_print_port port;
    static struct lm_state base;
    static struct lms_state stream;
    const struct lms_backend backend = {
        .error = monitor_error, .set_error = monitor_set_error, .tick = monitor_tick,
        .read_setting = monitor_setting, .local_time = monitor_time,
    };
    // Supply the admitted job state that ordinarily comes from StartDocPort.
    // The direct USBPRINT lower port leaves the encoded job framing intact.
    port.handle = handle;
    base.magic = LM_MAGIC;
    base.job = 1;
    base.port = &port;
    base.port_owned = base.printer_owned = 1;
    base.lower.write = monitor_print_write;
    base.backend.set_error = monitor_set_error;
    if (!lms_initialize(&stream, &base, &backend, 3, 0, 0))
        return ERROR_INVALID_STATE;

    uint32_t done = 0;
    int ok = lms_write(&stream, job, size, &done);
    report("LM confirmed job bytes ", done);
    report("LM lower writes ", port.calls);
    report("LM lower error ", stream.last_io_error);
    if (port.calls != 2 || stream.confirmed_user != done || stream.confirmed_control)
        return ERROR_INVALID_DATA;
    if (!failure)
        return ok && done == size && !stream.blocked && !base.blocked ? ERROR_SUCCESS : ERROR_WRITE_FAULT;
    if (ok || done != PRINT_FIRST_WRITE || !stream.last_io_error ||
        !stream.blocked || !stream.output_uncertain || !base.blocked || !base.output_uncertain)
        return ERROR_INVALID_DATA;
    done = size;
    ok = lms_write(&stream, job + PRINT_FIRST_WRITE, size - PRINT_FIRST_WRITE, &done);
    DWORD retry_error = GetLastError();
    report("LM retry error ", retry_error);
    return !ok && !done && port.calls == 2 && retry_error == ERROR_INVALID_STATE
        ? ERROR_SUCCESS : ERROR_INVALID_DATA;
}

static DWORD exercise_print_job(HANDLE handle, enum probe_mode mode)
{
    enum { WIDTH = 128, HEIGHT = 128, CAPACITY = 8192 };
    static BYTE raster[WIDTH / 8 * HEIGHT], scratch[2 * CAPACITY];
    __declspec(align(4096)) static BYTE job[CAPACITY];
    uint32_t pattern = 0x1136;
    for (unsigned i = 0; i < sizeof(raster); ++i) {
        pattern ^= pattern << 13;
        pattern ^= pattern >> 17;
        pattern ^= pattern << 5;
        raster[i] = (BYTE)pattern;
    }
    const struct pj_page page = {{raster, sizeof(raster), WIDTH, HEIGHT, 32, PJ_THREE_LINE},
                                 WIDTH, 600, 600, 9, 7, 0, 0};
    uint32_t used = 0;
    uint32_t result = pj_build_job(&page, 1, 1, job, sizeof(job), &used, scratch, sizeof(scratch));
    report("PRINT encoder status ", result);
    report("PRINT job bytes ", used);
    if (result != PJ_OK || used <= PRINT_FIRST_WRITE)
        return ERROR_INVALID_DATA;
    if (mode != PRINT_JOB)
        return exercise_monitor_print(handle, job, used, mode == MONITOR_PRINT_FAILURE);
    DWORD written = 0;
    if (!WriteFile(handle, job, PRINT_FIRST_WRITE, &written, NULL))
        return GetLastError();
    report("PRINT first write bytes ", written);
    if (written != PRINT_FIRST_WRITE)
        return ERROR_WRITE_FAULT;
    if (!WriteFile(handle, job + PRINT_FIRST_WRITE, used - PRINT_FIRST_WRITE, &written, NULL))
        return GetLastError();
    report("PRINT final write bytes ", written);
    return written == used - PRINT_FIRST_WRITE ? ERROR_SUCCESS : ERROR_WRITE_FAULT;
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

static DWORD arm_interrupt(struct async_probe *probe)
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

static DWORD async_completion(struct async_probe *probe, DWORD *bytes, DWORD timeout)
{
    BOOL ok = GetOverlappedResultEx(probe->device, &probe->operation, bytes, timeout, FALSE);
    DWORD status = ok ? ERROR_SUCCESS : GetLastError();
    if (status != WAIT_TIMEOUT && status != ERROR_IO_INCOMPLETE)
        probe->pending = FALSE;
    return status;
}

static DWORD cancel_async(struct async_probe *probe)
{
    if (!CancelIoEx(probe->device, &probe->operation)) {
        DWORD status = GetLastError();
        if (status != ERROR_NOT_FOUND)
            return status;
    }
    DWORD bytes = 0;
    return async_completion(probe, &bytes, 5000);
}

static DWORD register_notification(HANDLE handle, struct async_probe *probe)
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

static DWORD verify_interrupt(struct async_probe *probe, unsigned round)
{
    DWORD bytes = 0;
    DWORD status = async_completion(probe, &bytes, 5000);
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

static DWORD write_test_query(HANDLE handle)
{
    BYTE request[NSE_REQUEST_LIMIT];
    uint32_t request_bytes;
    if (!nse_request(NSE_SERIAL, request, sizeof(request), &request_bytes))
        return ERROR_INVALID_DATA;
    DWORD written = 0;
    if (!WriteFile(handle, request, request_bytes, &written, NULL))
        return GetLastError();
    return written == request_bytes ? ERROR_SUCCESS : ERROR_WRITE_FAULT;
}

static DWORD exercise_read_timeout(HANDLE handle, DWORD read_ms)
{
    BYTE reply[512];
    DWORD status = write_test_query(handle);
    if (status)
        return status;
    DWORD received = 0;
    ULONGLONG start = GetTickCount64();
    BOOL ok = ReadFile(handle, reply, sizeof(reply), &received, NULL);
    status = ok ? ERROR_SUCCESS : GetLastError();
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

static DWORD exercise_exchange(HANDLE handle, struct nse_exchange *exchange)
{
    struct nse_transport transport = {handle, send_bulk, receive_bulk};
    DWORD status = ERROR_SUCCESS;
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
    return status;
}

static DWORD exercise(HANDLE handle, struct async_probe *interrupt, enum probe_mode mode)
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
        status = cancel_async(interrupt);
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
        status = exercise_exchange(handle, &exchanges[i]);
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

static DWORD exercise_disconnect(HANDLE handle, struct async_probe *probe, WCHAR path[1024])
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
    status = async_completion(probe, &bytes, 45000);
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

static DWORD exercise_interrupt_idle(HANDLE handle, struct async_probe *probe)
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
        DWORD wait = async_completion(probe, &bytes, 800);
        report("Interrupt selector 2 readback ms ", actual);
        report("Caller wait at 800 ms ", wait);
        if (wait != WAIT_TIMEOUT) {
            status = wait ? wait : ERROR_INVALID_STATE;
            break;
        }
        DWORD completion = cancel_async(probe);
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

static void report_descriptor(const BYTE *data, DWORD size)
{
    static const char hex[] = "0123456789abcdef";
    for (DWORD offset = 0; offset < size;) {
        char line[50];
        unsigned chars = 0;
        for (unsigned column = 0; column < 16 && offset < size; ++column, ++offset) {
            line[chars++] = hex[data[offset] >> 4];
            line[chars++] = hex[data[offset] & 15];
            line[chars++] = ' ';
        }
        line[chars++] = '\r';
        line[chars++] = '\n';
        DWORD ignored;
        WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), line, chars, &ignored, NULL);
    }
}

static DWORD check_descriptor(HANDLE handle, DWORD code, BYTE *index,
                              const void *expected, DWORD size, BOOL check_capacity)
{
    BYTE result[128];
    DWORD bytes = 0;
    DWORD input_bytes = index ? 1 : 0;
    BOOL ok = DeviceIoControl(handle, code, index, input_bytes, result, sizeof(result), &bytes, NULL);
    if (!ok)
        return GetLastError();
    report("Descriptor bytes ", bytes);
    if (bytes > sizeof(result))
        return ERROR_INVALID_DATA;
    report_descriptor(result, bytes);
    DWORD status = bytes == size ? ERROR_SUCCESS : ERROR_INVALID_DATA;
    const BYTE *known = expected;
    for (DWORD i = 0; !status && i < size; ++i)
        if (known[i] != result[i])
            status = ERROR_INVALID_DATA;
    if (status || !check_capacity)
        return status;

    bytes = 0;
    if (!DeviceIoControl(handle, code, index, input_bytes, result, size, &bytes, NULL))
        return GetLastError();
    if (bytes != size)
        return ERROR_INVALID_DATA;
    for (DWORD i = 0; i < size; ++i)
        if (known[i] != result[i])
            return ERROR_INVALID_DATA;

    bytes = 0;
    ok = DeviceIoControl(handle, code, index, input_bytes, result, size - 1, &bytes, NULL);
    DWORD failure = ok ? ERROR_SUCCESS : GetLastError();
    report("Short descriptor buffer error ", failure);
    return failure == ERROR_INSUFFICIENT_BUFFER && bytes == 0 ? ERROR_SUCCESS : ERROR_INVALID_DATA;
}

static DWORD exercise_descriptors(HANDLE handle, BOOL check_capacity)
{
    /* USBCCGP provides the EWS function view. The device product index is
     * the interface string and the configuration contains only MI_01. */
    static const BYTE device[] = {
        0x12, 0x01, 0x00, 0x02, 0x00, 0x00, 0x00, 0x40, 0xf0, 0x03, 0x2a, 0x04,
        0x00, 0x01, 0x01, 0x06, 0x03, 0x01,
    };
    static const BYTE config[] = {
        0x09, 0x02, 0x27, 0x00, 0x01, 0x01, 0x00, 0xc0, 0x31,
        0x09, 0x04, 0x01, 0x00, 0x03, 0xff, 0x02, 0x10, 0x06,
        0x07, 0x05, 0x02, 0x02, 0x00, 0x02, 0x00, 0x07, 0x05, 0x82, 0x02, 0x00, 0x02, 0x00,
        0x07, 0x05, 0x83, 0x03, 0x08, 0x00, 0x0c,
    };
    static const WCHAR product[] = L"M1136 USB fixture";
    static const WCHAR serial[] = L"M1136LAB0001";
    static const WCHAR function[] = L"EWS";
    DWORD status = check_descriptor(handle, EWS_DEVICE_DESCRIPTOR, NULL, device, sizeof(device), check_capacity);
    report("Device descriptor validation ", status);
    DWORD result = check_descriptor(handle, EWS_CONFIGURATION, NULL, config, sizeof(config), check_capacity);
    report("Configuration descriptor validation ", result);
    if (!status)
        status = result;
    BYTE index = 2;
    result = check_descriptor(handle, EWS_STRING, &index, product, sizeof(product) - sizeof(WCHAR), check_capacity);
    report("Parent product string validation ", result);
    if (!status)
        status = result;
    index = 3;
    result = check_descriptor(handle, EWS_STRING, &index, serial, sizeof(serial) - sizeof(WCHAR), check_capacity);
    report("Serial string validation ", result);
    if (!status)
        status = result;
    index = device[15];
    result = check_descriptor(handle, EWS_STRING, &index, function, sizeof(function) - sizeof(WCHAR), check_capacity);
    report("EWS function string validation ", result);
    return status ? status : result;
}

static DWORD maintain_usb(HANDLE handle, DWORD code)
{
    DWORD selector = 0, bytes = 0;
    BOOL port = code == EWS_RESET_PORT;
    if (!DeviceIoControl(handle, code, port ? NULL : &selector, port ? 0 : sizeof(selector),
                         NULL, 0, &bytes, NULL))
        return GetLastError();
    return bytes == 0 ? ERROR_SUCCESS : ERROR_INVALID_DATA;
}

static DWORD maintain_pending_read(HANDLE handle, struct async_probe *probe, DWORD code)
{
    static BYTE data[512];
    if (ReadFile(probe->device, data, sizeof(data), NULL, &probe->operation))
        return ERROR_INVALID_STATE;
    DWORD status = GetLastError();
    if (status != ERROR_IO_PENDING)
        return status;
    probe->pending = TRUE;
    status = expect_event(probe->operation.hEvent, 250, WAIT_TIMEOUT);
    if (status)
        return status;

    status = maintain_usb(handle, code);
    report(code == EWS_RESET_PORT ? "USB port reset status " : "Bulk IN abort status ", status);
    if (status)
        return status;
    DWORD received = 0;
    status = async_completion(probe, &received, 5000);
    report("Pending read completion ", status);
    report("Pending read bytes ", received);
    if (status != ERROR_OPERATION_ABORTED || received != 0)
        return status ? status : ERROR_INVALID_DATA;
    return ERROR_SUCCESS;
}

static DWORD exercise_usb_maintenance(HANDLE handle, struct async_probe *probe, enum probe_mode mode)
{
    DWORD original;
    DWORD status = read_timeout(handle, 0, &original);
    if (status)
        return status;
    status = set_timeout(handle, 0, 0);
    if (!status)
        status = write_test_query(handle);
    if (!status)
        status = maintain_pending_read(handle, probe,
                                      mode == PORT_RESET ? EWS_RESET_PORT : EWS_ABORT_PIPE);
    if (!status)
        status = set_timeout(handle, 0, 3000);
    if (!status)
        status = exercise_exchange(handle, &exchanges[0]);
    if (!status && mode == PIPE_MAINTENANCE) {
        status = maintain_usb(handle, EWS_RESET_PIPE);
        report("Bulk IN reset status ", status);
    }
    if (!status)
        status = exercise_exchange(handle, &exchanges[1]);
    DWORD restored = set_timeout(handle, 0, original);
    report("Bulk IN timeout restoration ", restored);
    return status ? status : restored;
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
    if (mode == SCAN_SETTINGS_QUERY)
        return exercise_scan_settings(path);
    if (mode == WIA_RELEASE)
        return exercise_wia_contention(NULL, report, 1);
    if (mode == WIA_SCAN || mode == WIA_OWNER || mode == WIA_COMPETE) {
        static struct sw_path selected;
        status = find_scan_fixture(path, &selected);
        if (status)
            return status;
        return mode == WIA_COMPETE ? exercise_wia_contention(selected.text, report, 0)
            : exercise_wia_usb(selected.text, report, mode == WIA_OWNER);
    }
    if (mode == SCAN_PAGE || mode == SCAN_CANCEL || mode == SCAN_CANCEL_IMAGE)
        return exercise_scan_page(path, mode);
    if (mode == TWO_QUEUE_TOPOLOGY) {
        static WCHAR second_path[1024];
        WCHAR *paths[] = {path, second_path};
        status = find_fixture_interfaces(paths, 2, &ews_guid, 1);
        report("Two fixture interfaces ", status);
        return status ? status : exercise_queue_topology(path, second_path, report);
    }
    WCHAR *printer_path = path;
    BOOL printing = mode == PRINT_JOB || mode == MONITOR_PRINT || mode == MONITOR_PRINT_FAILURE;
    status = (mode == PRINTER_CLASS || printing)
        ? find_fixture_interfaces(&printer_path, 1, &GUID_DEVINTERFACE_USBPRINT, 2)
        : fixture_interface(path);
    report("Unique fixture interface ", status);
    if (status)
        return status;
    if (mode == QUEUE_TOPOLOGY)
        return exercise_queue_topology(path, NULL, report);
    HANDLE handle = CreateFileW(path, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ,
                                NULL, OPEN_EXISTING, 0, NULL);
    if (handle == INVALID_HANDLE_VALUE)
        return GetLastError();
    if (mode == INTERRUPT || mode == INTERRUPT_IDLE || mode == DISCONNECT ||
        mode == PIPE_MAINTENANCE || mode == PORT_RESET) {
        // The request storage remains live through process exit if cleanup
        // cannot confirm completion in the isolated WinPE guest.
        static struct async_probe probe;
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
            else if (mode == PIPE_MAINTENANCE || mode == PORT_RESET)
                status = exercise_usb_maintenance(handle, &probe, mode);
            else
                status = exercise_disconnect(handle, &probe, path);
            if (probe.pending) {
                DWORD cleanup = cancel_async(&probe);
                report("Async request cleanup completion ", cleanup);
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
    } else if (mode == PRINTER_CLASS) {
        status = exercise_printer_class(handle);
    } else if (printing) {
        status = exercise_printer_class(handle);
        if (!status)
            status = exercise_print_job(handle, mode);
    } else if (mode == DESCRIPTORS || mode == DESCRIPTORS_REFERENCE) {
        status = exercise_descriptors(handle, mode == DESCRIPTORS);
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
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--descriptors", -1, FALSE) == CSTR_EQUAL)
            status = run(DESCRIPTORS);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--descriptors-reference", -1, FALSE) == CSTR_EQUAL)
            status = run(DESCRIPTORS_REFERENCE);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--pipe-maintenance", -1, FALSE) == CSTR_EQUAL)
            status = run(PIPE_MAINTENANCE);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--port-reset", -1, FALSE) == CSTR_EQUAL)
            status = run(PORT_RESET);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--printer-class", -1, FALSE) == CSTR_EQUAL)
            status = run(PRINTER_CLASS);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--print-job", -1, FALSE) == CSTR_EQUAL)
            status = run(PRINT_JOB);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--monitor-print", -1, FALSE) == CSTR_EQUAL)
            status = run(MONITOR_PRINT);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--monitor-print-failure", -1, FALSE) == CSTR_EQUAL)
            status = run(MONITOR_PRINT_FAILURE);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--queue-topology", -1, FALSE) == CSTR_EQUAL)
            status = run(QUEUE_TOPOLOGY);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--two-queue-topology", -1, FALSE) == CSTR_EQUAL)
            status = run(TWO_QUEUE_TOPOLOGY);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--scan-settings", -1, FALSE) == CSTR_EQUAL)
            status = run(SCAN_SETTINGS_QUERY);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--scan-page", -1, FALSE) == CSTR_EQUAL)
            status = run(SCAN_PAGE);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--scan-cancel", -1, FALSE) == CSTR_EQUAL)
            status = run(SCAN_CANCEL);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--scan-cancel-image", -1, FALSE) == CSTR_EQUAL)
            status = run(SCAN_CANCEL_IMAGE);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--wia-scan", -1, FALSE) == CSTR_EQUAL)
            status = run(WIA_SCAN);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--wia-contention-owner", -1, FALSE) == CSTR_EQUAL)
            status = run(WIA_OWNER);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--wia-contention-check", -1, FALSE) == CSTR_EQUAL)
            status = run(WIA_COMPETE);
        if (argc == 2 && CompareStringOrdinal(argv[1], -1, L"--wia-contention-release", -1, FALSE) == CSTR_EQUAL)
            status = run(WIA_RELEASE);
        LocalFree(argv);
    }
    report("EWS USB probe status ", status);
    ExitProcess(status ? 1 : 0);
}
