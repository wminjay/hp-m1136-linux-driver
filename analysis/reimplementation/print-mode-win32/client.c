/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_packaging_win32.h"

__declspec(dllimport) uint32_t __stdcall GetACP(void);
int printf(const char *, ...);
_Noreturn void exit(int);

enum { PUBLIC_BYTES = 220, PRIVATE_BYTES = 820, MODE_BYTES = 1040 };

static const struct pc_source configuration;
static unsigned char mode[MODE_BYTES];
static unsigned calls;

static void write_u16(unsigned char *p, uint32_t value) {
    p[0] = (unsigned char)value;
    p[1] = (unsigned char)(value >> 8);
}

static uint32_t read_u16(const unsigned char *p) {
    return p[0] | (uint32_t)p[1] << 8;
}

/* The Windows APIs and pm_event are real. These two callbacks isolate the
 * incomplete printer profile/configuration provider from this smoke test. */
uint32_t gm_confirm(const unsigned char *data, uint32_t bytes, uint32_t layout) {
    return data == mode && bytes == MODE_BYTES && layout == PP_UNICODE;
}

uint32_t pc_build(unsigned char *data, uint32_t capacity, const struct pc_source *profile) {
    if (profile != &configuration || capacity != PM_SCRATCH_BYTES ||
        read_u16(data + 36) != PUBLIC_BYTES - 64 || read_u16(data + 38) != PRIVATE_BYTES ||
        data[0] != 'L' || data[70] != 'A')
        return 0;
    write_u16(data + MODE_BYTES - 64 + 4, PC_IMAGE_BYTES);
    data[MODE_BYTES - 64 + PC_IMAGE_BYTES - 1] = 0x5a;
    ++calls;
    return 1;
}

static int check(const unsigned char *output) {
    return output && read_u16(output + 2) == 0x00e9 &&
           read_u16(output + 68) == PUBLIC_BYTES &&
           read_u16(output + 70) == PRIVATE_BYTES + PC_IMAGE_BYTES &&
           read_u16(output + PUBLIC_BYTES + 0x174) == PRIVATE_BYTES &&
           output[MODE_BYTES + PC_IMAGE_BYTES - 1] == 0x5a;
}

void packaging_main(void) {
    uint32_t code_page = GetACP();
    if (code_page != 1252 && code_page != 65001)
        exit(10);
    mode[0] = 'L';
    mode[2] = 0xe9;
    mode[62] = 'x';
    mode[102] = 'A';
    mode[164] = 'x';
    write_u16(mode + 64, 0x400);
    write_u16(mode + 68, PUBLIC_BYTES);
    write_u16(mode + 70, PRIVATE_BYTES);
    const struct pm_win32_printer printer = {.parameters = &configuration};
    const struct pm_create_dc create = {.mode = mode};
    unsigned char *output = NULL;
    if (!pm_win32_document_event(&printer, PM_CREATE_DC_PRE, sizeof(create), &create, &output) ||
        !check(output) || mode[62] || mode[164])
        exit(11);
    if (!pm_win32_document_event(NULL, PM_CREATE_DC_POST, sizeof(output), &output, NULL))
        exit(12);
    output = NULL;
    unsigned char *input = mode;
    if (!pm_win32_document_event(&printer, PM_RESET_DC_PRE, sizeof(input), &input, &output) ||
        !check(output))
        exit(13);
    if (!pm_win32_document_event(NULL, PM_RESET_DC_POST, sizeof(output), &output, NULL))
        exit(14);
    printf("{\"result\":\"passed\",\"ACP\":%u,\"creates\":1,\"resets\":1,\"post_events\":2,\"contexts\":%u}\n",
           code_page, calls);
    exit(calls == 2 ? 0 : 15);
}
