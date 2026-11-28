/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef M1136_STATUS_EWS_H
#define M1136_STATUS_EWS_H
#include <stddef.h>
#include <stdint.h>
enum {
  NSE_SERIAL = 1,
  NSE_CANCEL = 2,
  NSE_LIMIT = 65536,
  NSE_REQUEST_LIMIT = 1024
};
enum { NSE_MORE = 0, NSE_DONE = 1, NSE_INVALID = -1 };
/* Caller owns this storage. Callbacks normally finish synchronously. A
 * negative result can mean uncertain completion; retain the entire exchange
 * until the transport owner proves quiescence, or through its process boundary.
 * Never reuse its buffers for a second request after an uncertain result.
 * One exchange per initialization, no request replay after any failure. */
struct nse_response {
  uint32_t raw_bytes, body_bytes, status, done, error, xml;
  unsigned char raw[NSE_LIMIT], body[NSE_LIMIT];
};
struct nse_transport {
  void *context;
  int (*write)(void *, const void *, uint32_t, uint32_t *);
  int (*read)(void *, void *, uint32_t, uint32_t *);
};
struct nse_exchange {
  uint32_t attempted, operation, write_returned, write_ok, written, read_calls,
      read_bytes, error;
  unsigned char request[NSE_REQUEST_LIMIT], packet[4096];
  uint32_t request_bytes;
  struct nse_response response;
};
int nse_request(uint32_t, void *, uint32_t, uint32_t *);
void nse_response_initialize(struct nse_response *);
int nse_feed(struct nse_response *, const void *, uint32_t);
int nse_finish(struct nse_response *);
/* Namespace-aware bounded XML profile, no DTD/external entities. Returns 1
 * for well-formed supported XML; *present distinguishes a missing node from
 * a present value that strtol converts to zero. First matching child wins.
 * Decimal conversion follows Windows signed 32-bit strtol saturation. */
int nse_serial(const struct nse_response *, uint32_t *, uint32_t *);
int nse_run(struct nse_exchange *, const struct nse_transport *, uint32_t);
#endif
