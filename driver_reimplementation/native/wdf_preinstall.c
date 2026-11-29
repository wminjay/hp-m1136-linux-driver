/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wdf_preinstall.h"

struct wf_preinstall_plan wf_plan_preinstall(const struct wf_version *candidate, const struct wf_version *disk,
                                            const struct wf_running_version *running, int equal_eligible)
{
    struct wf_preinstall_plan plan = {WF_INSTALL_REQUIRED, WF_REBOOT_CLEAR};
    if (!disk)
        return plan;

    enum wf_version_order installed = wf_compare_version(disk, candidate);
    if (installed == WF_VERSION_NEWER || (installed == WF_VERSION_EQUAL && equal_eligible == 1))
        plan.install = WF_INSTALL_CURRENT;
    if (installed == WF_VERSION_UNDETERMINED || (installed == WF_VERSION_EQUAL && equal_eligible < 0))
        plan.install = WF_INSTALL_UNDETERMINED;

    if (!running) {
        plan.reboot = WF_REBOOT_UNDETERMINED;
    } else if (running->state == WF_SERVICE_RUNNING) {
        enum wf_version_order loaded = wf_compare_version(&running->version, candidate);
        if (loaded == WF_VERSION_OLDER)
            plan.reboot = WF_REBOOT_REQUIRED;
        else if (loaded == WF_VERSION_UNDETERMINED)
            plan.reboot = WF_REBOOT_UNDETERMINED;
    }
    return plan;
}
