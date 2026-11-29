/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wdf_path.h"

enum {
    WF_INVALID_DATA = 13,
    WF_INVALID_PARAMETER = 87,
    WF_BUFFER_OVERFLOW = 111,
    WF_INSUFFICIENT_BUFFER = 122,
};

int wf_path_is_absolute(const uint16_t *path)
{
    if (!path || !path[0])
        return 0;
    uint16_t first = path[0] | 0x20;
    return ((first >= 'a' && first <= 'z') && path[1] == ':' && path[2] == '\\') ||
        (path[0] == '\\' && path[1] == '\\');
}

static int append(uint16_t *output, uint32_t capacity, const uint16_t *suffix)
{
    uint32_t used = 0;
    while (used < capacity && output[used])
        used++;
    if (used == capacity)
        return 0;
    while (*suffix && used < capacity - 1)
        output[used++] = *suffix++;
    output[used] = 0;
    return !*suffix;
}

static int fits_strsafe(uint32_t capacity)
{
    return capacity && capacity <= INT32_MAX;
}

static void base36(uint32_t value, unsigned minimum, uint16_t output[8])
{
    static const uint16_t digits[] = u"0123456789abcdefghijklmnopqrstuvwxyz";
    uint16_t reversed[7];
    unsigned count = 0;
    do {
        reversed[count++] = digits[value % 36];
        value /= 36;
    } while (value);
    while (count < minimum)
        reversed[count++] = '0';
    for (unsigned i = 0; i < count; i++)
        output[i] = reversed[count - i - 1];
    output[count] = 0;
}

uint32_t wf_version_base36(uint32_t major, uint32_t minor, uint16_t *output, uint32_t capacity)
{
    if (!output || !capacity)
        return WF_BUFFER_OVERFLOW;
    output[0] = 0;
    uint16_t text[8];
    base36(major, 2, text);
    if (!fits_strsafe(capacity) || !append(output, capacity, text))
        return WF_BUFFER_OVERFLOW;
    if (minor >= 36 * 36 * 36)
        return WF_INVALID_PARAMETER;
    base36(minor, 3, text);
    return append(output, capacity, text) ? 0 : WF_BUFFER_OVERFLOW;
}

uint32_t wf_driver_base_name(const uint16_t *version, uint16_t *output, uint32_t capacity)
{
    if (!output || !capacity || !version)
        return WF_INVALID_PARAMETER;
    output[0] = 0;
    uint16_t name[9] = u"wdf";
    uint32_t end = 3;
    while (end < 5 && *version)
        name[end++] = *version++;
    for (unsigned i = 0; i < 3; i++)
        name[end++] = '0';
    return fits_strsafe(capacity) && append(output, capacity, name) ? 0 : WF_BUFFER_OVERFLOW;
}

uint32_t wf_drivers_directory(uint16_t *output, uint32_t capacity, wf_directory_query query)
{
    if (!output)
        return WF_INVALID_DATA;
    if (!query || !fits_strsafe(capacity))
        return WF_INSUFFICIENT_BUFFER;
    uint32_t last_error = 0;
    uint32_t count = query(output, capacity, &last_error);
    if (!count)
        return last_error;
    if (count >= capacity) {
        output[0] = 0;
        return WF_INSUFFICIENT_BUFFER;
    }
    return append(output, capacity, u"\\system32\\drivers\\") ? 0 : WF_INSUFFICIENT_BUFFER;
}

uint32_t wf_driver_path(uint32_t major, uint32_t minor, uint16_t *output, uint32_t capacity,
                        wf_directory_query query)
{
    if (!output || !capacity)
        return WF_INVALID_PARAMETER;
    output[0] = 0;
    uint16_t version[15], name[13];
    uint32_t result = wf_version_base36(major, minor, version, 15);
    if (result)
        return result;
    result = wf_driver_base_name(version, name, 13);
    if (result)
        return result;
    if (!append(name, 13, u".sys"))
        return WF_BUFFER_OVERFLOW;
    result = wf_drivers_directory(output, capacity, query);
    if (result)
        return result;
    return append(output, capacity, name) ? 0 : WF_BUFFER_OVERFLOW;
}
