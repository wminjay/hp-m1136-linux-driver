/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wdf_preinstall.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static char manager, service, parameters, uninstall;
static struct {
    uint32_t mapping_error, manager_error, service_error, state, next_state, field_error, disk_error;
    uint32_t os_error, uninstall_error, last_error;
    struct wf_version disk, running;
    unsigned manager_open, service_open, key_open, queries, fields, os_checks, uninstall_reads;
    const uint16_t *mapped;
} fixture;

static int equal(const uint16_t *a, const uint16_t *b)
{
    while (*a && *a == *b)
        a++, b++;
    return *a == *b;
}

static void reset(void)
{
    assert(!fixture.manager_open && !fixture.service_open && !fixture.key_open);
    memset(&fixture, 0, sizeof(fixture));
    fixture.mapped = u"WdfLegacy";
    fixture.state = fixture.next_state = 4;
    fixture.disk = (struct wf_version){1, 10, 8000, 1};
    fixture.running = (struct wf_version){1, 7, 7100, 1};
}

uint32_t GetLastError(void)
{
    if (fixture.last_error)
        return fixture.last_error;
    return !fixture.manager_open ? fixture.manager_error : fixture.service_error;
}

struct wf_os_version {
    uint32_t size, major, minor, build, platform;
    uint16_t service_pack[128], sp_major, sp_minor, suite;
    uint8_t product, reserved;
};

uint64_t VerSetConditionMask(uint64_t prior, uint32_t type, uint8_t condition)
{
    assert(condition == 3);
    if (type == 2) {
        assert(!prior);
        return 24;
    }
    assert(type == 1 && prior == 24);
    return 27;
}

int VerifyVersionInfoW(struct wf_os_version *version, uint32_t type, uint64_t condition)
{
    assert(version->size == 284 && version->major == 6 && !version->minor);
    assert(type == 3 && condition == 27);
    fixture.os_checks++;
    fixture.last_error = fixture.os_error;
    return !fixture.os_error;
}

void *OpenSCManagerW(const uint16_t *machine, const uint16_t *database, uint32_t access)
{
    assert(!machine && !database && access == 1 && !fixture.manager_open);
    if (fixture.manager_error)
        return 0;
    fixture.manager_open = 1;
    return &manager;
}

void *OpenServiceW(void *handle, const uint16_t *name, uint32_t access)
{
    assert(handle == &manager && fixture.manager_open && access == 4 && !fixture.service_open);
    assert(equal(name, fixture.mapping_error ? u"Wdf01000" : fixture.mapped));
    if (fixture.service_error)
        return 0;
    fixture.service_open = 1;
    return &service;
}

int QueryServiceStatusEx(void *handle, uint32_t level, void *buffer, uint32_t bytes, uint32_t *needed)
{
    assert(handle == &service && fixture.service_open && !level && bytes == 36);
    ((uint32_t *)buffer)[1] = fixture.queries++ ? fixture.next_state : fixture.state;
    *needed = bytes;
    return 1;
}

int CloseServiceHandle(void *handle)
{
    if (handle == &service && fixture.service_open)
        fixture.service_open = 0;
    else {
        assert(handle == &manager && fixture.manager_open && !fixture.service_open);
        fixture.manager_open = 0;
    }
    return 1;
}

uint32_t RegOpenKeyExW(void *root, const uint16_t *key, uint32_t options, uint32_t access, void **out)
{
    assert(root == (void *)(intptr_t)(int32_t)0x80000002u && !options && !fixture.key_open);
    if (access == 0x20019) {
        assert(equal(key, u"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Wdf01009"));
        fixture.uninstall_reads++;
        if (fixture.uninstall_error)
            return fixture.uninstall_error;
        fixture.key_open = 1;
        *out = &uninstall;
        return 0;
    }
    assert(access == 1);
    assert(equal(key, u"System\\CurrentControlSet\\Services\\WdfLegacy\\Parameters"));
    fixture.key_open = 1;
    *out = &parameters;
    return 0;
}

uint32_t RegGetValueW(void *root, const uint16_t *key, const uint16_t *name, uint32_t flags,
                      uint32_t *type, void *data, uint32_t *bytes)
{
    assert(!type);
    if (root == &parameters) {
        static const uint16_t *const names[] = {u"MajorVersion", u"MinorVersion", u"BuildNumber"};
        uint32_t values[] = {fixture.running.major, fixture.running.minor, fixture.running.build};
        assert(!key && flags == 16 && *bytes == 4 && fixture.key_open && fixture.fields < 3);
        assert(equal(name, names[fixture.fields]));
        *(uint32_t *)data = values[fixture.fields++];
        return fixture.fields == 3 ? fixture.field_error : 0;
    }
    assert(root == (void *)(intptr_t)(int32_t)0x80000002u && flags == 2 && *bytes == 40);
    assert(equal(key, u"System\\CurrentControlSet\\Control\\Wdf\\Kmdf\\KmdfLibrary\\Versions\\1"));
    assert(equal(name, u"Service"));
    if (fixture.mapping_error)
        return fixture.mapping_error;
    uint16_t *output = data;
    unsigned i = 0;
    do {
        output[i] = fixture.mapped[i];
    } while (fixture.mapped[i++]);
    *bytes = 2 * i;
    return 0;
}

uint32_t RegCloseKey(void *key)
{
    assert((key == &parameters || key == &uninstall) && fixture.key_open);
    fixture.key_open = 0;
    return 0;
}

uint32_t wf_windows_installed_version(uint32_t major, uint32_t minor, struct wf_version *output)
{
    assert(major == 1 && minor == 9);
    if (!fixture.disk_error)
        *output = fixture.disk;
    return fixture.disk_error;
}

int main(void)
{
    const struct wf_version target = {1, 9, 7600, 1};
    struct wf_running_version observed;
    struct wf_preinstall_plan plan;

    reset();
    assert(wf_windows_running_version(&observed) == 0 && observed.state == WF_SERVICE_RUNNING);
    assert(observed.version.build_known && observed.version.build == 7100 && fixture.queries == 2);
    reset();
    fixture.mapping_error = 2;
    fixture.service_error = 1060;
    assert(wf_windows_running_version(&observed) == 0 && observed.state == WF_SERVICE_ABSENT);
    reset();
    fixture.mapping_error = 2;
    fixture.state = 1;
    assert(wf_windows_running_version(&observed) == 0 && observed.state == WF_SERVICE_STOPPED && !fixture.fields);
    reset();
    fixture.next_state = 1;
    assert(wf_windows_running_version(&observed) == 170 && observed.state == WF_SERVICE_STOPPED);
    reset();
    fixture.state = 2;
    assert(wf_windows_running_version(&observed) == 170 && !fixture.fields);
    reset();
    fixture.field_error = 2;
    assert(wf_windows_running_version(&observed) == 2 && observed.state == WF_SERVICE_STOPPED && fixture.queries == 1);
    reset();
    fixture.mapped = u"WdfX\\Other";
    assert(wf_windows_running_version(&observed) == 13 && !fixture.queries);
    reset();
    fixture.manager_error = 5;
    assert(wf_windows_running_version(&observed) == 5);
    reset();
    fixture.service_error = 5;
    assert(wf_windows_running_version(&observed) == 5);

    reset();
    assert(wf_windows_assess_preinstall(&target, -1, &plan) == 0);
    assert(plan.install == WF_INSTALL_CURRENT && plan.reboot == WF_REBOOT_REQUIRED);
    assert(!fixture.os_checks && !fixture.uninstall_reads);
    reset();
    fixture.disk_error = 13;
    assert(wf_windows_assess_preinstall(&target, -1, &plan) == 13 && !fixture.queries);
    assert(plan.install == WF_INSTALL_CURRENT && plan.reboot == WF_REBOOT_REQUIRED);
    reset();
    fixture.disk_error = 2;
    assert(wf_windows_assess_preinstall(&target, -1, &plan) == 0 && !fixture.queries);
    assert(plan.install == WF_INSTALL_REQUIRED && plan.reboot == WF_REBOOT_CLEAR);

    reset();
    fixture.disk = target;
    fixture.state = 1;
    assert(wf_windows_assess_preinstall(&target, -1, &plan) == 0);
    assert(plan.install == WF_INSTALL_CURRENT && plan.reboot == WF_REBOOT_CLEAR);
    assert(fixture.os_checks == 1 && !fixture.uninstall_reads);

    reset();
    fixture.disk = target;
    fixture.service_error = 1060;
    assert(wf_windows_assess_preinstall(&target, -1, &plan) == 0);
    assert(plan.install == WF_INSTALL_REQUIRED && plan.reboot == WF_REBOOT_CLEAR);
    assert(fixture.os_checks == 1 && !fixture.uninstall_reads);

    reset();
    fixture.disk = target;
    fixture.disk.build_known = 0;
    assert(wf_windows_assess_preinstall(&target, -1, &plan) == 0);
    assert(plan.install == WF_INSTALL_UNDETERMINED && plan.reboot == WF_REBOOT_REQUIRED);
    assert(!fixture.os_checks && !fixture.uninstall_reads);

    const uint32_t entry_status[] = {0, 2, 3, 5};
    for (unsigned i = 0; i < sizeof(entry_status) / sizeof(*entry_status); i++) {
        reset();
        fixture.disk = target;
        fixture.os_error = 1150;
        fixture.uninstall_error = entry_status[i];
        plan = (struct wf_preinstall_plan){WF_INSTALL_UNDETERMINED, WF_REBOOT_UNDETERMINED};
        assert(wf_windows_assess_preinstall(&target, -1, &plan) == (i == 3 ? 5 : 0));
        assert(fixture.os_checks == 1 && fixture.uninstall_reads == 1);
        assert(plan.install == (i == 0 ? WF_INSTALL_CURRENT : i == 3 ? WF_INSTALL_UNDETERMINED : WF_INSTALL_REQUIRED));
        assert(plan.reboot == (i == 3 ? WF_REBOOT_UNDETERMINED : WF_REBOOT_REQUIRED));
    }
    reset();
    fixture.disk = target;
    fixture.os_error = 1150;
    fixture.service_error = 1060;
    assert(wf_windows_assess_preinstall(&target, -1, &plan) == 0);
    assert(plan.install == WF_INSTALL_REQUIRED && plan.reboot == WF_REBOOT_CLEAR);
    assert(fixture.os_checks == 1 && fixture.uninstall_reads == 1);

    reset();
    fixture.disk = target;
    fixture.os_error = 87;
    plan = (struct wf_preinstall_plan){WF_INSTALL_UNDETERMINED, WF_REBOOT_UNDETERMINED};
    assert(wf_windows_assess_preinstall(&target, -1, &plan) == 87);
    assert(plan.install == WF_INSTALL_UNDETERMINED && !fixture.uninstall_reads);
    reset();
    fixture.disk = target;
    fixture.os_error = 87;
    assert(wf_windows_assess_preinstall(&target, 0, &plan) == 0);
    assert(!fixture.os_checks && plan.install == WF_INSTALL_REQUIRED);

    const struct wf_running_version stopped = {WF_SERVICE_STOPPED, {0}};
    const struct wf_running_version partial = {WF_SERVICE_RUNNING, {1, 9, 0, 0}};
    plan = wf_plan_preinstall(&target, &target, &stopped, -1);
    assert(plan.install == WF_INSTALL_UNDETERMINED && plan.reboot == WF_REBOOT_CLEAR);
    plan = wf_plan_preinstall(&target, &target, &partial, 0);
    assert(plan.install == WF_INSTALL_REQUIRED && plan.reboot == WF_REBOOT_UNDETERMINED);
    plan = wf_plan_preinstall(&target, &target, 0, 1);
    assert(plan.install == WF_INSTALL_CURRENT && plan.reboot == WF_REBOOT_UNDETERMINED);
    puts("KMDF preinstall state scenarios passed");
}
