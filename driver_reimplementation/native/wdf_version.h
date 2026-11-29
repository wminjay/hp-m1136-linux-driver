/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WDF_VERSION_H
#define M1136_WDF_VERSION_H
#include <stdint.h>

struct wf_version {
    uint32_t major, minor, build;
    int build_known;
};

enum wf_version_order {
    WF_VERSION_OLDER = -1,
    WF_VERSION_EQUAL = 0,
    WF_VERSION_NEWER = 1,
    WF_VERSION_UNDETERMINED = 2,
};

/* String resource 100 and KMDF_VERSION_RC, with lengths in WCHARs and bytes.
 * Return Win32 ERROR_INVALID_DATA or ERROR_INVALID_PARAMETER on failure. */
uint32_t wf_decode_version(const uint16_t *text, uint32_t units, const unsigned char *binary,
                           uint32_t bytes, struct wf_version *version);
enum wf_version_order wf_compare_version(const struct wf_version *left, const struct wf_version *right);

/* Read resources from a drive-qualified or UNC path, without running its code. */
uint32_t wf_windows_version_from_file(const uint16_t *path, struct wf_version *version);
uint32_t wf_windows_installed_version(uint32_t major, uint32_t minor, struct wf_version *version);
#endif
