/* Test-only fake symbols. Never linked by build_print_usb.sh. */
#ifndef PRINT_USB_FAKE_H
#define PRINT_USB_FAKE_H
#include <stddef.h>
#include <stdint.h>
#include <signal.h>
struct pu_fake {
    int init_rc, list_error, open_rc, claim_rc, release_rc, driver_active;
    int config_rc, config_value, alt, bad_vendor, bad_endpoint, duplicate, absent;
    int bad_serial, bad_language, serial_unicode, bad_version, bad_ports, short_alt;
    int control_error_at, stop_control_at, bulk_rc, bulk_actual, fault_call;
    int late_bulk, stop_bulk, late_claim, stop_claim, late_close;
    int clock_fail_at, clock_back_at;
    unsigned init_calls, opens, closes, claims, releases, exits, bulk_calls, controls;
    unsigned clock_calls, free_lists, free_configs, version_calls;
    unsigned live_contexts, live_handles, live_lists, live_configs;
    int live_claimed, inflight;
    uint64_t now;
    volatile sig_atomic_t *stop;
    const unsigned char *expected;
    size_t expected_length, requested_bytes, copied_bytes;
    unsigned lengths[256], timeouts[256];
};
extern struct pu_fake pf;
void pu_fake_reset(void);
#endif
