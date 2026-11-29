/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wdf_preinstall.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static char manager, service, parameters;
static struct {
    uint32_t mapping_error, manager_error, service_error, state, next_state, field_error, disk_error;
    struct wf_version disk, running;
    unsigned manager_open, service_open, key_open, queries, fields;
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
    return !fixture.manager_open ? fixture.manager_error : fixture.service_error;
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
    assert(root == (void *)(intptr_t)(int32_t)0x80000002u && !options && access == 1 && !fixture.key_open);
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
    assert(key == &parameters && fixture.key_open);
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
    reset();
    fixture.disk_error = 13;
    assert(wf_windows_assess_preinstall(&target, -1, &plan) == 13 && !fixture.queries);
    assert(plan.install == WF_INSTALL_CURRENT && plan.reboot == WF_REBOOT_REQUIRED);
    reset();
    fixture.disk_error = 2;
    assert(wf_windows_assess_preinstall(&target, -1, &plan) == 0 && !fixture.queries);
    assert(plan.install == WF_INSTALL_REQUIRED && plan.reboot == WF_REBOOT_CLEAR);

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
