/* SPDX-License-Identifier: GPL-2.0-or-later */
#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#include <Windows.h>
#include <objbase.h>
#include "driver_reimplementation/native/image_filter_identity.h"
#include "driver_reimplementation/native/wia_identity.h"

static const GUID unknown_iid = {0, 0, 0, {0xc0, 0, 0, 0, 0, 0, 0, 0x46}};
static const GUID driver_clsid = WC_CLASS_INITIALIZER;
static const GUID filter_clsid = IFC_SCAN_CLASS_INITIALIZER;

static void report(const char *name, HRESULT status)
{
    static const char digits[] = "0123456789ABCDEF";
    char line[48];
    DWORD count = 0, written;
    while (*name)
        line[count++] = *name++;
    for (DWORD shift = 32; shift; shift -= 4)
        line[count++] = digits[((DWORD)status >> (shift - 4)) & 15];
    line[count++] = '\r';
    line[count++] = '\n';
    if (!WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), line, count, &written, NULL) || written != count)
        ExitProcess(2);
}

static BOOL activate(const GUID *clsid, const char *name)
{
    IUnknown *instance = NULL;
    HRESULT status = CoCreateInstance(clsid, NULL, CLSCTX_INPROC_SERVER, &unknown_iid, (void **)&instance);
    if (SUCCEEDED(status) && !instance)
        status = E_UNEXPECTED;
    if (instance)
        IUnknown_Release(instance);
    report(name, status);
    return status == S_OK;
}

void wiaPnpComMain(void)
{
    HRESULT status = CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    if (FAILED(status)) {
        report("CoInitializeEx=0x", status);
        ExitProcess(1);
    }
    BOOL driver = activate(&driver_clsid, "WIA=0x");
    BOOL filter = activate(&filter_clsid, "Filter=0x");
    CoUninitialize();
    ExitProcess(driver && filter ? 0 : 1);
}
