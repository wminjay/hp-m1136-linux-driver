/* Test-only libusb symbol implementation; no library/device loaded or opened. */
#include "print_usb_fake.h"
#include "print_usb_linux.h"
#include <libusb.h>
#include <assert.h>
#include <stdlib.h>
#include <string.h>

struct libusb_context { int tag; };
struct libusb_device { int target; };
struct libusb_device_handle { int tag; };
struct pu_fake pf = {.config_value=1, .bulk_actual=-2, .fault_call=1};
static struct libusb_device devices[] = {{0},{1},{1}};
void pu_fake_reset(void) {
    assert(!pf.live_contexts && !pf.live_handles && !pf.live_lists && !pf.live_configs && !pf.inflight);
    memset(&pf, 0, sizeof(pf)); pf.config_value = 1; pf.bulk_actual = -2; pf.fault_call = 1;
}
int pu_test_clock(uint64_t *n) {
    ++pf.clock_calls;
    if ((int)pf.clock_calls == pf.clock_fail_at) return PU_CLOCK;
    if ((int)pf.clock_calls == pf.clock_back_at) { *n = 0; return PU_OK; }
    *n = ++pf.now; return PU_OK;
}
const struct libusb_version * LIBUSB_CALL libusb_get_version(void) {
    static const struct libusb_version version = {1,0,26,0,"","fake"};
    static const struct libusb_version other = {1,0,27,0,"","fake"};
    ++pf.version_calls; return pf.bad_version ? &other : &version;
}
int LIBUSB_CALL libusb_init(libusb_context **out) {
    ++pf.init_calls;
    if (pf.init_rc) return pf.init_rc;
    *out = calloc(1, sizeof(**out)); assert(*out); ++pf.live_contexts; return 0;
}
void LIBUSB_CALL libusb_exit(libusb_context *ctx) {
    assert(ctx && !pf.live_handles && !pf.inflight); free(ctx); ++pf.exits; --pf.live_contexts;
}
ssize_t LIBUSB_CALL libusb_get_device_list(libusb_context *ctx, libusb_device ***out) {
    assert(ctx);
    if (pf.list_error) return pf.list_error;
    *out = calloc(4, sizeof(**out)); assert(*out); ++pf.live_lists;
    (*out)[0] = &devices[0];
    if (pf.absent) return 1;
    (*out)[1] = &devices[1];
    if (pf.duplicate) { (*out)[2] = &devices[2]; return 3; }
    return 2;
}
void LIBUSB_CALL libusb_free_device_list(libusb_device **list, int unref) {
    assert(list && unref == 1 && !pf.live_handles); free(list); --pf.live_lists; ++pf.free_lists;
}
uint8_t LIBUSB_CALL libusb_get_bus_number(libusb_device *d) { return d->target ? 1 : 2; }
uint8_t LIBUSB_CALL libusb_get_device_address(libusb_device *d) { return d->target ? 7 : 13; }
int LIBUSB_CALL libusb_get_port_numbers(libusb_device *d, uint8_t *out, int capacity) {
    assert(d->target && capacity == PU_MAX_PORTS);
    if (pf.bad_ports) return LIBUSB_ERROR_OVERFLOW;
    out[0] = 1; out[1] = 2; return 2;
}
int LIBUSB_CALL libusb_get_device_descriptor(libusb_device *d, struct libusb_device_descriptor *out) {
    assert(d->target); memset(out, 0, sizeof(*out));
    out->idVendor = pf.bad_vendor ? 0xffff : 0x03f0; out->idProduct = 0x042a;
    out->iSerialNumber = 3; out->bNumConfigurations = 1; return 0;
}
int LIBUSB_CALL libusb_get_active_config_descriptor(libusb_device *d, struct libusb_config_descriptor **out) {
    assert(d->target);
    static struct libusb_endpoint_descriptor ep[2];
    static struct libusb_interface_descriptor alt[3];
    static struct libusb_interface iface[3];
    memset(ep, 0, sizeof(ep)); memset(alt, 0, sizeof(alt)); memset(iface, 0, sizeof(iface));
    ep[0].bEndpointAddress = pf.bad_endpoint ? 0x05 : 0x01; ep[1].bEndpointAddress = 0x81;
    ep[0].bmAttributes = ep[1].bmAttributes = 2;
    ep[0].wMaxPacketSize = ep[1].wMaxPacketSize = 512;
    for (unsigned i = 0; i < 3; ++i) {
        alt[i].bInterfaceNumber = (uint8_t)i; iface[i].num_altsetting = 1; iface[i].altsetting = &alt[i];
    }
    alt[0].bInterfaceClass = 7; alt[0].bInterfaceSubClass = 1; alt[0].bInterfaceProtocol = 2;
    alt[0].bNumEndpoints = 2; alt[0].endpoint = ep;
    *out = calloc(1, sizeof(**out)); assert(*out); ++pf.live_configs;
    (*out)->bConfigurationValue = 1; (*out)->bNumInterfaces = 3; (*out)->interface = iface; return 0;
}
void LIBUSB_CALL libusb_free_config_descriptor(struct libusb_config_descriptor *c) {
    assert(c); free(c); --pf.live_configs; ++pf.free_configs;
}
int LIBUSB_CALL libusb_open(libusb_device *d, libusb_device_handle **out) {
    assert(d->target); ++pf.opens;
    if (pf.open_rc) return pf.open_rc;
    *out = calloc(1, sizeof(**out)); assert(*out); ++pf.live_handles; return 0;
}
int LIBUSB_CALL libusb_set_auto_detach_kernel_driver(libusb_device_handle *h, int enable) {
    assert(h && !enable); return 0;
}
int LIBUSB_CALL libusb_kernel_driver_active(libusb_device_handle *h, int interface) {
    assert(h && interface == 0); return pf.driver_active;
}
int LIBUSB_CALL libusb_claim_interface(libusb_device_handle *h, int interface) {
    assert(h && interface == 0 && !pf.live_claimed); ++pf.claims;
    if (pf.claim_rc) return pf.claim_rc;
    pf.live_claimed = 1;
    if (pf.late_claim) pf.now += 10000;
    if (pf.stop_claim) { assert(pf.stop); *pf.stop = 1; }
    return 0;
}
int LIBUSB_CALL libusb_get_configuration(libusb_device_handle *h, int *value) {
    assert(h && pf.live_claimed);
    if (pf.config_rc) return pf.config_rc;
    *value = pf.config_value; return 0;
}
int LIBUSB_CALL libusb_control_transfer(libusb_device_handle *h, uint8_t type, uint8_t request,
        uint16_t value, uint16_t index, unsigned char *data, uint16_t length, unsigned timeout) {
    assert(h && timeout && timeout <= 30000); ++pf.controls;
    if (pf.stop_control_at == (int)pf.controls) { assert(pf.stop); *pf.stop = 1; }
    if (pf.control_error_at == (int)pf.controls) return LIBUSB_ERROR_TIMEOUT;
    if (type == 0x81) {
        assert(pf.live_claimed && request == LIBUSB_REQUEST_GET_INTERFACE && value == 0 && index == 0 && length == 1);
        data[0] = (unsigned char)pf.alt; return pf.short_alt ? 0 : 1;
    }
    assert(type == 0x80 && request == LIBUSB_REQUEST_GET_DESCRIPTOR && length == 254);
    if (value == (LIBUSB_DT_STRING << 8)) {
        assert(index == 0);
        data[0] = pf.bad_language ? 3 : 4; data[1] = 3; data[2] = 9; data[3] = 4; return 4;
    }
    assert(value == ((LIBUSB_DT_STRING << 8) | 3) && index == 0x0409);
    const char *serial = "TEST-M1136";
    data[0] = (unsigned char)(2 + 2*strlen(serial)); data[1] = 3;
    for (size_t i = 0; i < strlen(serial); ++i) { data[2+2*i] = (unsigned char)serial[i]; data[3+2*i] = 0; }
    if (pf.bad_serial) data[2] ^= 1;
    if (pf.serial_unicode) data[3] = 1;
    return data[0];
}
int LIBUSB_CALL libusb_bulk_transfer(libusb_device_handle *h, unsigned char endpoint,
        unsigned char *data, int length, int *actual, unsigned timeout) {
    assert(h && endpoint == 0x01 && pf.live_claimed && !pf.inflight);
    assert(length > 0 && length <= (int)PU_CHUNK && timeout > 0 && timeout <= 30000);
    assert(pf.bulk_calls < 256); pf.inflight = 1;
    if (pf.expected) {
        assert(pf.requested_bytes + (size_t)length <= pf.expected_length);
        assert(!memcmp(data, pf.expected + pf.requested_bytes, (size_t)length));
    }
    pf.lengths[pf.bulk_calls] = (unsigned)length; pf.timeouts[pf.bulk_calls] = timeout;
    ++pf.bulk_calls; pf.requested_bytes += (size_t)length;
    int fault = (int)pf.bulk_calls == pf.fault_call;
    int rc = fault ? pf.bulk_rc : 0;
    int count = fault && pf.bulk_actual != -2 ? pf.bulk_actual : length;
    if (count != -3) *actual = count; /* -3 simulates output count left untouched. */
    if (count >= 0 && count <= length) pf.copied_bytes += (size_t)count;
    if (pf.late_bulk) pf.now += 10000;
    if (pf.stop_bulk) { assert(pf.stop); *pf.stop = 1; }
    pf.inflight = 0; return rc;
}
int LIBUSB_CALL libusb_release_interface(libusb_device_handle *h, int interface) {
    assert(h && interface == 0 && pf.live_claimed && !pf.inflight); ++pf.releases;
    if (!pf.release_rc) pf.live_claimed = 0;
    return pf.release_rc;
}
void LIBUSB_CALL libusb_close(libusb_device_handle *h) {
    assert(h && !pf.inflight); free(h); pf.live_claimed = 0; --pf.live_handles; ++pf.closes;
    if (pf.late_close) pf.now += 10000;
}
