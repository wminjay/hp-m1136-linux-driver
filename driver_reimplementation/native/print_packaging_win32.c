/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "print_packaging_win32.h"
#include <limits.h>

#if defined(_WIN32)
#define PM_IMPORT __declspec(dllimport)
#define PM_CALL __stdcall
#else
#define PM_IMPORT
#define PM_CALL
#endif

PM_IMPORT void *PM_CALL LocalAlloc(uint32_t, size_t);
PM_IMPORT void *PM_CALL LocalFree(void *);
PM_IMPORT void *PM_CALL GetProcessHeap(void);
PM_IMPORT void *PM_CALL HeapAlloc(void *, uint32_t, size_t);
PM_IMPORT int PM_CALL HeapFree(void *, uint32_t, void *);
PM_IMPORT int PM_CALL MultiByteToWideChar(uint32_t, uint32_t, const char *, int,
                                         uint16_t *, int);
PM_IMPORT int PM_CALL WideCharToMultiByte(uint32_t, uint32_t, const uint16_t *, int,
                                         char *, int, const char *, int *);

enum { PM_LPTR = 0x40, PM_HEAP_ZERO_MEMORY = 8, PM_CP_ACP = 0 };

_Static_assert(offsetof(struct pm_create_dc, device) == sizeof(void *),
               "DOCEVENT_CREATEDCPRE device offset");
_Static_assert(offsetof(struct pm_create_dc, mode) == 2 * sizeof(void *),
               "DOCEVENT_CREATEDCPRE DEVMODE offset");
_Static_assert(offsetof(struct pm_create_dc, information_dc) == 3 * sizeof(void *),
               "DOCEVENT_CREATEDCPRE BOOL offset");
_Static_assert(sizeof(struct pm_create_dc) == 4 * sizeof(void *),
               "DOCEVENT_CREATEDCPRE size");

static unsigned char *allocate(void *context, uint32_t kind, uint32_t size) {
    (void)context;
    if (kind == PM_LOCAL)
        return LocalAlloc(PM_LPTR, size);
    return HeapAlloc(GetProcessHeap(), PM_HEAP_ZERO_MEMORY, size);
}

static uint32_t release(void *context, uint32_t kind, unsigned char *data) {
    (void)context;
    if (kind == PM_LOCAL)
        return LocalFree(data) == NULL;
    return HeapFree(GetProcessHeap(), 0, data) != 0;
}

uint32_t pm_win32_text(void *context, uint32_t to_wide,
                       const unsigned char *source, uint32_t available,
                       unsigned char *target, uint32_t capacity) {
    (void)context;
    if (!source || !target || !capacity || capacity > INT_MAX)
        return 0;
    unsigned int unit = to_wide ? 1 : 2;
    for (uint32_t i = 0; i < available / unit; ++i) {
        const unsigned char *character = source + i * unit;
        if (character[0] || (unit == 2 && character[1]))
            continue;
        if (to_wide)
            return MultiByteToWideChar(PM_CP_ACP, 0, (const char *)source, -1,
                                       (uint16_t *)target, (int)capacity);
        return WideCharToMultiByte(PM_CP_ACP, 0, (const uint16_t *)source, -1,
                                   (char *)target, (int)capacity, NULL, NULL);
    }
    return 0;
}

static uint32_t mode_size(const unsigned char *mode) {
    if (!mode || mode == (const unsigned char *)(uintptr_t)2)
        return 0;
    uint32_t size = mode[68] | (uint32_t)mode[69] << 8;
    uint32_t extra = mode[70] | (uint32_t)mode[71] << 8;
    return size + extra;
}

int32_t pm_win32_document_event(const struct pm_win32_printer *printer,
                               int32_t event, uint32_t input_bytes,
                               const void *input, void *output) {
    struct pm_request request = {.event = (uint32_t)event};
    struct pm_services services = {
        .allocate = allocate, .release = release, .text = pm_win32_text
    };
    switch (event) {
    case PM_CREATE_DC_POST:
    case PM_RESET_DC_POST:
        if (input && input_bytes < sizeof(request.mode))
            return 0;
        request.mode = input ? *(unsigned char *const *)input : NULL;
        return pm_event(&request, &services, NULL);
    case PM_CREATE_DC_PRE:
        if (input_bytes >= sizeof(struct pm_create_dc)) {
            if (!input)
                return 0;
            const struct pm_create_dc *create = input;
            if (create->reserved)
                return 0;
            /* pm_event expects the fixed 32-bit reference structure length. */
            request.input_bytes = 16;
            request.driver_name = create->device;
            request.mode = create->mode;
        }
        break;
    case PM_RESET_DC_PRE:
        if (!input || input_bytes < sizeof(request.mode))
            return 0;
        request.mode = *(unsigned char *const *)input;
        break;
    default:
        return 0;
    }
    if (!printer || !output)
        return 0;
    request.mode_bytes = mode_size(request.mode);
    services.context = printer->context;
    services.parameters = printer->parameters;
    services.defaults = printer->defaults;
    services.begin = printer->begin;
    services.end = printer->end;
    struct pm_buffer packed;
    if (!pm_event(&request, &services, &packed))
        return 0;
    *(unsigned char **)output = packed.data;
    return 1;
}
