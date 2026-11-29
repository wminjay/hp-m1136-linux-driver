/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_WDF_PATH_H
#define M1136_WDF_PATH_H
#include <stdint.h>

/* Capacities are in UTF-16 code units including the terminator. A directory
 * provider returns the Win32 character count and supplies last_error on zero. */
typedef uint32_t (*wf_directory_query)(uint16_t *output, uint32_t capacity, uint32_t *last_error);

int wf_path_is_absolute(const uint16_t *path);
uint32_t wf_version_base36(uint32_t major, uint32_t minor, uint16_t *output, uint32_t capacity);
uint32_t wf_driver_base_name(const uint16_t *version, uint16_t *output, uint32_t capacity);
uint32_t wf_drivers_directory(uint16_t *output, uint32_t capacity, wf_directory_query query);
uint32_t wf_driver_path(uint32_t major, uint32_t minor, uint16_t *output, uint32_t capacity,
                        wf_directory_query query);
uint32_t wf_windows_driver_path(uint32_t major, uint32_t minor, uint16_t *output, uint32_t capacity);
#endif
