/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "status_ews_win32.h"
static const struct nsw_guid ews_guid = {
    0x4cf4b43d,
    0x4834,
    0x4595,
    {0x9d, 0x59, 0x9f, 0x1f, 0xeb, 0x68, 0xb4, 0xd1}};
static void zero(void *p, size_t n) {
  unsigned char *b = p;
  for (size_t i = 0; i < n; i++)
    b[i] = 0;
}
static unsigned lower(unsigned c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }
static int fail(struct nsw_state *s, uint32_t code) {
  s->error = code ? code : 1;
  s->blocked = 1;
  SetLastError(s->error);
  return 0;
}
static int quarantine(struct nsw_state *s, uint32_t code) {
  s->cleanup_failed = 1;
  return fail(s, code);
}
static int native_failure(struct nsw_state *s) {
  uint32_t code = GetLastError();
  if (code == 997)
    s->pending = 1;
  return fail(s, code);
}
static uint32_t wlen(const uint16_t *p, uint32_t cap) {
  if (!p)
    return cap;
  uint32_t n = 0;
  while (n < cap && p[n])
    n++;
  return n;
}
static int same(const uint16_t *a, const uint16_t *b) {
  while (*a && lower(*a) == lower(*b)) {
    a++;
    b++;
  }
  return lower(*a) == lower(*b);
}
static int copy_string(uint16_t *out, uint32_t cap, const uint16_t *in) {
  uint32_t n = wlen(in, cap);
  if (n == cap)
    return 0;
  for (uint32_t i = 0; i <= n; i++)
    out[i] = in[i];
  return 1;
}
static int close_handle(struct nsw_state *s, void **p) {
  if (!*p)
    return 1;
  if (!CloseHandle(*p))
    return quarantine(s, GetLastError());
  *p = NULL;
  return 1;
}
static int close_info(struct nsw_state *s, void **p) {
  if (!*p)
    return 1;
  if (!SetupDiDestroyDeviceInfoList(*p))
    return quarantine(s, GetLastError());
  *p = NULL;
  return 1;
}
static int free_buffer(struct nsw_state *s, void **p) {
  if (!*p)
    return 1;
  if (LocalFree(*p))
    return quarantine(s, GetLastError());
  *p = NULL;
  return 1;
}
static int close_printer(struct nsw_state *s) {
  if (!s->printer)
    return 1;
  if (!ClosePrinter(s->printer))
    return quarantine(s, GetLastError());
  s->printer = NULL;
  return 1;
}
static int close_key(struct nsw_state *s) {
  if (!s->key)
    return 1;
  int32_t r = RegCloseKey(s->key);
  if (r)
    return quarantine(s, (uint32_t)r);
  s->key = NULL;
  return 1;
}
static int buffer_string(struct nsw_state *s, const uint16_t *p,
                         uint16_t *out) {
  uintptr_t base = (uintptr_t)s->query, at = (uintptr_t)p;
  if (!p || at < base || at - base >= s->query_bytes || (at & 1))
    return fail(s, 13);
  size_t cap = (s->query_bytes - (at - base)) / 2;
  uint32_t limit = cap < NSW_PATH ? (uint32_t)cap : NSW_PATH;
  uint32_t n = wlen(p, limit);
  if (n == limit)
    return fail(s, 13);
  for (uint32_t i = 0; i <= n; i++)
    out[i] = p[i];
  return 1;
}
static int printer_port(struct nsw_state *s, const uint16_t *printer) {
  if (!printer || !printer[0] || wlen(printer, NSW_PATH) == NSW_PATH)
    return fail(s, 87);
  if (!OpenPrinterW(printer, &s->printer, NULL)) {
    if (s->printer)
      return quarantine(s, GetLastError());
    return native_failure(s);
  }
  if (!s->printer)
    return fail(s, 6);
  s->needed = 0;
  int r = GetPrinterW(s->printer, 2, NULL, 0, &s->needed);
  if (r)
    return fail(s, 13);
  if (GetLastError() != 122)
    return native_failure(s);
  if (s->needed < sizeof(struct lmn_printer2) || s->needed > NSW_QUERY_LIMIT)
    return fail(s, 13);
  s->query_bytes = s->needed;
  s->query = LocalAlloc(0x40, s->query_bytes);
  if (!s->query)
    return native_failure(s);
  if (!GetPrinterW(s->printer, 2, s->query, s->query_bytes, &s->needed))
    return native_failure(s);
  if (s->needed > s->query_bytes || s->needed < sizeof(struct lmn_printer2))
    return fail(s, 13);
  struct lmn_printer2 *info = s->query;
  if (!buffer_string(s, info->port, s->port))
    return 0;
  if (info->server) {
    if (!buffer_string(s, info->server, s->device_port))
      return 0;
    if (s->device_port[0])
      return fail(s, 50);
  }
  uint32_t n = wlen(s->port, NSW_PATH);
  if (n < 4 || n > 32 || lower(s->port[0]) != 'u' || lower(s->port[1]) != 's' ||
      lower(s->port[2]) != 'b')
    return fail(s, 50);
  for (uint32_t i = 3; i < n; i++)
    if (s->port[i] < '0' || s->port[i] > '9')
      return fail(s, 50);
  return close_printer(s) && free_buffer(s, &s->query);
}
static int child_port(struct nsw_state *s, uint32_t node, int *matched) {
  *matched = 0;
  zero(s->instance, sizeof(s->instance));
  if (CM_Get_Device_IDW(node, s->instance, NSW_PATH, 0))
    return fail(s, 31);
  if (!s->instance[0] || wlen(s->instance, NSW_PATH) == NSW_PATH)
    return fail(s, 13);
  s->child_info = SetupDiCreateDeviceInfoList(NULL, NULL);
  if (s->child_info == (void *)(intptr_t)-1) {
    s->child_info = NULL;
    return native_failure(s);
  }
  if (!s->child_info)
    return fail(s, 6);
  zero(&s->child_data, sizeof(s->child_data));
  s->child_data.size = sizeof(s->child_data);
  if (!SetupDiOpenDeviceInfoW(s->child_info, s->instance, NULL, 0,
                              &s->child_data))
    return native_failure(s);
  s->key =
      SetupDiOpenDevRegKey(s->child_info, &s->child_data, 1, 0, 1, 0x20019);
  if (s->key == (void *)(intptr_t)-1) {
    s->key = NULL;
    uint32_t code = GetLastError();
    if (code != 2)
      return fail(s, code);
    return close_info(s, &s->child_info);
  }
  if (!s->key)
    return fail(s, 6);
  uint32_t type = 0, n = sizeof(s->device_port);
  zero(s->device_port, sizeof(s->device_port));
  int32_t r =
      RegQueryValueExW(s->key, u"PortName", NULL, &type, s->device_port, &n);
  if (r && r != 2)
    return fail(s, (uint32_t)r);
  if (!r) {
    if (type != 1 || n < 2 || n > sizeof(s->device_port) || (n & 1))
      return fail(s, 13);
    uint32_t chars = wlen(s->device_port, n / 2);
    if (chars == n / 2 || 2 * (chars + 1) != n)
      return fail(s, 13);
    *matched = same(s->port, s->device_port);
  }
  return close_key(s) && close_info(s, &s->child_info);
}
static int interface_matches(struct nsw_state *s, uint32_t node, int *matched) {
  uint32_t parent = 0, child = 0;
  *matched = 0;
  if (CM_Get_Parent(&parent, node, 0))
    return fail(s, 31);
  uint32_t r = CM_Get_Child(&child, parent, 0);
  if (r == 13)
    return 1;
  if (r)
    return fail(s, 31);
  for (unsigned i = 0; i < 64; i++) {
    for (unsigned j = 0; j < i; j++)
      if (s->visited[j] == child)
        return fail(s, 13);
    s->visited[i] = child;
    uint32_t grandchild = 0;
    r = CM_Get_Child(&grandchild, child, 0);
    if (!r) {
      int found = 0;
      if (!child_port(s, grandchild, &found))
        return 0;
      if (found && (*matched)++)
        return fail(s, 183);
    } else if (r != 13)
      return fail(s, 31);
    r = CM_Get_Sibling(&child, child, 0);
    if (r == 13)
      return 1;
    if (r)
      return fail(s, 31);
  }
  return fail(s, 234);
}
static int discover(struct nsw_state *s) {
  s->interfaces = SetupDiGetClassDevsW(&ews_guid, NULL, NULL, 0x12);
  if (s->interfaces == (void *)(intptr_t)-1) {
    s->interfaces = NULL;
    return native_failure(s);
  }
  if (!s->interfaces)
    return fail(s, 6);
  for (uint32_t i = 0; i < 256; i++) {
    zero(&s->interface_data, sizeof(s->interface_data));
    s->interface_data.size = sizeof(s->interface_data);
    if (!SetupDiEnumDeviceInterfaces(s->interfaces, NULL, &ews_guid, i,
                                     &s->interface_data)) {
      if (GetLastError() != 259)
        return native_failure(s);
      if (s->matched != 1)
        return fail(s, 1168);
      return close_info(s, &s->interfaces);
    }
    s->needed = 0;
    zero(&s->device_data, sizeof(s->device_data));
    s->device_data.size = sizeof(s->device_data);
    int r = SetupDiGetDeviceInterfaceDetailW(s->interfaces, &s->interface_data,
                                             NULL, 0, &s->needed, NULL);
    if (r)
      return fail(s, 13);
    if (GetLastError() != 122)
      return native_failure(s);
    if (s->needed < 6 || s->needed > 4 + 2 * NSW_PATH)
      return fail(s, 13);
    s->detail_bytes = s->needed;
    s->detail = LocalAlloc(0x40, s->detail_bytes);
    if (!s->detail)
      return native_failure(s);
    *(uint32_t *)s->detail = NSW_DETAIL_CB;
    if (!SetupDiGetDeviceInterfaceDetailW(s->interfaces, &s->interface_data,
                                          s->detail, s->detail_bytes,
                                          &s->needed, &s->device_data))
      return native_failure(s);
    if (s->needed > s->detail_bytes || s->needed < 6)
      return fail(s, 13);
    uint16_t *path = (uint16_t *)((unsigned char *)s->detail + 4);
    uint32_t cap = (s->needed - 4) / 2, n = wlen(path, cap);
    if (n == cap || n < 5 || n >= NSW_PATH)
      return fail(s, 13);
    if (path[0] != '\\' || path[1] != '\\' || path[2] != '?' || path[3] != '\\')
      return fail(s, 13);
    int matched = 0;
    if (!interface_matches(s, s->device_data.instance, &matched))
      return 0;
    if (matched) {
      if (++s->matched != 1)
        return fail(s, 183);
      if (!copy_string(s->path, NSW_PATH, path))
        return fail(s, 111);
    }
    if (!free_buffer(s, &s->detail))
      return 0;
  }
  return fail(s, 234);
}
static int mutex_name(struct nsw_state *s, int bulk) {
  static const uint16_t outer[] =
      u"Global\\{11EF4920-F691-470b-AD55-DEFF58739895}_";
  static const uint16_t prefix[] = u"Global\\", tail[] = u"_mutex";
  const uint16_t *head = bulk ? prefix : outer,
                 *target = bulk ? s->path + 4 : s->port;
  uint32_t at = 0;
  for (unsigned i = 0; head[i]; i++) {
    if (at + 1 >= NSW_PATH)
      return fail(s, 111);
    s->mutex_name[at++] = head[i];
  }
  for (unsigned i = 0; target[i]; i++) {
    if (at + 1 >= NSW_PATH || target[i] == '\\')
      return fail(s, 111);
    s->mutex_name[at++] = target[i];
  }
  if (!bulk)
    for (unsigned i = 0; tail[i]; i++) {
      if (at + 1 >= NSW_PATH)
        return fail(s, 111);
      s->mutex_name[at++] = tail[i];
    }
  s->mutex_name[at] = 0;
  return 1;
}
static int acquire(struct nsw_state *s, int bulk) {
  if (!mutex_name(s, bulk))
    return 0;
  void **p = bulk ? &s->bulk : &s->outer;
  uint32_t *owned = bulk ? &s->bulk_owned : &s->outer_owned;
  *p = CreateMutexW(NULL, 0, s->mutex_name);
  if (!*p)
    return native_failure(s);
  uint32_t r = WaitForSingleObject(*p, s->mutex_ms);
  if (r == 0 || r == 0x80) {
    *owned = 1;
    if (!r)
      return 1;
    return fail(s, 735);
  }
  return fail(s, r == 258 ? 258 : r == UINT32_MAX ? GetLastError() : 13);
}
static int control(struct nsw_state *s, uint32_t code, uint32_t in_bytes,
                   uint32_t out_bytes) {
  s->control_actual = 0;
  s->control_output = 0;
  if (!DeviceIoControl(s->device, code, s->control_input, in_bytes,
                       out_bytes ? &s->control_output : NULL, out_bytes,
                       &s->control_actual, NULL))
    return native_failure(s);
  return s->control_actual == out_bytes ? 1 : fail(s, 13);
}
static int timeouts(struct nsw_state *s) {
  for (unsigned i = 0; i < 3; i++) {
    s->control_input[0] = i;
    if (!control(s, 0x22600c, 4, 4))
      return 0;
    s->timeout[i] = s->control_output;
  }
  s->control_input[0] = 3;
  s->control_input[1] = s->io_ms;
  s->dirty = 7;
  return control(s, 0x22a008, 8, 0);
}
static int cleanup(struct nsw_state *s) {
  if (s->cleanup_failed || s->pending)
    return 0;
  if ((s->outer_owned || s->bulk_owned) && GetCurrentThreadId() != s->issuer)
    return fail(s, 170);
  for (unsigned i = 0; i < 3; i++)
    if (s->dirty & (1u << i)) {
      s->control_input[0] = i;
      s->control_input[1] = s->timeout[i];
      if (!control(s, 0x22a008, 8, 0))
        return quarantine(s, s->error);
      s->dirty &= ~(1u << i);
    }
  if (!close_handle(s, &s->device))
    return 0;
  if (s->bulk_owned) {
    if (!ReleaseMutex(s->bulk))
      return quarantine(s, GetLastError());
    s->bulk_owned = 0;
  }
  if (!close_handle(s, &s->bulk))
    return 0;
  if (s->outer_owned) {
    if (!ReleaseMutex(s->outer))
      return quarantine(s, GetLastError());
    s->outer_owned = 0;
  }
  return close_handle(s, &s->outer) && close_key(s) &&
         close_info(s, &s->child_info) && close_info(s, &s->interfaces) &&
         free_buffer(s, &s->detail) && free_buffer(s, &s->query) &&
         close_printer(s);
}
static int write_request(void *ctx, const void *data, uint32_t n,
                         uint32_t *actual) {
  struct nsw_state *s = ctx;
  *actual = 0;
  s->io_actual = 0;
  s->writes++;
  if (!WriteFile(s->device, data, n, &s->io_actual, NULL)) {
    native_failure(s);
    return s->pending ? -1 : 0;
  }
  if (s->io_actual > n)
    return fail(s, 1117);
  *actual = s->io_actual;
  return 1;
}
static int read_reply(void *ctx, void *data, uint32_t n, uint32_t *actual) {
  struct nsw_state *s = ctx;
  *actual = 0;
  s->io_actual = 0;
  s->reads++;
  if (!ReadFile(s->device, data, n, &s->io_actual, NULL)) {
    native_failure(s);
    return s->pending ? -1 : 0;
  }
  if (s->io_actual > n)
    return fail(s, 1117);
  *actual = s->io_actual;
  return 1;
}
int LM_CALL nsw_run(struct nsw_state *s, const uint16_t *printer,
                    struct nse_exchange *exchange, uint32_t operation) {
  if (!s || !exchange || (operation != NSE_SERIAL && operation != NSE_CANCEL) ||
      exchange->attempted)
    return 0;
  if (s->busy || s->blocked || s->cleanup_failed || s->pending ||
      (s->magic && s->magic != NSW_MAGIC))
    return 0;
  uint32_t mutex_ms = s->mutex_ms ? s->mutex_ms : 5000,
           io_ms = s->io_ms ? s->io_ms : 5000;
  if (s->printer || s->query || s->interfaces || s->detail || s->child_info ||
      s->key || s->device || s->bulk || s->outer)
    return 0;
  zero(s, sizeof(*s));
  s->magic = NSW_MAGIC;
  s->busy = 1;
  s->issuer = GetCurrentThreadId();
  s->mutex_ms = mutex_ms;
  s->io_ms = io_ms;
  int result = 0;
  if (!printer_port(s, printer) || !discover(s) || !acquire(s, 0))
    goto done;
  s->device = CreateFileW(s->path, 0xc0000000, 1, NULL, 3, 0, NULL);
  if (s->device == (void *)(intptr_t)-1) {
    s->device = NULL;
    native_failure(s);
    goto done;
  }
  if (!s->device) {
    fail(s, 6);
    goto done;
  }
  if (!acquire(s, 1) || !timeouts(s))
    goto done;
  struct nse_transport transport = {s, write_request, read_reply};
  result = nse_run(exchange, &transport, operation);
  if (!result)
    fail(s, s->error ? s->error : exchange->error);
done: {
  uint32_t code = s->error;
  int closed = cleanup(s);
  s->busy = 0;
  if (!closed)
    return 0;
  if (!result) {
    s->error = code ? code : 1;
    SetLastError(s->error);
  }
  return result;
}
}
int LM_CALL nsw_close(struct nsw_state *s) {
  if (!s || s->busy || (s->magic && s->magic != NSW_MAGIC))
    return 0;
  if (!s->magic)
    return !s->printer && !s->query && !s->interfaces && !s->detail &&
           !s->child_info && !s->key && !s->outer && !s->bulk && !s->device &&
           !s->pending && !s->dirty && !s->outer_owned && !s->bulk_owned;
  if (!cleanup(s))
    return 0;
  s->magic = 0;
  return 1;
}
