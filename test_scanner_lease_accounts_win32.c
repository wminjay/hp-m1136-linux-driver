/* SPDX-License-Identifier: GPL-2.0-or-later
 * Isolated WinPE probe. Uses two event handles as unused transport placeholders.
 * Link scanner_usb_win32.c, advapi32, kernel32 and setupapi with
 * /entry:scanLeaseMain /subsystem:console /nodefaultlib.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include "scanner_usb_win32.h"

static WCHAR service_name[]=L"M1136ScanLeaseLab";
static SERVICE_STATUS_HANDLE status_handle;
static HANDLE stop_event;

static BOOL account(WELL_KNOWN_SID_TYPE expected)
{
    HANDLE token;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &token))
        return FALSE;
    union {
        TOKEN_USER user;
        BYTE bytes[sizeof(TOKEN_USER)+SECURITY_MAX_SID_SIZE];
    } data;
    DWORD needed;
    BOOL match=GetTokenInformation(token, TokenUser, &data, sizeof(data), &needed)
        && IsWellKnownSid(data.user.User.Sid, expected);
    return CloseHandle(token) && match;
}

static void report(const char *message)
{
    DWORD size=0, written;
    while (message[size])
        size++;
    WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), message, size, &written, NULL);
}

struct reservation {
    HANDLE placeholder, event;
    struct sw_context *transport;
};

static BOOL release(struct reservation *owner)
{
    struct sw_result detail;
    BOOL clean=!owner->transport || sw_close(&owner->transport, &detail)==SW_OK;
    if (owner->event && !CloseHandle(owner->event))
        clean=FALSE;
    if (owner->placeholder && !CloseHandle(owner->placeholder))
        clean=FALSE;
    owner->placeholder=owner->event=NULL;
    return clean;
}

static BOOL attempt(struct reservation *owner, BOOL busy)
{
    owner->placeholder=CreateEventW(NULL, TRUE, FALSE, NULL);
    owner->event=CreateEventW(NULL, TRUE, FALSE, NULL);
    if (!owner->placeholder || !owner->event)
        return FALSE;
    struct sw_result detail;
    int code=sw_borrow(owner->placeholder, owner->event, &owner->transport, &detail);
    return busy
        ? code==SW_BUSY && detail.error==ERROR_ALREADY_EXISTS && !detail.submitted && !owner->transport
        : code==SW_OK && !detail.submitted && owner->transport;
}

static BOOL publish(DWORD state, DWORD result)
{
    SERVICE_STATUS status={
        .dwServiceType=SERVICE_WIN32_OWN_PROCESS,
        .dwCurrentState=state,
        .dwControlsAccepted=state==SERVICE_RUNNING ? SERVICE_ACCEPT_STOP : 0,
        .dwWin32ExitCode=result ? ERROR_SERVICE_SPECIFIC_ERROR : NO_ERROR,
        .dwServiceSpecificExitCode=result,
    };
    return SetServiceStatus(status_handle, &status);
}

static void WINAPI control(DWORD request)
{
    if (request==SERVICE_CONTROL_STOP)
        SetEvent(stop_event);
}

static void WINAPI service_main(DWORD argc, LPWSTR *argv)
{
    status_handle=RegisterServiceCtrlHandlerW(service_name, control);
    if (!status_handle)
        return;
    DWORD result=0;
    struct reservation owner={0};
    BOOL busy=argc==2 && CompareStringOrdinal(argv[1], -1, L"busy", -1, FALSE)==CSTR_EQUAL;
    if (!account(WinLocalServiceSid))
        result=1;
    else if (argc!=1 && !busy)
        result=2;
    else if (!attempt(&owner, busy))
        result=3;
    else if (!busy) {
        stop_event=CreateEventW(NULL, TRUE, FALSE, NULL);
        if (!stop_event || !publish(SERVICE_RUNNING, 0) ||
            WaitForSingleObject(stop_event, 30000)!=WAIT_OBJECT_0)
            result=4;
    }
    if (!release(&owner) && !result)
        result=5;
    if (stop_event && !CloseHandle(stop_event) && !result)
        result=6;
    publish(SERVICE_STOPPED, result);
}

static BOOL wait_for(SC_HANDLE service, DWORD wanted)
{
    ULONGLONG start=GetTickCount64();
    while (GetTickCount64()-start<15000) {
        SERVICE_STATUS_PROCESS status;
        DWORD bytes;
        if (!QueryServiceStatusEx(service, SC_STATUS_PROCESS_INFO, (BYTE *)&status, sizeof(status), &bytes))
            return FALSE;
        if (status.dwCurrentState==wanted)
            return status.dwWin32ExitCode==0;
        if (status.dwCurrentState==SERVICE_STOPPED)
            return FALSE;
        Sleep(50);
    }
    return FALSE;
}

static BOOL examine(SC_HANDLE service)
{
    struct reservation client={0};
    SERVICE_STATUS status;
    if (!StartServiceW(service, 0, NULL) || !wait_for(service, SERVICE_RUNNING)) {
        report("LocalService failed to hold\r\n");
        return FALSE;
    }
    BOOL busy=attempt(&client, TRUE);
    BOOL clean=release(&client);
    if (!busy || !clean)
        return FALSE;
    report("LocalService owner refused LocalSystem contention\r\n");
    if (!ControlService(service, SERVICE_CONTROL_STOP, &status) || !wait_for(service, SERVICE_STOPPED))
        return FALSE;
    if (!attempt(&client, FALSE)) {
        release(&client);
        return FALSE;
    }
    report("LocalSystem acquired after LocalService released\r\n");
    LPCWSTR argument=L"busy";
    BOOL refused=StartServiceW(service, 1, &argument) && wait_for(service, SERVICE_STOPPED);
    clean=release(&client);
    if (!refused || !clean)
        return FALSE;
    report("LocalSystem owner refused LocalService contention\r\n");
    if (!StartServiceW(service, 0, NULL) || !wait_for(service, SERVICE_RUNNING) ||
        !ControlService(service, SERVICE_CONTROL_STOP, &status) || !wait_for(service, SERVICE_STOPPED))
        return FALSE;
    report("LocalService acquired after LocalSystem released\r\n");
    return TRUE;
}

static BOOL wait_removed(SC_HANDLE manager)
{
    ULONGLONG start=GetTickCount64();
    while (GetTickCount64()-start<5000) {
        SC_HANDLE service=OpenServiceW(manager, service_name, SERVICE_QUERY_STATUS);
        if (service)
            CloseServiceHandle(service);
        else {
            DWORD error=GetLastError();
            if (error==ERROR_SERVICE_DOES_NOT_EXIST)
                return TRUE;
            if (error!=ERROR_SERVICE_MARKED_FOR_DELETE)
                return FALSE;
        }
        Sleep(50);
    }
    return FALSE;
}

static DWORD console(void)
{
    HKEY mini_nt;
    if (!account(WinLocalSystemSid) ||
        RegOpenKeyExW(HKEY_LOCAL_MACHINE, L"SYSTEM\\CurrentControlSet\\Control\\MiniNT",
                      0, KEY_QUERY_VALUE, &mini_nt)!=ERROR_SUCCESS)
        return 1;
    RegCloseKey(mini_nt);
    WCHAR path[MAX_PATH+2];
    DWORD length=GetModuleFileNameW(NULL, path+1, MAX_PATH);
    if (!length || length>=MAX_PATH)
        return 2;
    path[0]=path[length+1]=L'"';
    path[length+2]=0;
    SC_HANDLE manager=OpenSCManagerW(NULL, NULL, SC_MANAGER_CREATE_SERVICE | SC_MANAGER_CONNECT);
    if (!manager)
        return 3;
    SC_HANDLE service=CreateServiceW(manager, service_name, service_name,
        SERVICE_START | SERVICE_STOP | SERVICE_QUERY_STATUS | DELETE,
        SERVICE_WIN32_OWN_PROCESS, SERVICE_DEMAND_START, SERVICE_ERROR_NORMAL,
        path, NULL, NULL, NULL, L"NT AUTHORITY\\LocalService", NULL);
    if (!service) {
        CloseServiceHandle(manager);
        return 4;
    }
    BOOL passed=examine(service);
    SERVICE_STATUS status;
    if (ControlService(service, SERVICE_CONTROL_STOP, &status))
        wait_for(service, SERVICE_STOPPED);
    BOOL marked=DeleteService(service);
    CloseServiceHandle(service);
    BOOL removed=marked && wait_removed(manager);
    CloseServiceHandle(manager);
    if (removed)
        report("Service registration removed\r\n");
    return passed && removed ? 0 : 5;
}

void scanLeaseMain(void)
{
    SERVICE_TABLE_ENTRYW entries[]={{service_name, service_main}, {NULL, NULL}};
    if (StartServiceCtrlDispatcherW(entries))
        ExitProcess(0);
    ExitProcess(GetLastError()==ERROR_FAILED_SERVICE_CONTROLLER_CONNECT ? console() : 6);
}
