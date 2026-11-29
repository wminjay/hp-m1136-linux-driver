/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "wdf_version.h"

static int decimal(const uint16_t **cursor, const uint16_t *end, uint32_t *value)
{
    const uint16_t *p = *cursor;
    if (p == end || *p < '0' || *p > '9')
        return 0;
    uint32_t result = 0;
    do {
        uint32_t digit = *p++ - '0';
        if (result > (UINT32_MAX - digit) / 10)
            return 0;
        result = 10 * result + digit;
    } while (p < end && *p >= '0' && *p <= '9');
    *value = result;
    *cursor = p;
    return 1;
}

static int text_version(const uint16_t *text, uint32_t units, struct wf_version *result)
{
    if (!text || !units || units >= 15)
        return 0;
    const uint16_t *end = text + units;
    return decimal(&text, end, &result->major) && text < end && *text++ == '.' &&
        decimal(&text, end, &result->minor) && text == end;
}

static uint32_t read_le32(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

uint32_t wf_decode_version(const uint16_t *text, uint32_t units, const unsigned char *binary,
                           uint32_t bytes, struct wf_version *version)
{
    if (!version)
        return 87;
    struct wf_version parsed = {0};
    int has_text = text_version(text, units, &parsed);
    if (binary && bytes == 12) {
        struct wf_version packed = {read_le32(binary), read_le32(binary + 4), read_le32(binary + 8), 1};
        if (has_text && (parsed.major != packed.major || parsed.minor != packed.minor))
            return 13;
        *version = packed;
        return 0;
    }
    if (!has_text)
        return 13;
    *version = parsed;
    return 0;
}

enum wf_version_order wf_compare_version(const struct wf_version *left, const struct wf_version *right)
{
    if (left->major != right->major)
        return left->major < right->major ? WF_VERSION_OLDER : WF_VERSION_NEWER;
    if (left->minor != right->minor)
        return left->minor < right->minor ? WF_VERSION_OLDER : WF_VERSION_NEWER;
    if (!left->build_known || !right->build_known)
        return WF_VERSION_UNDETERMINED;
    if (left->build != right->build)
        return left->build < right->build ? WF_VERSION_OLDER : WF_VERSION_NEWER;
    return WF_VERSION_EQUAL;
}
