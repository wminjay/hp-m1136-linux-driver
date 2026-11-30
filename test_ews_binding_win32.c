/* SPDX-License-Identifier: GPL-2.0-or-later */
#define WIN32_LEAN_AND_MEAN
#define UNICODE
#include <Windows.h>
#include <Cfgmgr32.h>
#include <NewDev.h>
#include <SetupAPI.h>
#include "wdf_preinstall.h"

__declspec(dllimport) PWSTR *WINAPI CommandLineToArgvW(PCWSTR, int *);

static const GUID usb_class = {0x36fc9e60, 0xc465, 0x11cf, {0x80, 0x56, 0x44, 0x45, 0x53, 0x54, 0x00, 0x00}};
static const DEVPROPKEY driver_inf = {{0xa8b865dd, 0x2e3d, 0x4094, {0xad, 0x97, 0xe5, 0x93, 0xa7, 0x0c, 0x75, 0xd6}}, 5};
static const DEVPROPKEY problem_status = {{0x4340a6c5, 0x93fa, 0x4706, {0x97, 0x2c, 0x7b, 0x64, 0x80, 0x08, 0xa5, 0xa7}}, 12};
static const WCHAR hardware_ids[] = L"USB\\VID_03F0&PID_042A&MI_01\0";
static WCHAR instance[] = L"ROOT\\M1136_EWS_BINDING_LAB\\0000";

static void report(const char *label, DWORD value)
{
    char line[80], digits[10];
    unsigned position = 0, count = 0;
    while (label[position]) {
        line[position] = label[position];
        position++;
    }
    do {
        digits[count++] = (char)('0' + value % 10);
        value /= 10;
    } while (value);
    while (count)
        line[position++] = digits[--count];
    line[position++] = '\r';
    line[position++] = '\n';
    DWORD written;
    WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), line, position, &written, NULL);
}

static DWORD check_environment(void)
{
    if (sizeof(void *) != 4)
        return ERROR_NOT_SUPPORTED;
    BOOL wow64;
    if (!IsWow64Process(GetCurrentProcess(), &wow64))
        return GetLastError();
    HKEY key;
    LSTATUS status = RegOpenKeyExW(HKEY_LOCAL_MACHINE, L"SYSTEM\\CurrentControlSet\\Control\\MiniNT",
                                   0, KEY_QUERY_VALUE, &key);
    if (status != ERROR_SUCCESS)
        return status;
    RegCloseKey(key);
    return wow64 ? ERROR_NOT_SUPPORTED : ERROR_SUCCESS;
}

static DWORD observe_binding(HDEVINFO set, SP_DEVINFO_DATA *device, const WCHAR *published)
{
    WCHAR inf[MAX_PATH], service[40];
    DWORD bytes, type;
    if (!SetupDiGetDevicePropertyW(set, device, &driver_inf, &type, (BYTE *)inf, sizeof(inf), &bytes, 0))
        return GetLastError();
    if (type != DEVPROP_TYPE_STRING || !bytes || bytes > sizeof(inf) || bytes % sizeof(WCHAR) ||
        inf[bytes / sizeof(WCHAR) - 1] || CompareStringOrdinal(inf, -1, published, -1, TRUE) != CSTR_EQUAL)
        return ERROR_INVALID_DATA;

    if (!SetupDiGetDeviceRegistryPropertyW(set, device, SPDRP_SERVICE, &type, (BYTE *)service,
                                            sizeof(service), &bytes))
        return GetLastError();
    if (type != REG_SZ || !bytes || bytes > sizeof(service) || bytes % sizeof(WCHAR) ||
        service[bytes / sizeof(WCHAR) - 1] || CompareStringOrdinal(service, -1, L"m1136ews", -1, TRUE) != CSTR_EQUAL)
        return ERROR_INVALID_DATA;

    ULONG flags, problem;
    CONFIGRET result = CM_Get_DevNode_Status(&flags, &problem, device->DevInst, 0);
    report("Devnode status query ", result);
    if (result != CR_SUCCESS)
        return ERROR_GEN_FAILURE;
    report("Devnode flags ", flags);
    report("Devnode problem ", problem);
    ULONG cause;
    if (SetupDiGetDevicePropertyW(set, device, &problem_status, &type, (BYTE *)&cause, sizeof(cause), &bytes, 0) &&
        type == DEVPROP_TYPE_NTSTATUS && bytes == sizeof(cause))
        report("Devnode NTSTATUS ", cause);
    return ERROR_SUCCESS;
}

static DWORD remove_test_node(HDEVINFO set, SP_DEVINFO_DATA *device)
{
    SP_REMOVEDEVICE_PARAMS removal;
    removal.ClassInstallHeader.cbSize = sizeof(removal.ClassInstallHeader);
    removal.ClassInstallHeader.InstallFunction = DIF_REMOVE;
    removal.Scope = DI_REMOVEDEVICE_GLOBAL;
    removal.HwProfile = 0;
    if (!SetupDiSetClassInstallParamsW(set, device, &removal.ClassInstallHeader, sizeof(removal)) ||
        !SetupDiCallClassInstaller(DIF_REMOVE, set, device))
        return GetLastError();
    return ERROR_SUCCESS;
}

static DWORD service_absent(void)
{
    SC_HANDLE manager = OpenSCManagerW(NULL, NULL, SC_MANAGER_CONNECT);
    if (!manager)
        return GetLastError();
    SC_HANDLE service = OpenServiceW(manager, L"m1136ews", SERVICE_QUERY_STATUS);
    DWORD status = service ? ERROR_ALREADY_EXISTS : GetLastError();
    if (service)
        CloseServiceHandle(service);
    CloseServiceHandle(manager);
    return status == ERROR_SERVICE_DOES_NOT_EXIST ? ERROR_SUCCESS : status;
}

static DWORD service_after_rollback(void)
{
    DWORD status = service_absent();
    if (status != ERROR_ALREADY_EXISTS)
        return status;

    static const WCHAR key[] = L"SYSTEM\\CurrentControlSet\\Services\\m1136ews";
    static const WCHAR *const names[] = {L"Type", L"Start", L"DriverDelete", L"DeleteFlag"};
    static const DWORD expected[] = {SERVICE_KERNEL_DRIVER, SERVICE_DISABLED, 1, 1};
    for (unsigned i = 0; i < sizeof(expected) / sizeof(*expected); i++) {
        DWORD value, bytes = sizeof(value);
        status = RegGetValueW(HKEY_LOCAL_MACHINE, key, names[i], RRF_RT_REG_DWORD, NULL, &value, &bytes);
        if (status)
            return status;
        if (bytes != sizeof(value) || value != expected[i])
            return ERROR_ALREADY_EXISTS;
    }
    WCHAR image[128];
    DWORD bytes = sizeof(image);
    status = RegGetValueW(HKEY_LOCAL_MACHINE, key, L"ImagePath", RRF_RT_REG_EXPAND_SZ | RRF_NOEXPAND,
                          NULL, image, &bytes);
    if (status)
        return status;
    if (!bytes || bytes > sizeof(image) || bytes % sizeof(WCHAR) || image[bytes / sizeof(WCHAR) - 1] ||
        CompareStringOrdinal(image, -1, L"\\SystemRoot\\System32\\drivers\\m1136_ews_candidate.sys",
                             -1, TRUE) != CSTR_EQUAL)
        return ERROR_ALREADY_EXISTS;
    return ERROR_SUCCESS_REBOOT_REQUIRED;
}

static DWORD test_binding(const WCHAR *inf)
{
    struct wf_version required;
    DWORD rollback, status = wf_windows_inf_version(inf, u"Install", u"m1136ews", &required);
    if (status || required.major != 1 || required.minor != 15)
        return status ? status : ERROR_REVISION_MISMATCH;
    DEVINST found;
    if (CM_Locate_DevNodeW(&found, instance, CM_LOCATE_DEVNODE_PHANTOM) != CR_NO_SUCH_DEVNODE)
        return ERROR_ALREADY_EXISTS;
    status = service_absent();
    if (status)
        return status;

    HDEVINFO set = SetupDiCreateDeviceInfoList(&usb_class, NULL);
    if (set == INVALID_HANDLE_VALUE)
        return GetLastError();
    SP_DEVINFO_DATA device;
    device.cbSize = sizeof(device);
    WCHAR published[MAX_PATH], *basename = NULL;
    int staged = 0, registered = 0;
    if (!SetupDiCreateDeviceInfoW(set, instance, &usb_class, NULL, NULL, 0, &device) ||
        !SetupDiSetDeviceRegistryPropertyW(set, &device, SPDRP_HARDWAREID, (const BYTE *)hardware_ids,
                                           sizeof(hardware_ids))) {
        status = GetLastError();
        goto cleanup;
    }
    if (!SetupCopyOEMInfW(inf, NULL, SPOST_PATH, SP_COPY_NOOVERWRITE, published, MAX_PATH, NULL, &basename)) {
        status = GetLastError();
        goto cleanup;
    }
    staged = 1;
    report("Stage status ", ERROR_SUCCESS);
    if (!basename || CompareStringOrdinal(basename, 3, L"oem", 3, TRUE) != CSTR_EQUAL) {
        status = ERROR_INVALID_NAME;
        goto cleanup;
    }
    if (!SetupDiCallClassInstaller(DIF_REGISTERDEVICE, set, &device)) {
        status = GetLastError();
        goto cleanup;
    }
    registered = 1;
    struct wf_preinstall_plan plan;
    status = wf_windows_assess_device_inf(set, &device, published, u"m1136ews", &required, &plan);
    report("Selected driver assessment ", status);
    if (status || plan.install != WF_INSTALL_CURRENT || plan.reboot != WF_REBOOT_CLEAR) {
        if (!status)
            status = ERROR_INVALID_STATE;
        goto cleanup;
    }
    SP_DEVINSTALL_PARAMS_W params;
    params.cbSize = sizeof(params);
    if (!SetupDiGetDeviceInstallParamsW(set, &device, &params)) {
        status = GetLastError();
        goto cleanup;
    }
    params.Flags |= DI_QUIETINSTALL;
    if (!SetupDiSetDeviceInstallParamsW(set, &device, &params)) {
        status = GetLastError();
        goto cleanup;
    }
    SP_DRVINFO_DATA_W selected;
    selected.cbSize = sizeof(selected);
    if (!SetupDiGetSelectedDriverW(set, &device, &selected)) {
        status = GetLastError();
        goto cleanup;
    }
    BOOL reboot = FALSE;
    status = DiInstallDevice(NULL, set, &device, &selected, 0, &reboot) ? ERROR_SUCCESS : GetLastError();
    report("DiInstallDevice status ", status);
    report("Reboot needed ", reboot);
    DWORD binding = observe_binding(set, &device, basename);
    report("Published INF and service readback ", binding);
    if (!status)
        status = binding;

cleanup:
    rollback = registered ? remove_test_node(set, &device) : ERROR_SUCCESS;
    if (!SetupDiDestroyDeviceInfoList(set) && !rollback)
        rollback = GetLastError();
    CONFIGRET remaining = CM_Locate_DevNodeW(&found, instance, CM_LOCATE_DEVNODE_PHANTOM);
    report("Device lookup after rollback ", remaining);
    if (!rollback && remaining != CR_NO_SUCH_DEVNODE)
        rollback = ERROR_INVALID_STATE;
    if (staged && !rollback) {
        if (!basename || !SetupUninstallOEMInfW(basename, 0, NULL)) {
            rollback = basename ? GetLastError() : ERROR_INVALID_NAME;
        } else if (GetFileAttributesW(published) != INVALID_FILE_ATTRIBUTES) {
            rollback = ERROR_ALREADY_EXISTS;
        } else {
            DWORD absent = GetLastError();
            if (absent != ERROR_FILE_NOT_FOUND && absent != ERROR_PATH_NOT_FOUND)
                rollback = absent;
        }
    }
    DWORD service_status = service_after_rollback();
    report("Service cleanup status ", service_status);
    if (!rollback)
        rollback = service_status;
    report("Rollback status ", rollback);
    if (rollback == ERROR_SUCCESS_REBOOT_REQUIRED && status)
        return status;
    return rollback ? rollback : status;
}

void ewsBindingMain(void)
{
    int argc;
    PWSTR *argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    DWORD status = check_environment();
    if (!status)
        status = argv && argc == 2 ? test_binding(argv[1]) : ERROR_INVALID_PARAMETER;
    if (argv)
        LocalFree(argv);
    report("Binding probe status ", status);
    ExitProcess(status == ERROR_SUCCESS_REBOOT_REQUIRED ? 3 : status ? 1 : 0);
}
