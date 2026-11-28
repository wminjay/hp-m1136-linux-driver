/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_STATUS_EWS_LINUX_H
#define M1136_STATUS_EWS_LINUX_H
#include "device_usb_linux.h"
#include "status_ews.h"
struct nse_linux {
  uint32_t attempted, open_ok, exchange_ok, close_called, dispose_called;
  int open_result, close_result, dispose_result;
  struct du_session *device;
  struct du_report opened, written, read, closed;
  struct nse_exchange exchange;
};
/* Fixed DU_EWS profile, one open, one request, synchronous bounded reads and
 * cleanup. Caller supplies a fresh zeroed state and freshly observed address.
 * Does not pause services or establish device-idle/maintenance ownership. The
 * existing project coordinator must do that before this native operation.
 * No reset, driver detach, control-write retry or protocol completion inferred
 * from timeout. Keep the state if cleanup leaves a non-NULL device. */
int nse_linux_run(struct nse_linux *, unsigned, uint32_t);
#endif
