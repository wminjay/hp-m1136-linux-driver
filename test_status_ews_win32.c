/* SPDX-License-Identifier: GPL-2.0-or-later. Native owner, synthetic Windows
 * APIs. */
#include "test_status_controller_fakes.h"
static struct nsw_state state;
static struct nse_exchange exchange;
static struct nsc_win32 platform;
static struct nsc_state controller;
static int show(void *p, const struct nsc_dialog *d, const uint16_t *n,
                const uint16_t *m) {
  (void)p;
  (void)d;
  (void)n;
  (void)m;
  return 1;
}
static int hide(void *p, const struct nsc_dialog *d) {
  (void)p;
  (void)d;
  return 1;
}
static unsigned effects(void) {
  return nswf.creates + nswf.closes + nswf.releases + nswf.controls +
         nswf.writes + nswf.reads + nswf.frees + nswf.info_closes +
         nswf.key_closes;
}
static int empty(void) {
  return !state.printer && !state.query && !state.interfaces && !state.detail &&
         !state.child_info && !state.key && !state.outer && !state.bulk &&
         !state.device;
}
int main(int argc, char **argv) {
  assert(argc == 2);
  const char *which = argv[1];
  nct_reset();
  nswf.enabled = 1;
  if (!strcmp(which, "invalid")) {
    assert(!nsw_run(NULL, u"Printer", &exchange, 1) &&
           !nsw_run(&state, u"Printer", NULL, 1) &&
           !nsw_run(&state, u"Printer", &exchange, 3) && !nswf.creates);
    state.device = (void *)(uintptr_t)40;
    assert(!nsw_close(&state) && !nsw_run(&state, u"Printer", &exchange, 1));
    goto done;
  }
  if (!strncmp(which, "service-", 8)) {
    assert(nsc_win32_initialize(&platform, NULL, show, hide));
    assert(platform.services.serial_query && platform.services.device_cancel &&
           !platform.ews_configured);
    assert(nsc_initialize(&controller, 123, &platform.services));
    if (!strcmp(which, "service-failure"))
      nswf.failure = "write";
    if (!strcmp(which, "service-pending")) {
      nswf.failure = "write";
      nswf.error = 997;
    }
    static const uint16_t name[] = u"Printer";
    struct nsm_message m = {0};
    m.header = (struct nsm_header){0x534d4c5a, 0, 1, 123, 0};
    m.fields = NSM_PRINTER;
    m.printer = (struct nsm_text){(const unsigned char *)name, 14, NSM_UTF16LE};
    assert(nsc_message(&controller, &m));
    if (nswf.failure) {
      assert(controller.missing_effects == 1 && platform.ews_failed &&
             !controller.blocked && nct.current == 456);
      unsigned before = effects();
      assert(nsc_message(&controller, &m) && effects() == before);
      if (nswf.error == 997) {
        assert(!nsc_win32_close(&platform) && platform.native_ews.pending &&
               effects() == before);
        goto done;
      }
    } else {
      assert(!controller.missing_effects && controller.current_cart == 777 &&
             nct.current == 777 && nswf.writes == 1);
      if (!strcmp(which, "service-cancel")) {
        nswf_response(202, "");
        m.header.category = 2;
        m.header.subcode = 19;
        m.fields = 0;
        assert(nsc_message(&controller, &m) && !controller.missing_effects &&
               nswf.writes == 2 &&
               !strncmp(nswf.last_request, "POST /dev/controlPanel.xml ", 27));
      } else
        assert(!strcmp(which, "service-query"));
    }
    assert(nsc_win32_close(&platform));
    goto done;
  }
  if (!strcmp(which, "printer-open"))
    nct.open_fail = 1;
  else if (!strcmp(which, "printer-partial"))
    nct.open_fail = nct.open_partial = 1;
  else if (!strcmp(which, "remote"))
    nswf.remote = 1;
  else if (!strcmp(which, "pooled"))
    nswf.pooled = 1;
  else if (!strcmp(which, "nonusb"))
    nswf.nonusb = 1;
  else if (!strcmp(which, "query-pointer"))
    nswf.query_bad_pointer = 1;
  else if (!strcmp(which, "query-growth"))
    nswf.query_growth = 1;
  else if (!strcmp(which, "query-huge"))
    nswf.query_huge = 1;
  else if (!strcmp(which, "detail-huge"))
    nswf.detail_huge = 1;
  else if (!strcmp(which, "no-interface"))
    nswf.interfaces = 0;
  else if (!strcmp(which, "no-match"))
    nswf.no_match = 1;
  else if (!strcmp(which, "duplicate")) {
    nswf.interfaces = 2;
    nswf.duplicate = 1;
  } else if (!strcmp(which, "second-interface")) {
    nswf.interfaces = 2;
    nswf.second_port = 1;
  } else if (!strcmp(which, "cycle"))
    nswf.cycle = 1;
  else if (!strcmp(which, "no-child"))
    nswf.no_child = 1;
  else if (!strcmp(which, "bad-path"))
    nswf.bad_path = 1;
  else if (!strcmp(which, "port-type"))
    nswf.bad_port_type = 1;
  else if (!strcmp(which, "port-size"))
    nswf.bad_port_size = 1;
  else if (!strcmp(which, "allocate-first") ||
           !strcmp(which, "allocate-second")) {
    nswf.failure = "allocate";
    nswf.fail_n = !strcmp(which, "allocate-first") ? 1 : 2;
  } else if (!strcmp(which, "outer-timeout"))
    nswf.outer_wait = 258;
  else if (!strcmp(which, "bulk-timeout"))
    nswf.bulk_wait = 258;
  else if (!strcmp(which, "outer-abandoned"))
    nswf.outer_wait = 128;
  else if (!strcmp(which, "bulk-abandoned"))
    nswf.bulk_wait = 128;
  else if (!strcmp(which, "short-write"))
    nswf.short_write = 1;
  else if (!strcmp(which, "over-count"))
    nswf.over_count = 1;
  else if (!strcmp(which, "read-zero"))
    nswf.read_zero = 1;
  else if (!strcmp(which, "write-pending")) {
    nswf.failure = "write";
    nswf.error = 997;
  } else if (!strcmp(which, "read-pending")) {
    nswf.failure = "read";
    nswf.error = 997;
  } else if (!strcmp(which, "set-pending")) {
    nswf.failure = "timeout-set";
    nswf.error = 997;
  } else if (!strcmp(which, "get-pending")) {
    nswf.failure = "timeout-get";
    nswf.error = 997;
  } else if (!strcmp(which, "wrong-thread"))
    nswf.change_thread = 1;
  else if (strcmp(which, "success") && strcmp(which, "repeat") &&
           strcmp(which, "cancel"))
    nswf.failure = which;
  uint32_t operation = !strcmp(which, "cancel") ? NSE_CANCEL : NSE_SERIAL;
  if (operation == NSE_CANCEL)
    nswf_response(202, "");
  int result = nsw_run(&state, u"Printer", &exchange, operation);
  int success = !strcmp(which, "success") || !strcmp(which, "repeat") ||
                !strcmp(which, "cancel") || !strcmp(which, "second-interface");
  assert(!!result == success && !state.busy);
  if (success) {
    assert(empty() && !state.dirty && nswf.creates == 1 && nswf.writes == 1 &&
           nswf.controls == 7 && nswf.releases == 2 && nswf.closes == 3);
    assert(nswf.timeouts[0] == 111 && nswf.timeouts[1] == 222 &&
           nswf.timeouts[2] == 333);
    assert(same(
        nswf.mutexes[0],
        nswf.second_port
            ? u"Global\\{11EF4920-F691-470b-AD55-DEFF58739895}_USB002_mutex"
            : u"Global\\{11EF4920-F691-470b-AD55-DEFF58739895}_USB001_mutex"));
    assert(same(nswf.mutexes[1],
                nswf.second_port
                    ? u"Global\\usb#vid_03f0&pid_042a&mi_01#testB"
                    : u"Global\\usb#vid_03f0&pid_042a&mi_01#testA"));
    if (operation == NSE_SERIAL) {
      uint32_t value = 0, present = 0;
      assert(nse_serial(&exchange.response, &value, &present) && present &&
             value == 777);
    }
    if (!strcmp(which, "repeat")) {
      memset(&exchange, 0, sizeof(exchange));
      assert(nsw_run(&state, u"Printer", &exchange, 1) && nswf.writes == 2);
    }
    assert(nsw_close(&state));
  } else if (!strcmp(which, "wrong-thread")) {
    assert(!state.pending && !state.cleanup_failed && !empty() &&
           state.error == 170);
    unsigned before = effects();
    assert(!nsw_close(&state) && effects() == before);
    nswf.thread = 1;
    assert(nsw_close(&state) && empty() && nswf.writes == 1);
  } else {
    assert(state.blocked);
    unsigned before = effects();
    assert(!nsw_run(&state, u"Printer", &exchange, 1) && effects() == before);
    if (state.pending || state.cleanup_failed) {
      assert(!nsw_close(&state) && !nsw_close(&state) && effects() == before &&
             !empty());
      if (state.pending &&
          (!strcmp(which, "write-pending") || !strcmp(which, "read-pending"))) {
        assert(nswf.last_io_count == &state.io_actual);
        assert(nswf.last_io_buffer == (!strcmp(which, "write-pending")
                                           ? (void *)exchange.request
                                           : (void *)exchange.packet));
      }
      if (state.pending &&
          (!strcmp(which, "set-pending") || !strcmp(which, "get-pending")))
        assert(nswf.last_control_input == state.control_input);
    } else
      assert(empty() && nsw_close(&state));
    if (!nswf.creates)
      assert(!nswf.writes && !nswf.reads);
    int allow_write =
        !strcmp(which, "write") || !strcmp(which, "write-pending") ||
        !strcmp(which, "read") || !strcmp(which, "read-zero") ||
        !strcmp(which, "read-pending") || !strcmp(which, "short-write") ||
        !strcmp(which, "over-count") || !strcmp(which, "timeout-restore") ||
        !strcmp(which, "device-close") || !strcmp(which, "bulk-release") ||
        !strcmp(which, "bulk-close") || !strcmp(which, "outer-release") ||
        !strcmp(which, "outer-close");
    if (!allow_write)
      assert(!nswf.writes && !nswf.reads);
    if (nswf.short_write || nswf.over_count || (!strcmp(which, "write")) ||
        !strcmp(which, "write-pending"))
      assert(nswf.writes == 1 && !nswf.reads);
  }
done:
  printf("%s status EWS native Windows passed; synthetic APIs only\n", which);
  return 0;
}
