/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "status_ews_win32.h"

static const uint16_t queue_name[] = u"M1136 USB fixture queue";
static const uint16_t present_port[] = u"USB001";
static const uint16_t absent_port[] = u"USB999";
static const uint16_t *queue_port;
static int queue_open;

static int equal(const uint16_t *a, const uint16_t *b)
{
    while (*a && *a == *b) {
        ++a;
        ++b;
    }
    return *a == *b;
}

static int LM_CALL open_queue(const uint16_t *name, void **handle, void *defaults)
{
    if (queue_open || defaults || !equal(name, queue_name)) {
        SetLastError(87);
        return 0;
    }
    queue_open = 1;
    *handle = &queue_open;
    return 1;
}

static int LM_CALL query_queue(void *handle, uint32_t level, void *buffer,
                               uint32_t capacity, uint32_t *required)
{
    if (handle != &queue_open || !queue_open || level != 2) {
        SetLastError(87);
        return 0;
    }
    *required = sizeof(struct lmn_printer2) + sizeof(present_port);
    if (capacity < *required) {
        SetLastError(122);
        return 0;
    }
    struct lmn_printer2 *info = buffer;
    uint16_t *port = (uint16_t *)(info + 1);
    info->port = port;
    for (size_t i = 0; i < sizeof(present_port) / sizeof(*port); ++i)
        port[i] = queue_port[i];
    return 1;
}

static int LM_CALL close_queue(void *handle)
{
    if (handle != &queue_open || !queue_open) {
        SetLastError(6);
        return 0;
    }
    queue_open = 0;
    return 1;
}

// Only this probe replaces the spooler imports. SetupAPI, CfgMgr32, the
// registry, named mutexes and device I/O use real Windows implementations.
#ifdef _M_IX86
#define QUEUE_IMPORT(name, bytes) __asm__("__imp__" #name "@" #bytes)
#else
#define QUEUE_IMPORT(name, bytes) __asm__("__imp_" #name)
#endif
int (LM_CALL *const queue_open_import)(const uint16_t *, void **, void *)
    QUEUE_IMPORT(OpenPrinterW, 12) = open_queue;
int (LM_CALL *const queue_query_import)(void *, uint32_t, void *, uint32_t, uint32_t *)
    QUEUE_IMPORT(GetPrinterW, 20) = query_queue;
int (LM_CALL *const queue_close_import)(void *)
    QUEUE_IMPORT(ClosePrinter, 4) = close_queue;

uint32_t exercise_queue_topology(const uint16_t *expected_path,
                                 void (*report)(const char *, uint32_t))
{
    static struct nsw_state accepted, rejected;
    static struct nse_exchange response, rejected_exchange;
    queue_port = absent_port;
    int result = nsw_run(&rejected, queue_name, &rejected_exchange, NSE_SERIAL);
    report("Unregistered queue port status ", rejected.error);
    if (result || rejected.error != 1168 || rejected.matched || rejected.writes ||
        rejected.reads || rejected_exchange.attempted || !nsw_close(&rejected) || queue_open)
        return 13;

    queue_port = present_port;
    result = nsw_run(&accepted, queue_name, &response, NSE_SERIAL);
    report("Registered queue port status ", accepted.error);
    report("Matching EWS interfaces ", accepted.matched);
    report("EWS writes from queue lookup ", accepted.writes);
    report("EWS reads from queue lookup ", accepted.reads);
    if (!result)
        return accepted.error ? accepted.error : 13;
    uint32_t serial, present;
    int parsed = nse_serial(&response.response, &serial, &present);
    if (!nsw_close(&accepted) || queue_open || accepted.matched != 1 ||
        !equal(accepted.path, expected_path) || accepted.writes != 1 ||
        !accepted.reads || response.response.status != 200 || !parsed || !present)
        return 13;
    report("HTTP status from queue lookup ", response.response.status);
    report("Synthetic consumable serial ", serial);
    return serial == 11360001 ? 0 : 13;
}
