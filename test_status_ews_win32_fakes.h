/* SPDX-License-Identifier: GPL-2.0-or-later. Included after the shared spooler
 * model. */
#ifndef M1136_TEST_EWS_WIN32_FAKES_H
#define M1136_TEST_EWS_WIN32_FAKES_H
static struct {
  unsigned enabled, allocs, frees, info_closes, key_closes, creates, closes,
      releases, controls, writes, reads, fail_hits, fail_n;
  unsigned interfaces, duplicate, no_match, cycle, no_child, bad_path,
      bad_port_type, bad_port_size, query_bad_pointer, query_growth, query_huge,
      detail_huge;
  unsigned remote, pooled, nonusb, second_port, short_write, read_zero,
      over_count, change_thread, at, reply_bytes;
  uint32_t thread, error, outer_wait, bulk_wait, timeouts[3];
  const char *failure;
  void *last_io_buffer, *last_io_count, *last_control_input,
      *last_control_output;
  uint16_t path[260], mutexes[2][260];
  char reply[1024], last_request[1024];
} nswf;
static int nswf_bad(const char *name) {
  if (!nswf.failure || strcmp(nswf.failure, name))
    return 0;
  if (++nswf.fail_hits != (nswf.fail_n ? nswf.fail_n : 1))
    return 0;
  nct.last_error = nswf.error ? nswf.error : 5;
  return 1;
}
static void nswf_copy(uint16_t *out, const uint16_t *in) {
  unsigned i = 0;
  do {
    out[i] = in[i];
  } while (in[i++]);
}
static void nswf_response(unsigned code, const char *body) {
  int n = snprintf(nswf.reply, sizeof(nswf.reply),
                   "HTTP/1.1 %u Test\r\nContent-Type: "
                   "application/xml\r\nContent-Length: %zu\r\n\r\n%s",
                   code, strlen(body), body);
  assert(n > 0 && (size_t)n < sizeof(nswf.reply));
  nswf.reply_bytes = (unsigned)n;
  nswf.at = 0;
}
static void nswf_reset(void) {
  memset(&nswf, 0, sizeof(nswf));
  nswf.interfaces = 1;
  nswf.thread = 1;
  nswf.timeouts[0] = 111;
  nswf.timeouts[1] = 222;
  nswf.timeouts[2] = 333;
  nswf_response(
      200, "<c:ConsumableInfo "
           "xmlns:c='http://www.hp.com/schemas/imaging/con/ledm/"
           "consumableconfigdyn/2007/11/19' "
           "xmlns:d='http://www.hp.com/schemas/imaging/con/dictionaries/1.0/"
           "'><d:SerialNumber>777</d:SerialNumber></c:ConsumableInfo>");
}
uint32_t GetCurrentThreadId(void) { return nswf.thread; }
void *LocalAlloc(uint32_t flags, size_t n) {
  assert(flags == 0x40 && n);
  nswf.allocs++;
  if (nswf_bad("allocate"))
    return NULL;
  return calloc(1, n);
}
void *LocalFree(void *p) {
  assert(p);
  nswf.frees++;
  if (nswf_bad("free"))
    return p;
  free(p);
  return NULL;
}
int GetPrinterW(void *printer, uint32_t level, void *data, uint32_t bytes,
                uint32_t *needed) {
  assert(printer == (void *)(uintptr_t)11 && level == 2 && needed);
  if (!nswf.enabled) {
    nct.last_error = 1168;
    return 0;
  }
  if (nswf_bad(data ? "printer-data" : "printer-size"))
    return 0;
  *needed = nswf.query_huge ? NSW_QUERY_LIMIT + 1
                            : (uint32_t)sizeof(struct lmn_printer2) + 64;
  if (!data) {
    assert(!bytes);
    nct.last_error = 122;
    return 0;
  }
  assert(bytes >= sizeof(struct lmn_printer2) + 64);
  memset(data, 0, bytes);
  struct lmn_printer2 *p = data;
  uint16_t *port = (uint16_t *)((unsigned char *)data + sizeof(*p));
  nswf_copy(port, nswf.pooled        ? u"USB001,USB002"
                  : nswf.nonusb      ? u"IP_TEST"
                  : nswf.second_port ? u"USB002"
                                     : u"USB001");
  p->port = port;
  if (nswf.query_bad_pointer)
    p->port = (unsigned char *)data + bytes;
  if (nswf.query_growth)
    *needed = bytes + 1;
  if (nswf.remote) {
    uint16_t *server = port + 20;
    nswf_copy(server, u"remote");
    p->server = server;
  }
  return 1;
}
static void nswf_guid(const struct nsw_guid *g) {
  static const unsigned char expected[] = {0x3d, 0xb4, 0xf4, 0x4c, 0x34, 0x48,
                                           0x95, 0x45, 0x9d, 0x59, 0x9f, 0x1f,
                                           0xeb, 0x68, 0xb4, 0xd1};
  assert(g && !memcmp(g, expected, 16));
}
void *SetupDiGetClassDevsW(const struct nsw_guid *g, const uint16_t *enumerator,
                           void *parent, uint32_t flags) {
  nswf_guid(g);
  assert(!enumerator && !parent && flags == 0x12);
  if (nswf_bad("class-list"))
    return (void *)(intptr_t)-1;
  return (void *)(uintptr_t)21;
}
int SetupDiEnumDeviceInterfaces(void *list, struct nsw_devinfo *device,
                                const struct nsw_guid *g, uint32_t index,
                                struct nsw_interface *out) {
  assert(list == (void *)(uintptr_t)21 && !device && out &&
         out->size == sizeof(*out));
  nswf_guid(g);
  if (nswf_bad("enumerate"))
    return 0;
  if (index >= nswf.interfaces) {
    nct.last_error = 259;
    return 0;
  }
  out->reserved = index + 1;
  return 1;
}
int SetupDiGetDeviceInterfaceDetailW(void *list, struct nsw_interface *data,
                                     void *detail, uint32_t bytes,
                                     uint32_t *needed,
                                     struct nsw_devinfo *device) {
  assert(list == (void *)(uintptr_t)21 && data && data->size == sizeof(*data) &&
         needed);
  unsigned index = (unsigned)data->reserved - 1;
  assert(index < 2);
  const uint16_t *path = nswf.bad_path ? u"bad"
                         : index ? u"\\\\?\\usb#vid_03f0&pid_042a&mi_01#testB"
                                 : u"\\\\?\\usb#vid_03f0&pid_042a&mi_01#testA";
  unsigned n = 0;
  while (path[n])
    n++;
  *needed = nswf.detail_huge ? 600 : 4 + 2 * (n + 1);
  if (nswf_bad(detail ? "interface-data" : "interface-size"))
    return 0;
  if (!detail) {
    assert(!bytes && !device);
    nct.last_error = 122;
    return 0;
  }
  assert(bytes >= *needed && *(uint32_t *)detail == NSW_DETAIL_CB && device &&
         device->size == sizeof(*device));
  nswf_copy((uint16_t *)((unsigned char *)detail + 4), path);
  device->instance = 100 + index;
  return 1;
}
uint32_t CM_Get_Parent(uint32_t *out, uint32_t node, uint32_t flags) {
  assert(out && !flags && node >= 100 && node <= 101);
  if (nswf_bad("parent"))
    return 1;
  *out = node + 100;
  return 0;
}
uint32_t CM_Get_Child(uint32_t *out, uint32_t node, uint32_t flags) {
  assert(out && !flags);
  if (nswf_bad("child"))
    return 1;
  if (nswf.no_child)
    return 13;
  if (node == 200 || node == 201)
    *out = 300 + (node - 200) * 10;
  else {
    assert(node == 300 || node == 310);
    *out = node + 100;
  }
  return 0;
}
uint32_t CM_Get_Sibling(uint32_t *out, uint32_t node, uint32_t flags) {
  assert(out && !flags && (node == 300 || node == 310));
  if (nswf_bad("sibling"))
    return 1;
  if (nswf.cycle) {
    *out = node;
    return 0;
  }
  return 13;
}
uint32_t CM_Get_Device_IDW(uint32_t node, uint16_t *out, uint32_t chars,
                           uint32_t flags) {
  assert((node == 400 || node == 410) && out && chars == 260 && !flags);
  if (nswf_bad("device-id"))
    return 1;
  nswf_copy(out, node == 400 ? u"USBPRINT\\TEST0" : u"USBPRINT\\TEST1");
  return 0;
}
void *SetupDiCreateDeviceInfoList(const struct nsw_guid *g, void *parent) {
  assert(!g && !parent);
  if (nswf_bad("child-list"))
    return (void *)(intptr_t)-1;
  return (void *)(uintptr_t)22;
}
int SetupDiOpenDeviceInfoW(void *list, const uint16_t *id, void *parent,
                           uint32_t flags, struct nsw_devinfo *out) {
  assert(list == (void *)(uintptr_t)22 && id && !parent && !flags && out &&
         out->size == sizeof(*out));
  if (nswf_bad("open-node"))
    return 0;
  out->instance = same(id, u"USBPRINT\\TEST0") ? 400 : 410;
  return 1;
}
void *SetupDiOpenDevRegKey(void *list, struct nsw_devinfo *info, uint32_t scope,
                           uint32_t profile, uint32_t kind, uint32_t access) {
  assert(list == (void *)(uintptr_t)22 && info && scope == 1 && !profile &&
         kind == 1 && access == 0x20019);
  if (nswf_bad("device-key"))
    return (void *)(intptr_t)-1;
  /* The active detail's instance determines the simulated sibling's port. */
  nswf.at = info->instance == 400 ? 0 : 1;
  return (void *)(uintptr_t)13;
}
static int32_t nswf_reg(uint32_t *type, void *data, uint32_t *bytes) {
  assert(type && data && bytes && *bytes == 520);
  if (nswf_bad("device-port"))
    return (int32_t)nct.last_error;
  const uint16_t *port = nswf.no_match                ? u"USB999"
                         : nswf.at && !nswf.duplicate ? u"USB002"
                                                      : u"USB001";
  nswf_copy(data, port);
  *type = nswf.bad_port_type ? 3 : 1;
  *bytes = nswf.bad_port_size ? 13 : 14;
  return 0;
}
static int32_t nswf_reg_close(void) {
  nswf.key_closes++;
  return nswf_bad("key-close") ? (int32_t)nct.last_error : 0;
}
int SetupDiDestroyDeviceInfoList(void *list) {
  assert(list == (void *)(uintptr_t)21 || list == (void *)(uintptr_t)22);
  nswf.info_closes++;
  return !nswf_bad("info-close");
}
void *CreateFileW(const uint16_t *path, uint32_t access, uint32_t share,
                  void *security, uint32_t disposition, uint32_t flags,
                  void *template) {
  assert(path && access == 0xc0000000 && share == 1 && !security &&
         disposition == 3 && !flags && !template);
  nswf.creates++;
  if (nswf_bad("device-open"))
    return (void *)(intptr_t)-1;
  nswf_copy(nswf.path, path);
  return (void *)(uintptr_t)40;
}
void *CreateMutexW(void *security, int owned, const uint16_t *name) {
  assert(!security && !owned && name);
  unsigned which = name[7] == '{' ? 0 : 1;
  if (nswf_bad(which ? "bulk-create" : "outer-create"))
    return NULL;
  nswf_copy(nswf.mutexes[which], name);
  return (void *)(uintptr_t)(41 + which);
}
uint32_t WaitForSingleObject(void *handle, uint32_t ms) {
  assert((handle == (void *)(uintptr_t)41 || handle == (void *)(uintptr_t)42) &&
         ms == 5000);
  if (nswf_bad(handle == (void *)(uintptr_t)41 ? "outer-wait" : "bulk-wait"))
    return UINT32_MAX;
  return handle == (void *)(uintptr_t)41 ? nswf.outer_wait : nswf.bulk_wait;
}
int ReleaseMutex(void *handle) {
  assert(handle == (void *)(uintptr_t)41 || handle == (void *)(uintptr_t)42);
  nswf.releases++;
  return !nswf_bad(handle == (void *)(uintptr_t)41 ? "outer-release"
                                                   : "bulk-release");
}
int CloseHandle(void *handle) {
  assert(handle == (void *)(uintptr_t)40 || handle == (void *)(uintptr_t)41 ||
         handle == (void *)(uintptr_t)42);
  nswf.closes++;
  return !nswf_bad(handle == (void *)(uintptr_t)40   ? "device-close"
                   : handle == (void *)(uintptr_t)41 ? "outer-close"
                                                     : "bulk-close");
}
int DeviceIoControl(void *handle, uint32_t code, void *input, uint32_t in_bytes,
                    void *output, uint32_t out_bytes, uint32_t *actual,
                    void *overlapped) {
  assert(handle == (void *)(uintptr_t)40 && input && actual && !overlapped);
  nswf.controls++;
  uint32_t *v = input;
  nswf.last_control_input = input;
  nswf.last_control_output = output;
  *actual = 0;
  if (code == 0x22600c) {
    assert(in_bytes == 4 && out_bytes == 4 && output && v[0] < 3);
    if (nswf_bad("timeout-get"))
      return 0;
    *(uint32_t *)output = nswf.timeouts[v[0]];
    *actual = 4;
    return 1;
  }
  assert(code == 0x22a008 && in_bytes == 8 && !out_bytes && !output &&
         v[0] <= 3);
  if (nswf_bad(v[0] == 3 ? "timeout-set" : "timeout-restore"))
    return 0;
  if (v[0] == 3)
    for (unsigned i = 0; i < 3; i++)
      nswf.timeouts[i] = v[1];
  else
    nswf.timeouts[v[0]] = v[1];
  return 1;
}
int WriteFile(void *handle, const void *data, uint32_t n, uint32_t *actual,
              void *overlapped) {
  assert(handle == (void *)(uintptr_t)40 && data &&
         n < sizeof(nswf.last_request) && actual && !overlapped);
  nswf.writes++;
  nswf.last_io_buffer = (void *)data;
  nswf.last_io_count = actual;
  *actual = 0;
  if (nswf_bad("write"))
    return 0;
  memcpy(nswf.last_request, data, n);
  nswf.last_request[n] = 0;
  nswf.at = 0;
  *actual = nswf.over_count ? n + 1 : nswf.short_write ? n - 1 : n;
  return 1;
}
int ReadFile(void *handle, void *data, uint32_t n, uint32_t *actual,
             void *overlapped) {
  assert(handle == (void *)(uintptr_t)40 && data && n == 4096 && actual &&
         !overlapped);
  nswf.reads++;
  nswf.last_io_buffer = data;
  nswf.last_io_count = actual;
  *actual = 0;
  if (nswf_bad("read"))
    return 0;
  if (nswf.change_thread)
    nswf.thread = 2;
  if (nswf.read_zero)
    return 1;
  uint32_t bytes = nswf.reply_bytes - nswf.at;
  if (bytes > 17)
    bytes = 17;
  memcpy(data, nswf.reply + nswf.at, bytes);
  nswf.at += bytes;
  *actual = bytes;
  return 1;
}
#endif
