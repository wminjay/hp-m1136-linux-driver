/* SPDX-License-Identifier: GPL-2.0-or-later
 * Isolated WinPE probe. Uses two event handles as unused transport placeholders.
 * --desktop also creates, logs on and removes a temporary standard local user.
 * Link scanner_usb_win32.c, advapi32, bcrypt, kernel32, netapi32 and setupapi with
 * /entry:scanLeaseMain /subsystem:console /nodefaultlib.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <bcrypt.h>
#include <lm.h>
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

static void report_error(const char *operation, DWORD code)
{
    static const char hex[]="0123456789abcdef";
    char number[]="0x00000000\r\n";
    for (unsigned i=0; i<8; i++) {
        number[9-i]=hex[code&15];
        code>>=4;
    }
    report(operation);
    report(number);
}

struct reservation {
    HANDLE placeholder, event;
    struct sw_context *transport;
    uint32_t code, error;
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
    if (!owner->placeholder || !owner->event) {
        owner->error=GetLastError();
        return FALSE;
    }
    struct sw_result detail;
    int code=sw_borrow(owner->placeholder, owner->event, &owner->transport, &detail);
    owner->code=(uint32_t)code;
    owner->error=detail.error;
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

static BOOL member(WELL_KNOWN_SID_TYPE type, BOOL expected)
{
    union {
        SID sid;
        BYTE bytes[SECURITY_MAX_SID_SIZE];
    } data;
    DWORD size=sizeof(data);
    BOOL present;
    return CreateWellKnownSid(type, NULL, &data, &size) &&
        CheckTokenMembership(NULL, &data, &present) && present==expected;
}

static DWORD desktop_child(PCWSTR mode, int length)
{
    BOOL busy=CompareStringOrdinal(mode, length, L"busy", -1, FALSE)==CSTR_EQUAL;
    BOOL hold=CompareStringOrdinal(mode, length, L"hold", -1, FALSE)==CSTR_EQUAL;
    if (!busy && !hold && CompareStringOrdinal(mode, length, L"retry", -1, FALSE)!=CSTR_EQUAL)
        return 10;
    if (!member(WinAuthenticatedUserSid, TRUE) || !member(WinInteractiveSid, TRUE) ||
        !member(WinBuiltinAdministratorsSid, FALSE) ||
        account(WinLocalSystemSid) || account(WinLocalServiceSid))
        return 11;
    struct reservation owner={0};
    DWORD result=0;
    if (!attempt(&owner, busy))
        result=0x01000000 | ((owner.code&255)<<16) | (owner.error&65535);
    else if (hold && (!SetEvent(GetStdHandle(STD_OUTPUT_HANDLE)) ||
             WaitForSingleObject(GetStdHandle(STD_INPUT_HANDLE), 30000)!=WAIT_OBJECT_0))
        result=0x02000000;
    return release(&owner) ? result : 0x03000000;
}

static BOOL desktop_attempt(HANDLE token, SC_HANDLE contender, PWSTR command)
{
    SECURITY_ATTRIBUTES attributes={sizeof(attributes), NULL, TRUE};
    HANDLE resume=CreateEventW(&attributes, TRUE, FALSE, NULL);
    HANDLE ready=CreateEventW(&attributes, TRUE, FALSE, NULL);
    WCHAR desktop[]=L"";
    STARTUPINFOW start={
        .cb=sizeof(start), .lpDesktop=desktop, .dwFlags=STARTF_USESTDHANDLES,
        .hStdInput=resume, .hStdOutput=ready, .hStdError=ready,
    };
    WCHAR executable[MAX_PATH];
    DWORD length=GetModuleFileNameW(NULL, executable, MAX_PATH);
    PROCESS_INFORMATION process;
    BOOL passed=FALSE;
    if (resume && ready && length && length<MAX_PATH &&
        CreateProcessAsUserW(token, executable, command, NULL, NULL, TRUE, CREATE_NO_WINDOW,
                             NULL, NULL, &start, &process)) {
        passed=TRUE;
        if (contender) {
            LPCWSTR busy=L"busy";
            HANDLE waiters[]={ready, process.hProcess};
            passed=WaitForMultipleObjects(2, waiters, FALSE, 15000)==WAIT_OBJECT_0 &&
                StartServiceW(contender, 1, &busy) && wait_for(contender, SERVICE_STOPPED);
            if (!SetEvent(resume))
                passed=FALSE;
        }
        DWORD status, waited=WaitForSingleObject(process.hProcess, 15000);
        if (waited!=WAIT_OBJECT_0) {
            if (TerminateProcess(process.hProcess, 13))
                WaitForSingleObject(process.hProcess, 5000);
            passed=FALSE;
        }
        if (!GetExitCodeProcess(process.hProcess, &status)) {
            report_error("GetExitCodeProcess: ", GetLastError());
            passed=FALSE;
        } else if (status) {
            report_error("Authenticated process exit: ", status);
            passed=FALSE;
        }
        CloseHandle(process.hThread);
        CloseHandle(process.hProcess);
    } else
        report_error("Launch authenticated process: ", GetLastError());
    if (resume)
        CloseHandle(resume);
    if (ready)
        CloseHandle(ready);
    return passed;
}

static BOOL desktop_exchange(HANDLE token, SC_HANDLE service)
{
    WCHAR busy[]=L"scan-lease.exe busy";
    WCHAR retry[]=L"scan-lease.exe retry";
    WCHAR hold[]=L"scan-lease.exe hold";
    SERVICE_STATUS status;
    if (!StartServiceW(service, 0, NULL) || !wait_for(service, SERVICE_RUNNING) ||
        !desktop_attempt(token, NULL, busy))
        return FALSE;
    report("LocalService owner refused authenticated non-admin process\r\n");
    if (!ControlService(service, SERVICE_CONTROL_STOP, &status) ||
        !wait_for(service, SERVICE_STOPPED) || !desktop_attempt(token, NULL, retry))
        return FALSE;
    report("Authenticated non-admin process acquired after LocalService released\r\n");
    if (!desktop_attempt(token, service, hold))
        return FALSE;
    report("Authenticated non-admin owner refused LocalService contention\r\n");
    if (!StartServiceW(service, 0, NULL) || !wait_for(service, SERVICE_RUNNING) ||
        !ControlService(service, SERVICE_CONTROL_STOP, &status) || !wait_for(service, SERVICE_STOPPED))
        return FALSE;
    report("LocalService acquired after authenticated non-admin released\r\n");
    return TRUE;
}

static BOOL examine_desktop(SC_HANDLE service)
{
    static WCHAR user[]=L"M1136ScanLeaseUser";
    static const WCHAR hex[]=L"0123456789abcdef";
    BYTE random[16];
    WCHAR password[37]=L"Aa0!";
    if (BCryptGenRandom(NULL, random, sizeof(random), BCRYPT_USE_SYSTEM_PREFERRED_RNG))
        return FALSE;
    for (size_t i=0; i<sizeof(random); i++) {
        password[4+2*i]=hex[random[i]>>4];
        password[5+2*i]=hex[random[i]&15];
    }
    SecureZeroMemory(random, sizeof(random));
    USER_INFO_1 account_info={
        .usri1_name=user, .usri1_password=password,
        .usri1_priv=USER_PRIV_USER, .usri1_flags=UF_SCRIPT | UF_NORMAL_ACCOUNT,
    };
    DWORD field;
    NET_API_STATUS created=NetUserAdd(NULL, 1, (BYTE *)&account_info, &field);
    HANDLE token;
    BOOL logged_on=!created && LogonUserW(user, L".", password, LOGON32_LOGON_INTERACTIVE,
                                          LOGON32_PROVIDER_DEFAULT, &token);
    if (created)
        report_error("NetUserAdd: ", created);
    else if (!logged_on)
        report_error("LogonUserW: ", GetLastError());
    SecureZeroMemory(password, sizeof(password));
    if (created)
        return FALSE;
    DWORD session, bytes;
    if (logged_on && GetTokenInformation(token, TokenSessionId, &session, sizeof(session), &bytes))
        report_error("Authenticated session: ", session);
    BOOL passed=logged_on && desktop_exchange(token, service);
    if (logged_on)
        CloseHandle(token);
    if (NetUserDel(NULL, user)!=NERR_Success)
        return FALSE;
    LPBYTE info=NULL;
    NET_API_STATUS queried=NetUserGetInfo(NULL, user, 0, &info);
    if (info)
        NetApiBufferFree(info);
    if (queried!=NERR_UserNotFound)
        return FALSE;
    report("Temporary local account removed\r\n");
    return passed;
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

static DWORD console(BOOL desktop)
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
    if (passed && desktop)
        passed=examine_desktop(service);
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
    PCWSTR command=GetCommandLineW();
    if (*command==L'"') {
        command++;
        while (*command && *command!=L'"')
            command++;
        if (*command)
            command++;
    } else {
        while (*command && *command!=L' ' && *command!=L'\t')
            command++;
    }
    while (*command==L' ' || *command==L'\t')
        command++;
    PCWSTR end=command;
    while (*end && *end!=L' ' && *end!=L'\t')
        end++;
    int length=(int)(end-command);
    while (*end==L' ' || *end==L'\t')
        end++;
    if (*end)
        ExitProcess(6);
    BOOL desktop=length && CompareStringOrdinal(command, length, L"--desktop", -1, FALSE)==CSTR_EQUAL;
    if (length && !desktop)
        ExitProcess(desktop_child(command, length));
    SERVICE_TABLE_ENTRYW entries[]={{service_name, service_main}, {NULL, NULL}};
    if (StartServiceCtrlDispatcherW(entries))
        ExitProcess(0);
    ExitProcess(GetLastError()==ERROR_FAILED_SERVICE_CONTROLLER_CONNECT ? console(desktop) : 6);
}
