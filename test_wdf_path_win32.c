/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wdf_path.h"
#include "wdf_version.h"
#include "wdf_preinstall.h"

__declspec(dllimport) uint32_t __stdcall GetWindowsDirectoryW(uint16_t *output, uint32_t capacity);
__declspec(dllimport) void *__stdcall GetStdHandle(uint32_t id);
__declspec(dllimport) uint32_t __stdcall GetModuleFileNameW(void *module, uint16_t *output, uint32_t capacity);
__declspec(dllimport) int __stdcall WriteFile(void *file, const void *buffer, uint32_t length,
                                            uint32_t *written, void *overlapped);
__declspec(dllimport) __attribute__((noreturn)) void __stdcall ExitProcess(uint32_t result);
uint32_t check_selected_driver(const uint16_t *path, const uint16_t *service, struct wf_version target);
uint32_t check_device_driver(const uint16_t *path, unsigned *step);

static void print(const char *message)
{
    uint32_t length = 0, written;
    while (message[length])
        length++;
    if (!WriteFile(GetStdHandle((uint32_t)-11), message, length, &written, 0) || written != length)
        ExitProcess(8);
}

static void print_status(uint32_t status)
{
    char digits[11];
    unsigned pos = 10;
    digits[pos] = 0;
    do {
        digits[--pos] = (char)('0' + status % 10);
        status /= 10;
    } while (status);
    print(digits + pos);
}

static uint32_t fixture_directory(uint16_t path[260])
{
    uint32_t prefix = GetModuleFileNameW(0, path, 260);
    if (!prefix || prefix >= 260) {
        print("FAIL fixture directory\r\n");
        ExitProcess(7);
    }
    while (prefix && path[prefix - 1] != '\\')
        prefix--;
    if (!prefix || prefix > 230) {
        print("FAIL fixture path\r\n");
        ExitProcess(7);
    }
    return prefix;
}

static void append_fixture(uint16_t *destination, const uint16_t *name)
{
    do {
        *destination++ = *name;
    } while (*name++);
}

static void check_versions(void)
{
    static const struct {
        const uint16_t *name;
        uint32_t major, minor, build, result;
        int build_known;
    } cases[] = {
        {u"version-binary.dll", 1, 9, 7600, 0, 1},
        {u"version-agree.dll", 1, 11, 9200, 0, 1},
        {u"version-text.dll", 1, 13, 0, 0, 0},
        {u"version-conflict.dll", 0, 0, 0, 13, 0},
        {u"version-short.dll", 0, 0, 0, 13, 0},
        {u"version-missing.dll", 0, 0, 0, 126, 0},
    };
    uint16_t path[260];
    uint32_t prefix = fixture_directory(path);
    for (unsigned i = 0; i < sizeof(cases) / sizeof(*cases); i++) {
        append_fixture(path + prefix, cases[i].name);
        struct wf_version version = {88, 88, 88, 1};
        uint32_t result = wf_windows_version_from_file(path, &version);
        int missing = cases[i].result == 126 && (result == 2 || result == 126);
        if ((!missing && result != cases[i].result) ||
            (result ? version.major != 88 || version.minor != 88 || version.build != 88 || !version.build_known
                    : version.major != cases[i].major || version.minor != cases[i].minor ||
                      version.build != cases[i].build || version.build_known != cases[i].build_known)) {
            print("FAIL version resource index ");
            print_status(i);
            print(" status ");
            print_status(result);
            print("\r\n");
            ExitProcess(7);
        }
    }
    print("PASS KMDF version resources\r\n");
}

static void check_inf(void)
{
    static const struct {
        const uint16_t *name, *section;
        uint32_t minor, status;
    } cases[] = {
        {u"km-decorated.inf", u"Demo", 0, 0},
        {u"km-duplicate.inf", u"Demo", 0, 13},
        {u"km-ambiguous.inf", u"Demo", 0, 13},
        {u"km-bad-version.inf", u"Demo", 0, 13},
        {u"km-wrong-service.inf", u"Demo", 0, 1168},
        {u"mvusbews.inf", u"mvusbews.Dev", 9, 0},
    };
    uint16_t path[260];
    uint32_t prefix = fixture_directory(path);
    for (unsigned i = 0; i < sizeof(cases) / sizeof(*cases); i++) {
        append_fixture(path + prefix, cases[i].name);
        struct wf_version version = {88, 88, 88, 1};
        uint32_t status = wf_windows_inf_version(path, cases[i].section, u"MVUSBEWS", &version);
        uint32_t minor = !i ? (sizeof(void *) == 8 ? 11u : 9u) : cases[i].minor;
        if (status != cases[i].status ||
            (status ? version.major != 88 || version.minor != 88 || version.build != 88 || !version.build_known
                    : version.major != 1 || version.minor != minor || version.build_known)) {
            print("FAIL INF version index ");
            print_status(i);
            print(" status ");
            print_status(status);
            print("\r\n");
            ExitProcess(10);
        }
    }
    struct wf_preinstall_plan plan = {WF_INSTALL_UNDETERMINED, WF_REBOOT_UNDETERMINED};
    const struct wf_version older = {1, 8, 0, 1}, target = {1, 9, 7600, 1};
    if (wf_windows_assess_inf(path, u"mvusbews.Dev", u"mvusbews", &older, -1, &plan) != 1306 ||
        plan.install != WF_INSTALL_UNDETERMINED || plan.reboot != WF_REBOOT_UNDETERMINED) {
        print("FAIL INF version requirement\r\n");
        ExitProcess(10);
    }
    uint32_t status = wf_windows_assess_inf(path, u"mvusbews.Dev", u"mvusbews", &target, -1, &plan);
    print("Original EWS INF declared KMDF 1.9, assessment status ");
    print_status(status);
    if (!status) {
        print(" install ");
        print_status(plan.install);
        print(" reboot ");
        print_status(plan.reboot);
    }
    print("\r\nPASS KMDF INF requirements\r\n");
    status = check_selected_driver(path, u"mvusbews", target);
    if (status) {
        print("FAIL selected original driver, status ");
        print_status(status);
        print("\r\n");
        ExitProcess(20);
    }
    append_fixture(path + prefix, sizeof(void *) == 8 ? u"ews-win10-x64.inf" : u"ews-win10-x86.inf");
    status = check_selected_driver(path, u"m1136ews", (struct wf_version){1, 15, 0, 0});
    if (status) {
        print("FAIL selected independent driver, status ");
        print_status(status);
        print("\r\n");
        ExitProcess(21);
    }
    print("PASS selected original and independent EWS drivers\r\n");
    unsigned step;
    status = check_device_driver(path, &step);
    if (status) {
        print("FAIL EWS device match step ");
        print_status(step);
        print(" status ");
        print_status(status);
        print("\r\n");
        ExitProcess(22);
    }
    print("PASS device-specific EWS selection rejects sibling MI_00\r\n");
}

static void check_preinstall(void)
{
    struct wf_running_version running = {WF_SERVICE_RUNNING, {1, 7, 5100, 1}};
    struct wf_version disk = {1, 11, 9200, 1};
    const struct wf_version target = {1, 9, 7600, 1};
    struct wf_preinstall_plan plan = wf_plan_preinstall(&target, &disk, &running, -1);
    if (plan.install != WF_INSTALL_CURRENT || plan.reboot != WF_REBOOT_REQUIRED) {
        print("FAIL preinstall plan\r\n");
        ExitProcess(9);
    }
    uint32_t status = wf_windows_running_version(&running);
    print("KMDF observation status ");
    print_status(status);
    if (!status) {
        print(" state ");
        print_status(running.state);
        if (running.state == WF_SERVICE_RUNNING) {
            print(" version ");
            print_status(running.version.major);
            print(".");
            print_status(running.version.minor);
            print(".");
            print_status(running.version.build);
        }
    }
    print("\r\n");
    status = wf_windows_assess_preinstall(&target, -1, &plan);
    print("KMDF assessment status ");
    print_status(status);
    if (!status) {
        print(" install ");
        print_status(plan.install);
        print(" reboot ");
        print_status(plan.reboot);
    }
    print("\r\n");
    status = wf_windows_installed_version(1, 9, &disk);
    if (status || !disk.build_known) {
        print("FAIL exact disk KMDF version, status ");
        print_status(status);
        print("\r\n");
        ExitProcess(18);
    }
    status = wf_windows_assess_preinstall(&disk, -1, &plan);
    if (status || plan.install != WF_INSTALL_CURRENT || plan.reboot != WF_REBOOT_CLEAR) {
        print("FAIL exact disk KMDF assessment, status ");
        print_status(status);
        print("\r\n");
        ExitProcess(19);
    }
    print("PASS exact disk KMDF version and service eligibility\r\n");
}

void mainCRTStartup(void)
{
    static const uint16_t suffix[] = u"\\system32\\drivers\\wdf01000.sys";
    enum { CAP = 512, DRIVER_FILE_LENGTH = sizeof(u"wdf01000.sys") / sizeof(uint16_t) - 1 };
    uint16_t directory[CAP], actual[CAP + 1];
    uint32_t root_length = GetWindowsDirectoryW(directory, CAP);
    uint32_t suffix_length = sizeof(suffix) / sizeof(*suffix) - 1;
    uint32_t length = root_length + suffix_length;
    if (!root_length || root_length >= CAP - suffix_length) {
        print("FAIL GetWindowsDirectoryW\r\n");
        ExitProcess(1);
    }
    for (uint32_t i = 0; i <= suffix_length; i++)
        directory[root_length + i] = suffix[i];

    /* Exercise every output boundary from zero capacity through exact fit. */
    for (uint32_t capacity = 0; capacity <= length + 1; capacity++) {
        actual[capacity] = 0x55aa;
        uint32_t status = wf_windows_driver_path(1, 9, actual, capacity);
        uint32_t expected = !capacity ? 87 : capacity <= length - DRIVER_FILE_LENGTH ? 122 : capacity <= length ? 111 : 0;
        if (status != expected || actual[capacity] != 0x55aa) {
            print("FAIL directory or path capacity status\r\n");
            ExitProcess(2);
        }
        if (!capacity)
            continue;
        uint32_t prefix = capacity <= root_length ? 0 : capacity - 1;
        for (uint32_t i = 0; i < prefix; i++) {
            if (actual[i] != directory[i]) {
                print("FAIL directory or path prefix\r\n");
                ExitProcess(3);
            }
        }
        if (actual[prefix]) {
            print("FAIL directory or path terminator\r\n");
            ExitProcess(4);
        }
    }
    if (wf_windows_driver_path(1, 46656, actual, CAP) != 87 || actual[0]) {
        print("FAIL out-of-range version\r\n");
        ExitProcess(5);
    }
    if (wf_version_base36(1, 9, actual, CAP) || actual[0] != '0' || actual[1] != '1' ||
        actual[2] != '0' || actual[3] != '0' || actual[4] != '9' || actual[5]) {
        print("FAIL package version\r\n");
        ExitProcess(6);
    }
    print(sizeof(void *) == 8 ? "PASS WDF path Win32 x64\r\n" : "PASS WDF path Win32 x86\r\n");
    check_versions();
    check_preinstall();
    check_inf();
    ExitProcess(0);
}
