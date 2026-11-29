/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WDF_PREINSTALL_H
#define M1136_WDF_PREINSTALL_H
#include "wdf_version.h"

enum wf_service_state {
    WF_SERVICE_ABSENT,
    WF_SERVICE_STOPPED,
    WF_SERVICE_RUNNING,
};

struct wf_running_version {
    enum wf_service_state state;
    struct wf_version version;
};

enum wf_install_action {
    WF_INSTALL_UNDETERMINED,
    WF_INSTALL_REQUIRED,
    WF_INSTALL_CURRENT,
};

enum wf_reboot_action {
    WF_REBOOT_UNDETERMINED,
    WF_REBOOT_CLEAR,
    WF_REBOOT_REQUIRED,
};

struct wf_preinstall_plan {
    enum wf_install_action install;
    enum wf_reboot_action reboot;
};

/* candidate is required. A null disk means confirmed absent. A null running
 * observation means unreadable. equal_eligible is -1 for unknown, 0 or 1. */
struct wf_preinstall_plan wf_plan_preinstall(const struct wf_version *candidate, const struct wf_version *disk,
                                            const struct wf_running_version *running, int equal_eligible);

/* Read the KMDF major-1 service mapping and service parameters on the local
 * machine. Failure preserves output and returns a Win32 status. */
uint32_t wf_windows_running_version(struct wf_running_version *output);
/* With equal_eligible = -1, check the service and legacy uninstall entry as
 * needed when the disk and candidate versions are identical. */
uint32_t wf_windows_assess_preinstall(const struct wf_version *candidate, int equal_eligible,
                                     struct wf_preinstall_plan *plan);
/* Resolve the native install section and read one selected KMDF service.
 * INF requirements declare major.minor. A build is supplied by the candidate. */
uint32_t wf_windows_inf_version(const uint16_t *path, const uint16_t *install_section,
                               const uint16_t *service, struct wf_version *required);
uint32_t wf_windows_assess_inf(const uint16_t *path, const uint16_t *install_section,
                              const uint16_t *service, const struct wf_version *candidate,
                              int equal_eligible, struct wf_preinstall_plan *plan);
/* Obtain the INF and DDInstall section from the caller's selected SetupAPI
 * driver. device is an SP_DEVINFO_DATA pointer or null for the class list. */
uint32_t wf_windows_assess_selected_driver(void *device_set, void *device, const uint16_t *service,
                                           const struct wf_version *candidate, int equal_eligible,
                                           struct wf_preinstall_plan *plan);
/* Restrict the device's compatible list to a single INF in the caller's
 * private SetupAPI set. Leave a selection only if the assessment succeeds. */
uint32_t wf_windows_assess_device_inf(void *device_set, void *device, const uint16_t *path,
                                     const uint16_t *service, const struct wf_version *candidate,
                                     struct wf_preinstall_plan *plan);
#endif
