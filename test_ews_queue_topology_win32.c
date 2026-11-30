/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "status_ews_win32.h"

static const uint16_t queue_name[] = u"M1136 USB fixture queue";
static const uint16_t present_port[] = u"USB001";
static const uint16_t second_port[] = u"USB002";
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

uint32_t exercise_queue_topology(const uint16_t *expected_path, const uint16_t *second_path,
                                 void (*report)(const char *, uint32_t))
{
    static struct nsw_state accepted[2], rejected;
    static struct nse_exchange responses[2], rejected_exchange;
    queue_port = absent_port;
    int result = nsw_run(&rejected, queue_name, &rejected_exchange, NSE_SERIAL);
    report("Unregistered queue port status ", rejected.error);
    if (result || rejected.error != 1168 || rejected.matched || rejected.writes ||
        rejected.reads || rejected_exchange.attempted || !nsw_close(&rejected) || queue_open)
        return 13;

    const uint16_t *const ports[] = {present_port, second_port};
    const uint16_t *const paths[] = {expected_path, second_path};
    for (unsigned i = 0; i < (second_path ? 2u : 1u); ++i) {
        struct nsw_state *state = &accepted[i];
        struct nse_exchange *response = &responses[i];
        queue_port = ports[i];
        report("Checking queue port number ", i + 1);
        result = nsw_run(state, queue_name, response, NSE_SERIAL);
        report("Registered queue port status ", state->error);
        report("Matching EWS interfaces ", state->matched);
        report("EWS writes from queue lookup ", state->writes);
        report("EWS reads from queue lookup ", state->reads);
        if (!result)
            return state->error ? state->error : 13;
        uint32_t serial, present;
        int parsed = nse_serial(&response->response, &serial, &present);
        if (!nsw_close(state) || queue_open || state->matched != 1 ||
            !equal(state->path, paths[i]) || state->writes != 1 ||
            !state->reads || response->response.status != 200 || !parsed || !present)
            return 13;
        report("HTTP status from queue lookup ", response->response.status);
        report("Synthetic consumable serial ", serial);
        if (serial != 11360001 + i)
            return 13;
    }
    return 0;
}
