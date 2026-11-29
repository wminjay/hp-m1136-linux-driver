/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Submit one synthetic job through the installed driver and a local file port. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winspool.h>
#include <stddef.h>

static const wchar_t queue_name[] = L"M1136 GDI Validation";
static const wchar_t port_name[] = L"C:\\M1136-GDI-Lab\\collated.zjs";

static int equal(const wchar_t *left, const wchar_t *right) {
    return left && CompareStringOrdinal(left, -1, right, -1, TRUE) == CSTR_EQUAL;
}

static void report(const char *stage, DWORD code) {
    char line[128];
    static const char digits[] = "0123456789abcdef";
    DWORD length = 0, written;
    while (*stage) line[length++] = *stage++;
    line[length++] = ' ';
    line[length++] = '0';
    line[length++] = 'x';
    for (int shift = 28; shift >= 0; shift -= 4)
        line[length++] = digits[(code >> shift) & 15];
    line[length++] = '\n';
    WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), line, length, &written, NULL);
}

static BOOL valid_queue(HANDLE printer, HANDLE heap) {
    DWORD size = 0;
    if (GetPrinterW(printer, 2, NULL, 0, &size) || GetLastError() != ERROR_INSUFFICIENT_BUFFER ||
        size < sizeof(PRINTER_INFO_2W) || size > 1024 * 1024) return FALSE;
    PRINTER_INFO_2W *info = HeapAlloc(heap, 0, size);
    if (!info) return FALSE;
    BOOL valid = GetPrinterW(printer, 2, (BYTE *)info, size, &size) &&
        equal(info->pDriverName, L"M1136 Independent Print") && equal(info->pPortName, port_name) &&
        equal(info->pPrintProcessor, L"M1136Imf") && equal(info->pDatatype, L"IMF") &&
        !(info->Attributes & PRINTER_ATTRIBUTE_DIRECT);
    HeapFree(heap, 0, info);
    return valid;
}

static BOOL draw_page(HDC dc, int width, int height, int page) {
    if (!PatBlt(dc, 0, 0, width, height, WHITENESS)) return FALSE;
    /* One, two or three black marks, distinct after monochrome conversion. */
    for (int mark = 0; mark < page; mark++)
        if (!PatBlt(dc, (2 + mark * 3) * (width / 16), height / 8,
                    width / 8, height / 8, BLACKNESS)) return FALSE;
    return TRUE;
}

static int submit(void) {
    HANDLE printer = NULL, heap = GetProcessHeap();
    DEVMODEW *mode = NULL;
    HDC dc = NULL;
    int result = 1, job = 0;
    const char *stage = "OpenPrinterW";
    if (!OpenPrinterW((LPWSTR)queue_name, &printer, NULL)) goto done;
    stage = "Validate test queue and port";
    if (!valid_queue(printer, heap)) goto done;
    stage = "Require an unused capture path";
    if (GetFileAttributesW(port_name) != INVALID_FILE_ATTRIBUTES || GetLastError() != ERROR_FILE_NOT_FOUND) goto done;
    stage = "DC_COLLATE";
    if (DeviceCapabilitiesW(queue_name, port_name, DC_COLLATE, NULL, NULL) != 1) goto done;
    stage = "DocumentPropertiesW size";
    LONG bytes = DocumentPropertiesW(NULL, printer, (LPWSTR)queue_name, NULL, NULL, 0);
    if (bytes < (LONG)sizeof(DEVMODEW) || bytes > 64 * 1024) goto done;
    stage = "Allocate DEVMODEW";
    mode = HeapAlloc(heap, HEAP_ZERO_MEMORY, (SIZE_T)bytes);
    if (!mode) goto done;
    stage = "DocumentPropertiesW default";
    if (DocumentPropertiesW(NULL, printer, (LPWSTR)queue_name, mode, NULL, DM_OUT_BUFFER) != IDOK ||
        mode->dmSize < offsetof(DEVMODEW, dmCollate) + sizeof(mode->dmCollate) ||
        mode->dmSize + mode->dmDriverExtra > bytes) goto done;
    const DWORD fields = DM_ORIENTATION | DM_PAPERSIZE | DM_COPIES | DM_COLLATE;
    mode->dmFields |= fields;
    mode->dmOrientation = DMORIENT_PORTRAIT;
    mode->dmPaperSize = DMPAPER_A4;
    mode->dmCopies = 2;
    mode->dmCollate = DMCOLLATE_TRUE;
    stage = "DocumentPropertiesW merge";
    if (DocumentPropertiesW(NULL, printer, (LPWSTR)queue_name, mode, mode, DM_OUT_BUFFER | DM_IN_BUFFER) != IDOK ||
        (mode->dmFields & fields) != fields || mode->dmOrientation != DMORIENT_PORTRAIT || mode->dmPaperSize != DMPAPER_A4 ||
        mode->dmCopies != 2 || mode->dmCollate != DMCOLLATE_TRUE) goto done;
    stage = "CreateDCW";
    dc = CreateDCW(NULL, queue_name, NULL, mode);
    if (!dc) goto done;
    stage = "GetDeviceCaps geometry";
    int width = GetDeviceCaps(dc, HORZRES), height = GetDeviceCaps(dc, VERTRES);
    if (width < 32 || height < 32 || width >= height || width > 65535 || height > 65535) goto done;
    report("HORZRES", (DWORD)width);
    report("VERTRES", (DWORD)height);
    const DOCINFOW info = {sizeof(info), L"M1136 Collate Validation", NULL, NULL, 0};
    stage = "StartDocW";
    job = StartDocW(dc, &info);
    if (job <= 0) goto done;
    report("JOB_ID", (DWORD)job);
    for (int page = 1; page <= 3; page++) {
        stage = "StartPage";
        if (StartPage(dc) <= 0) goto done;
        stage = "Draw page";
        if (!draw_page(dc, width, height, page)) goto done;
        stage = "EndPage";
        if (EndPage(dc) <= 0) goto done;
    }
    stage = "EndDoc";
    if (EndDoc(dc) <= 0) goto done;
    result = 0;
    job = 0;

done:
    if (result) report(stage, GetLastError());
    else report("GDI_SUBMITTED", 3);
    if (job > 0) AbortDoc(dc);
    if (dc) DeleteDC(dc);
    if (mode) HeapFree(heap, 0, mode);
    if (printer) ClosePrinter(printer);
    return result;
}

void print_spooler_gdi_main(void) {
    ExitProcess((UINT)submit());
}
