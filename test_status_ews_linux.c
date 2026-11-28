/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic DU boundary only. */
#include "status_ews_linux.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
struct du_session {
  unsigned closed;
};
static struct du_session device;
static struct nse_linux state;
static struct {
  unsigned opens, closes, disposes, writes, reads, open_fail, open_no_object,
      write_fail, write_unknown, write_short, read_fail, close_fail,
      dispose_fail;
  uint32_t at;
} f;
static const char reply[] = "HTTP/1.1 200 OK\r\nContent-Length: 4\r\n\r\n<r/>";
int du_open(unsigned address, unsigned channel, struct du_session **out,
            struct du_report *report) {
  assert(address == 4 && channel == DU_EWS && out && !*out && report);
  f.opens++;
  if (!f.open_no_object)
    *out = &device;
  if (f.open_fail) {
    device.closed = 1;
    return DU_NATIVE;
  }
  return DU_OK;
}
int du_write(struct du_session *s, const unsigned char *p, size_t n,
             unsigned timeout, struct du_report *report) {
  assert(s == &device && !s->closed && p && n && timeout == 5000);
  f.writes++;
  report->count_known = !f.write_unknown;
  report->raw_count = (int)n - (f.write_short ? 1 : 0);
  return f.write_fail || f.write_unknown ? DU_NATIVE
         : f.write_short                 ? DU_SHORT_WRITE
                                         : DU_OK;
}
int du_read(struct du_session *s, unsigned char *p, size_t n, unsigned timeout,
            struct du_report *report) {
  assert(s == &device && !s->closed && p && n == 4096 && timeout == 5000);
  f.reads++;
  report->count_known = 1;
  report->raw_count = 0;
  if (f.read_fail)
    return DU_NATIVE;
  size_t k = sizeof(reply) - 1 - f.at;
  if (k > 17)
    k = 17;
  memcpy(p, reply + f.at, k);
  f.at += (uint32_t)k;
  report->raw_count = (int)k;
  return DU_OK;
}
int du_close(struct du_session *s, struct du_report *report) {
  assert(s == &device && !s->closed && report);
  f.closes++;
  device.closed = 1;
  report->close_returned = report->exit_returned = 1;
  return f.close_fail ? DU_CLEANUP : DU_OK;
}
int du_dispose(struct du_session **p) {
  assert(p && *p == &device && device.closed);
  f.disposes++;
  if (f.dispose_fail)
    return DU_STATE;
  *p = NULL;
  return DU_OK;
}
int main(int argc, char **argv) {
  assert(argc == 2);
  const char *which = argv[1];
  if (!strcmp(which, "invalid")) {
    assert(!nse_linux_run(NULL, 4, NSE_SERIAL) &&
           !nse_linux_run(&state, 0, NSE_SERIAL) &&
           !nse_linux_run(&state, 4, 3) && !f.opens);
    goto done;
  }
  if (!strcmp(which, "open-fail"))
    f.open_fail = 1;
  else if (!strcmp(which, "open-no-object"))
    f.open_no_object = 1;
  else if (!strcmp(which, "write-fail"))
    f.write_fail = 1;
  else if (!strcmp(which, "write-unknown"))
    f.write_unknown = 1;
  else if (!strcmp(which, "write-short"))
    f.write_short = 1;
  else if (!strcmp(which, "read-fail"))
    f.read_fail = 1;
  else if (!strcmp(which, "close-fail"))
    f.close_fail = 1;
  else if (!strcmp(which, "dispose-fail"))
    f.dispose_fail = 1;
  else
    assert(!strcmp(which, "success"));
  int r = nse_linux_run(&state, 4, NSE_SERIAL);
  assert(!!r == !strcmp(which, "success") && f.opens == 1);
  if (f.open_no_object)
    assert(!f.closes && !f.disposes && !f.writes);
  else {
    assert(f.disposes == 1 && f.closes == !f.open_fail);
    assert((state.device != NULL) == !!f.dispose_fail);
  }
  if (f.write_fail || f.write_unknown || f.write_short)
    assert(f.writes == 1 && !f.reads);
  if (f.open_fail)
    assert(!f.writes && !f.reads);
  unsigned reads = f.reads, writes = f.writes, closes = f.closes;
  assert(!nse_linux_run(&state, 4, NSE_SERIAL) && f.opens == 1 &&
         f.writes == writes && f.reads == reads && f.closes == closes);
done:
  printf("%s status EWS Linux passed; synthetic DU only\n", which);
  return 0;
}
