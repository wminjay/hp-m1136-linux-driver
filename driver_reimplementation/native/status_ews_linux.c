/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "status_ews_linux.h"
static int write_request(void *ctx, const void *data, uint32_t n,
                         uint32_t *actual) {
  struct nse_linux *s = ctx;
  int r = du_write(s->device, data, n, 5000, &s->written);
  *actual = s->written.count_known && s->written.raw_count >= 0
                ? (uint32_t)s->written.raw_count
                : 0;
  return r == DU_OK ? 1 : s->written.count_known ? 0 : -1;
}
static int read_reply(void *ctx, void *data, uint32_t n, uint32_t *actual) {
  struct nse_linux *s = ctx;
  int r = du_read(s->device, data, n, 5000, &s->read);
  *actual = s->read.count_known && s->read.raw_count >= 0
                ? (uint32_t)s->read.raw_count
                : 0;
  return r == DU_OK ? 1 : s->read.count_known ? 0 : -1;
}
int nse_linux_run(struct nse_linux *s, unsigned address, uint32_t operation) {
  if (!s || s->attempted || s->device ||
      (operation != NSE_SERIAL && operation != NSE_CANCEL) || !address ||
      address > 127)
    return 0;
  s->attempted = 1;
  s->open_result = du_open(address, DU_EWS, &s->device, &s->opened);
  if (s->open_result == DU_OK) {
    s->open_ok = 1;
    if (s->device) {
      struct nse_transport t = {s, write_request, read_reply};
      s->exchange_ok = (uint32_t)nse_run(&s->exchange, &t, operation);
      s->close_called = 1;
      s->close_result = du_close(s->device, &s->closed);
    } else
      s->exchange_ok = 0;
  }
  if (s->device) {
    s->dispose_called = 1;
    s->dispose_result = du_dispose(&s->device);
  }
  return s->open_ok && s->exchange_ok && s->close_called &&
         s->close_result == DU_OK && s->dispose_called &&
         s->dispose_result == DU_OK && !s->device;
}
