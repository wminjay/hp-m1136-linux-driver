/* SPDX-License-Identifier: GPL-2.0-or-later. In-memory Win32 files, real
 * pthreads. */
#define _POSIX_C_SOURCE 200809L
#include "language_monitor_cache.h"
#define LM_WORKERS_FIXTURE_LINKAGE static __attribute__((unused))
#define main old_workers_main
#define GetProcAddress old_GetProcAddress
#define CloseHandle old_CloseHandle
#define WideCharToMultiByte old_WideCharToMultiByte
#include "test_language_monitor_workers.c"
#undef main
#undef LM_WORKERS_FIXTURE_LINKAGE
#undef GetProcAddress
#undef CloseHandle
#undef WideCharToMultiByte
struct file_record {
  char name[260];
  unsigned char data[32768];
  uint32_t bytes, exists, open, flushed, acl;
};
struct file_handle {
  uint32_t type, closed, position, delete_on_close;
  struct file_record *file;
};
static struct {
  struct lmc_state cache;
  struct file_record files[64];
  struct file_handle *handles[256];
  unsigned files_n, handles_n;
  unsigned creates, file_closes, reads, writes, flushes, profiles,
      profile_flushes, converts, directories, versions, moves, replaces,
      deletes, reg_calls;
  unsigned reg_value, reg_fail, reg_size, dir_fail, dir_long, dir_existing,
      version_first_fail;
  unsigned read_fail, read_short, read_over, size_fail, oversize, write_fail,
      write_short, write_over, flush_fail, file_close_fail, profile_fail,
      convert_fail, replace_fail, replace_moved, move_fail, move_race,
      delete_fail, prune_fail, collision, lock_fail, reentry;
  unsigned reentry_result;
  uint32_t last_flags;
  unsigned char original[32768];
  unsigned original_bytes;
  char original_path[260];
} g;
static void narrow(const uint16_t *in, char *out) {
  unsigned i = 0;
  while (in && in[i]) {
    assert(i < 259 && in[i] < 128);
    out[i] = (char)in[i];
    i++;
  }
  out[i] = 0;
}
static void widen(const char *in, uint16_t *out) {
  unsigned i = 0;
  while (in[i]) {
    assert(i < 259);
    out[i] = (unsigned char)in[i];
    i++;
  }
  out[i] = 0;
}
static struct file_record *record(const char *name, int create) {
  for (unsigned i = 0; i < g.files_n; i++)
    if (!strcmp(g.files[i].name, name))
      return &g.files[i];
  if (!create)
    return NULL;
  assert(g.files_n < 64);
  struct file_record *p = &g.files[g.files_n++];
  strcpy(p->name, name);
  p->acl = 77;
  return p;
}
static void seed(const char *name, const void *data, unsigned n) {
  struct file_record *p = record(name, 1);
  assert(n < sizeof(p->data));
  p->exists = 1;
  p->bytes = n;
  p->flushed = 1;
  memcpy(p->data, data, n);
  p->data[n] = 0;
}
static int api_fail(void) {
  last_error = 5;
  return 0;
}
static uint32_t get_data(void *p, const char *name, uint32_t *type, void *data,
                    uint32_t bytes, uint32_t *needed) {
  assert(p && !strcmp(name, "UTEnc") && bytes == 4);
  g.reg_calls++;
  *type = 4;
  *needed = g.reg_size ? 5 : 4;
  *(uint32_t *)data = g.reg_value;
  return g.reg_fail ? 5 : 0;
}
static int driver_directory(const uint16_t *server, const uint16_t *environment,
                            uint32_t level, void *buffer, uint32_t bytes,
                            uint32_t *needed) {
  assert(!server && !environment && level == 1 && bytes == 520);
  if (g.dir_fail)
    return api_fail();
  if (g.dir_long) {
    for (unsigned i = 0; i < 260; i++)
      ((uint16_t *)buffer)[i] = 'x';
    *needed = 520;
    return 1;
  }
  widen("C:\\drivers\\x64", buffer);
  *needed = (uint32_t)(strlen("C:\\drivers\\x64") + 1) * 2;
  return 1;
}
void *GetProcAddress(void *module, const char *name) {
  if (!strcmp(name, "GetPrinterDataA"))
    return (void *)get_data;
  if (!strcmp(name, "GetPrinterDriverDirectoryW"))
    return (void *)driver_directory;
  return old_GetProcAddress(module, name);
}
int GetVersionExA(struct lmc_osversion *v) {
  g.versions++;
  assert(v->bytes == (g.versions == 1 ? 156 : 148));
  if (g.version_first_fail && g.versions == 1)
    return api_fail();
  v->major = 6;
  return 1;
}
uint32_t GetCurrentProcessId(void) { return 1136; }
int CreateDirectoryW(const uint16_t *path, void *security) {
  char name[260];
  narrow(path, name);
  assert(!security && strstr(name, "\\UT\\"));
  g.directories++;
  if (g.dir_existing) {
    last_error = 183;
    return 0;
  }
  return 1;
}
int MultiByteToWideChar(uint32_t page, uint32_t flags, const char *input, int n,
                        uint16_t *out, int cap) {
  assert(!page && !flags && input && n > 0 && out && cap == 259);
  g.converts++;
  if (g.convert_fail == g.converts)
    return api_fail();
  if (n > cap) {
    last_error = 122;
    return 0;
  }
  for (int i = 0; i < n; i++)
    out[i] = (unsigned char)input[i];
  return n;
}
int WideCharToMultiByte(uint32_t page, uint32_t flags, const uint16_t *input,
                        int n, char *out, int cap, const char *fallback,
                        int *used) {
  assert(!page && !flags && input && n > 0 && out && !fallback && !used);
  if (n > cap) {
    last_error = 122;
    return 0;
  }
  for (int i = 0; i < n; i++)
    out[i] = input[i] < 128 ? (char)input[i] : '?';
  return n;
}
void *CreateFileW(const uint16_t *path, uint32_t access, uint32_t share,
                  void *security, uint32_t disposition, uint32_t flags,
                  void *template) {
  char name[260];
  narrow(path, name);
  assert(!share && !security && !template);
  g.creates++;
  g.last_flags = flags;
  assert(disposition == 1 || disposition == 3 || disposition == 4);
  if (disposition == 4 && g.lock_fail) {
    last_error = 32;
    return (void *)UINTPTR_MAX;
  }
  if (disposition == 1 && g.collision) {
    g.collision--;
    last_error = 80;
    return (void *)UINTPTR_MAX;
  }
  struct file_record *p = record(name, disposition != 3);
  if (disposition == 3 && (!p || !p->exists)) {
    last_error = 2;
    return (void *)UINTPTR_MAX;
  }
  if (disposition == 1 && p->exists) {
    last_error = 80;
    return (void *)UINTPTR_MAX;
  }
  if (p->open) {
    last_error = 32;
    return (void *)UINTPTR_MAX;
  }
  if (disposition == 1 || !p->exists) {
    p->exists = 1;
    p->bytes = 0;
    p->data[0] = 0;
    p->flushed = 0;
  }
  assert(access == (disposition == 3   ? 0x80000000u
                    : disposition == 4 ? 0xc0000000u
                                       : 0x40000000u));
  struct file_handle *f = calloc(1, sizeof(*f));
  assert(f && g.handles_n < 256);
  f->type = 3;
  f->file = p;
  f->delete_on_close = !!(flags & 0x04000000u);
  g.handles[g.handles_n++] = f;
  p->open++;
  return f;
}
int CloseHandle(void *handle) {
  if (((struct file_handle *)handle)->type != 3)
    return old_CloseHandle(handle);
  struct file_handle *f = handle;
  assert(!f->closed && f->file->open);
  h.closes++;
  g.file_closes++;
  if (g.file_close_fail == g.file_closes) {
    last_error = 6;
    return 0;
  }
  f->closed = 1;
  f->file->open--;
  if (f->delete_on_close)
    f->file->exists = 0;
  return 1;
}
uint32_t GetFileSize(void *handle, uint32_t *high) {
  struct file_handle *f = handle;
  assert(f->type == 3 && !f->closed && high);
  *high = 0;
  if (g.size_fail) {
    last_error = 5;
    return UINT32_MAX;
  }
  return g.oversize ? g.cache.budget + 1 : f->file->bytes;
}
int ReadFile(void *handle, void *data, uint32_t n, uint32_t *actual,
             void *overlap) {
  struct file_handle *f = handle;
  assert(f->type == 3 && !f->closed && data && !overlap && n == f->file->bytes);
  g.reads++;
  if (g.read_fail) {
    *actual = 0;
    return api_fail();
  }
  *actual = g.read_short ? n - 1 : n;
  memcpy(data, f->file->data, *actual);
  if (g.read_over)
    *actual = n + 1;
  return 1;
}
int WriteFile(void *handle, const void *data, uint32_t n, uint32_t *actual,
              void *overlap) {
  struct file_handle *f = handle;
  assert(f->type == 3 && !f->closed && data && !overlap &&
         n < sizeof(f->file->data));
  g.writes++;
  if (g.write_fail) {
    *actual = 0;
    return api_fail();
  }
  *actual = g.write_short ? n - 1 : n;
  memcpy(f->file->data, data, *actual);
  f->file->bytes = *actual;
  f->file->data[*actual] = 0;
  f->file->flushed = 0;
  if (g.write_over)
    *actual = n + 1;
  return 1;
}
int FlushFileBuffers(void *handle) {
  struct file_handle *f = handle;
  assert(f->type == 3 && !f->closed);
  g.flushes++;
  if (g.flush_fail)
    return api_fail();
  f->file->flushed = 1;
  return 1;
}
int DeleteFileW(const uint16_t *path) {
  char name[260];
  narrow(path, name);
  g.deletes++;
  if (g.delete_fail)
    return api_fail();
  if (g.prune_fail && !strstr(name, ".tmp"))
    return api_fail();
  struct file_record *p = record(name, 0);
  if (!p || !p->exists) {
    last_error = 2;
    return 0;
  }
  assert(!p->open);
  p->exists = 0;
  return 1;
}
int MoveFileExW(const uint16_t *old, const uint16_t *next, uint32_t flags) {
  char a[260], b[260];
  narrow(old, a);
  narrow(next, b);
  g.moves++;
  assert(flags == 8);
  if (g.move_fail)
    return api_fail();
  struct file_record *source = record(a, 0), *target = record(b, 1);
  assert(source && source->exists && !source->open && source->flushed);
  if (g.move_race)
    seed(b, "raced", 5);
  if (target->exists) {
    last_error = 183;
    return 0;
  }
  memcpy(target->data, source->data, source->bytes + 1);
  target->bytes = source->bytes;
  target->exists = 1;
  target->flushed = 1;
  source->exists = 0;
  return 1;
}
int ReplaceFileW(const uint16_t *old, const uint16_t *next,
                 const uint16_t *backup, uint32_t flags, void *exclude,
                 void *reserved) {
  char a[260], b[260], c[260];
  narrow(old, a);
  narrow(next, b);
  narrow(backup, c);
  assert(backup && c[0] && !flags && !exclude && !reserved);
  g.replaces++;
  struct file_record *target = record(a, 0), *source = record(b, 0),
                     *saved = record(c, 1);
  assert(target && target->exists && !target->open && source &&
         source->exists && !source->open && source->flushed && !saved->exists);
  if (g.replace_fail)
    return api_fail();
  memcpy(saved->data, target->data, target->bytes + 1);
  saved->bytes = target->bytes;
  saved->exists = 1;
  saved->acl = target->acl;
  if (g.replace_moved) {
    target->exists = 0;
    last_error = 1177;
    return 0;
  }
  memcpy(target->data, source->data, source->bytes + 1);
  target->bytes = source->bytes;
  target->flushed = 1;
  source->exists = 0;
  return 1;
}
static int same(const char *a, const char *b, size_t n) {
  for (size_t i = 0; i < n; i++) {
    unsigned char x = (unsigned char)a[i], y = (unsigned char)b[i];
    if (x >= 'A' && x <= 'Z')
      x += 32;
    if (y >= 'A' && y <= 'Z')
      y += 32;
    if (x != y)
      return 0;
  }
  return 1;
}
int WritePrivateProfileStringW(const uint16_t *section, const uint16_t *key,
                               const uint16_t *value, const uint16_t *path) {
  char name[260];
  narrow(path, name);
  struct file_record *p = record(name, 0);
  assert(p && p->exists && !p->open);
  if (!section && !key && !value) {
    g.profile_flushes++;
    return 0;
  }
  g.profiles++;
  if (g.profile_fail)
    return api_fail();
  char sec[260], k[260], v[260];
  narrow(section, sec);
  narrow(key, k);
  narrow(value, v);
  if (g.reentry) {
    const char body[] = "Nested = 1\r\n";
    g.reentry_result =
        (unsigned)lmc_store(&g.cache, "Memory", body, sizeof(body) - 1);
  }
  char row[800], head[264];
  int row_n = snprintf(row, sizeof(row), "%s=%s\r\n", k, v),
      head_n = snprintf(head, sizeof(head), "[%s]", sec);
  assert(row_n > 0 && head_n > 0);
  size_t at = 0, insert = p->bytes, end = p->bytes;
  int in = 0, found = 0;
  while (at < p->bytes) {
    size_t next = at;
    while (next < p->bytes && p->data[next] != '\n')
      next++;
    if (next < p->bytes)
      next++;
    size_t content = next - at;
    while (content && (p->data[at + content - 1] == '\n' ||
                       p->data[at + content - 1] == '\r'))
      content--;
    if (content && p->data[at] == '[') {
      if (in) {
        insert = at;
        end = at;
        break;
      }
      in = content == (size_t)head_n &&
           same((char *)p->data + at, head, content);
      if (in) {
        found = 1;
        insert = end = next;
      }
    } else if (in) {
      size_t key_n = 0;
      while (key_n < content && p->data[at + key_n] != '=')
        key_n++;
      if (key_n < content && key_n == strlen(k) &&
          same((char *)p->data + at, k, key_n)) {
        insert = at;
        end = next;
        break;
      }
      insert = end = next;
    }
    at = next;
  }
  unsigned char out[32768];
  size_t n = 0;
  if (!found) {
    memcpy(out, p->data, p->bytes);
    n = p->bytes;
    if (n && out[n - 1] != '\n') {
      out[n++] = '\r';
      out[n++] = '\n';
    }
    memcpy(out + n, head, (size_t)head_n);
    n += (size_t)head_n;
    out[n++] = '\r';
    out[n++] = '\n';
    memcpy(out + n, row, (size_t)row_n);
    n += (size_t)row_n;
  } else {
    memcpy(out, p->data, insert);
    n = insert;
    memcpy(out + n, row, (size_t)row_n);
    n += (size_t)row_n;
    memcpy(out + n, p->data + end, p->bytes - end);
    n += p->bytes - end;
  }
  assert(n < sizeof(p->data));
  memcpy(p->data, out, n);
  p->bytes = (uint32_t)n;
  p->data[n] = 0;
  p->flushed = 0;
  return 1;
}
static int init_cache(uint32_t mode, int existing,
                      const struct lmc_config *override) {
  struct lmc_config c = {1, 1, 6, 0, NULL};
  if (override)
    c = *override;
  g.reg_value = mode;
  static const uint16_t port[] = {'U', 'S', 'B', '0', '0', '1', 0};
  int ok = lmc_initialize(&g.cache, "Printer", port, &c);
  if (ok && g.cache.path[0]) {
    narrow(g.cache.path, g.original_path);
    if (existing) {
      static const char old[] = "[Other]\r\nKeep=old\r\n";
      unsigned char encoded[128];
      uint32_t used = 0;
      assert(lmc_encode(&g.cache.codec, g.cache.mode, old, sizeof(old) - 1,
                        encoded, sizeof(encoded), &used));
      seed(g.original_path, encoded, used);
      struct file_record *p = record(g.original_path, 0);
      p->acl = 123;
      memcpy(g.original, p->data, p->bytes);
      g.original_bytes = p->bytes;
    }
  }
  return ok;
}
static int unchanged(void) {
  struct file_record *p = record(g.original_path, 0);
  return p && p->exists && p->bytes == g.original_bytes &&
         !memcmp(p->data, g.original, g.original_bytes);
}
static int store_memory(const char *body) {
  return lmc_store(&g.cache, "Memory", body, (uint32_t)strlen(body));
}
static void target_plain(char *out) {
  struct file_record *p = record(g.original_path, 0);
  assert(p && p->exists);
  uint32_t used = 0;
  assert(lmc_decode(&g.cache.codec, g.cache.mode, p->data, p->bytes, out, 32768,
                    &used));
  assert(used < 32768);
  out[used] = 0;
}
static void normal_close(void) {
  assert(lmc_close(&g.cache) && !g.cache.magic && !g.cache.cs_owned);
}
static uint32_t read32(FILE *file) {
  unsigned char bytes[4];
  assert(fread(bytes, 1, 4, file) == 4);
  return (uint32_t)bytes[0] | (uint32_t)bytes[1] << 8 |
         (uint32_t)bytes[2] << 16 | (uint32_t)bytes[3] << 24;
}
static void cache_oracles(const char *path) {
  FILE *file = fopen(path, "rb");
  assert(file);
  char magic[8];
  assert(fread(magic, 1, 8, file) == 8 && !memcmp(magic, "CACHEO1\0", 8));
  uint32_t count = read32(file);
  assert(count == 1458);
  struct lmc_codec codec;
  unsigned char last_key[99] = {0};
  uint32_t last_n = 0;
  unsigned char key[99], raw[16384], encrypted[16384], plain[16384],
      output[16384];
  for (uint32_t i = 0; i < count; i++) {
    uint32_t key_n = read32(file), mode = read32(file), n = read32(file),
             e = read32(file), p = read32(file);
    assert(key_n && key_n <= 99 && mode <= 3 && n <= sizeof(raw) &&
           e <= sizeof(encrypted) && p <= sizeof(plain));
    assert(fread(key, 1, key_n, file) == key_n && fread(raw, 1, n, file) == n &&
           fread(encrypted, 1, e, file) == e && fread(plain, 1, p, file) == p);
    if (key_n != last_n || memcmp(key, last_key, key_n)) {
      assert(lmc_key(&codec, key, key_n));
      memcpy(last_key, key, key_n);
      last_n = key_n;
    }
    if (!mode) {
      assert(n == 8 && e == 8 && p == 8);
      memcpy(output, raw, 8);
      assert(lmc_block(&codec, output, 0) && !memcmp(output, encrypted, 8));
      assert(lmc_block(&codec, output, 1) && !memcmp(output, plain, 8));
    } else {
      uint32_t used = 0;
      assert(lmc_encode(&codec, mode, raw, n, output, sizeof(output), &used) &&
             used == e && !memcmp(output, encrypted, e));
      assert(lmc_decode(&codec, mode, encrypted, e, output, sizeof(output),
                        &used) &&
             used == p && !memcmp(output, plain, p));
    }
  }
  assert(fgetc(file) == EOF && !fclose(file));
  puts("1458 independent cache vectors passed");
}
int main(int argc, char **argv) {
  assert(argc == 2 || argc == 3);
  if (argc == 3) {
    assert(!strcmp(argv[1], "oracles"));
    cache_oracles(argv[2]);
    return 0;
  }
  const char *s = argv[1];
  assert(!pthread_mutex_init(&h.mutex, NULL) &&
         !pthread_cond_init(&h.cv, NULL));
  const char body[] = "TOTAL = 42\r\n";
  if (!strcmp(s, "invalid")) {
    struct lmc_config c = {0};
    assert(!lmc_initialize(NULL, NULL, NULL, &c) && !lmc_close(NULL) &&
           !lmc_release_worker(NULL) && !lmc_store(NULL, NULL, NULL, 0) &&
           !lmc_worker_initialize(NULL, NULL, NULL, NULL, NULL));
  } else if (!strcmp(s, "mode-disabled") || !strcmp(s, "unicode-off") ||
             !strcmp(s, "fallback") || !strcmp(s, "registry-zero") ||
             !strcmp(s, "registry-invalid")) {
    struct lmc_config c = {2, 1, 6, 0, NULL};
    if (!strcmp(s, "unicode-off"))
      c.unicode = 0;
    if (!strcmp(s, "fallback"))
      g.reg_fail = 1;
    uint32_t value = !strcmp(s, "mode-disabled")      ? 4
                     : !strcmp(s, "registry-zero")    ? 0
                     : !strcmp(s, "registry-invalid") ? 99
                                                      : 2;
    assert(init_cache(value, 0, &c));
    assert(g.cache.mode == (!strcmp(s, "fallback") ? 2
                            : value == 0           ? 3
                            : value > 3            ? 0
                                                   : value));
    if (!g.cache.mode || !c.unicode)
      assert(store_memory(body) == 0 && !g.creates);
    normal_close();
  } else if (!strcmp(s, "registry-size")) {
    g.reg_size = 1;
    assert(!init_cache(3, 0, NULL) && g.cache.blocked &&
           g.cache.printer_handle);
  } else if (!strcmp(s, "directory-fail") || !strcmp(s, "directory-long")) {
    g.dir_fail = !strcmp(s, "directory-fail");
    g.dir_long = !strcmp(s, "directory-long");
    assert(!init_cache(3, 0, NULL));
    assert(g.dir_fail ? !g.cache.magic : g.cache.blocked);
  } else if (!strcmp(s, "directory-existing") || !strcmp(s, "old-directory") ||
             !strcmp(s, "version-fallback")) {
    struct lmc_config c = {1, 1, 6, 0, NULL};
    if (!strcmp(s, "directory-existing"))
      g.dir_existing = 1;
    if (!strcmp(s, "old-directory"))
      c.os_major = 4;
    if (!strcmp(s, "version-fallback")) {
      c.os_major = 0;
      g.version_first_fail = 1;
    }
    assert(init_cache(3, 0, &c));
    assert(strstr(g.original_path,
                  !strcmp(s, "old-directory") ? "\\2\\UT\\" : "\\3\\UT\\"));
    assert(!strcmp(s, "version-fallback") ? g.versions == 2 : g.versions == 0);
    normal_close();
  } else if (!strcmp(s, "empty-port") || !strcmp(s, "long-port") ||
             !strcmp(s, "printer-long")) {
    struct lmc_config c = {1, 1, 6, 0, NULL};
    uint16_t port[300];
    for (unsigned i = 0; i < 299; i++)
      port[i] = 'x';
    port[299] = 0;
    if (!strcmp(s, "empty-port"))
      port[0] = 0;
    char printer[300];
    memset(printer, 'x', 299);
    printer[299] = 0;
    assert(!lmc_initialize(
        &g.cache, !strcmp(s, "printer-long") ? printer : "Printer", port, &c));
    assert(!g.cache.magic);
  } else if (!strcmp(s, "key-empty") || !strcmp(s, "key-long") ||
             !strcmp(s, "plaintext-key-ignored")) {
    uint16_t key[120];
    for (unsigned i = 0; i < 119; i++)
      key[i] = 'k';
    key[119] = 0;
    if (!strcmp(s, "key-empty"))
      key[0] = 0;
    struct lmc_config c = {1, 1, 6, 0, key};
    int plain = !strcmp(s, "plaintext-key-ignored");
    assert(init_cache(plain ? 3 : 2, 0, &c) == plain);
    if (plain)
      normal_close();
  } else if (!strcmp(s, "plain") || !strcmp(s, "v1") || !strcmp(s, "v2") ||
             !strcmp(s, "merge") || !strcmp(s, "empty-value") ||
             !strcmp(s, "sentinel") || !strcmp(s, "reentry") ||
             !strcmp(s, "prune-fail") || !strcmp(s, "stage-collision")) {
    uint32_t mode = !strcmp(s, "v1") ? 1 : !strcmp(s, "v2") ? 2 : 3;
    assert(init_cache(mode, !strcmp(s, "merge"), NULL));
    if (!strcmp(s, "reentry"))
      g.reentry = 1;
    if (!strcmp(s, "stage-collision"))
      g.collision = 2;
    if (!strcmp(s, "prune-fail"))
      g.prune_fail = 1;
    const char *text = !strcmp(s, "empty-value") ? "Empty = \r\n"
                       : !strcmp(s, "sentinel")
                           ? "A = 1\r\nMARSLOGEND = end\r\nIgnored = 2\r\n"
                           : body;
    assert(store_memory(text) == 1 && g.cache.commits == 1 &&
           !g.cache.blocked && !g.cache.stage_owned &&
           !g.cache.encoded_stage_owned && !g.cache.backup_owned &&
           !g.cache.lock_handle);
    struct file_record *target = record(g.original_path, 0);
    assert(target && target->exists && target->flushed);
    if (mode != 1) {
      char plain[32768];
      target_plain(plain);
      assert(strstr(plain, "[Memory]"));
      if (!strcmp(s, "merge")) {
        assert(strstr(plain, "Keep=old") && target->acl == 123 &&
               g.replaces == 1);
        assert(store_memory("TOTAL = 43\r\n") == 1);
        target_plain(plain);
        assert(strstr(plain, "TOTAL=43") && !strstr(plain, "TOTAL=42"));
      }
      if (!strcmp(s, "sentinel"))
        assert(!strstr(plain, "Ignored="));
    }
    if (g.reentry)
      assert(!g.reentry_result);
    if (g.prune_fail)
      assert(g.cache.prune_failures == 2);
    normal_close();
  } else if (!strcmp(s, "worker-store") || !strcmp(s, "worker-active-close") ||
             !strcmp(s, "worker-init-fail") || !strcmp(s, "release-alive") ||
             !strcmp(s, "worker-fatal")) {
    assert(init_cache(3, 0, NULL));
    h.all_done = CreateEventW(NULL, 1, 0, NULL);
    struct lmn_config pc = {0};
    pc.all_done = h.all_done;
    pc.os_major = 6;
    assert(lmn_port_initialize(&h.port, "Printer", &pc));
    job(123, 0);
    struct lmw_config wc = config();
    if (!strcmp(s, "worker-init-fail"))
      h.thread_fail = 1;
    int ok = lmc_worker_initialize(&g.cache, &h.worker, &h.base, &h.port, &wc);
    if (!ok) {
      assert(!strcmp(s, "worker-init-fail") && !g.cache.worker &&
             !h.worker.magic);
      normal_close();
    } else {
      assert(!lmc_close(&g.cache) && g.cache.worker == &h.worker);
      assert(!lmc_release_worker(&g.cache));
      assert(lmw_start(&h.worker));
      if (!strcmp(s, "worker-fatal")) {
        static const char old[] = "[Other]\r\nKeep=old\r\n";
        seed(g.original_path, old, sizeof(old) - 1);
        g.replace_fail = 1;
      }
      feed("@PJL INFO UTMEMORY\r\nTOTAL = 42\r\n\f");
      until_frames(1);
      if (!strcmp(s, "worker-fatal")) {
        assert(!WaitForSingleObject(h.worker.reader, 3000));
        struct lmw_snapshot snapshot;
        assert(lmw_snapshot(&h.worker, &snapshot));
        assert(g.cache.blocked && h.worker.blocked && h.worker.reply.blocked &&
               snapshot.reason == LMP_CALLBACK_FAILURE && snapshot.error == 5);
      } else
        assert(g.cache.commits == 1 && g.profiles == 1);
      assert(lmw_stop(&h.worker, 1) && lmw_close(&h.worker));
      assert(lmc_release_worker(&g.cache));
      if (!strcmp(s, "worker-fatal"))
        assert(!lmc_close(&g.cache));
      else
        normal_close();
    }
    assert(lmn_port_close(&h.port));
    assert(CloseHandle(h.all_done));
  } else if (!strcmp(s, "wide-key-truncate") || !strcmp(s, "custom-key")) {
    uint16_t key[120];
    unsigned char raw[99];
    for (unsigned i = 0; i < 119; i++)
      key[i] = (uint16_t)('A' + i % 26);
    key[119] = 0;
    uint32_t mode = !strcmp(s, "wide-key-truncate") ? 1 : 2;
    if (mode == 2)
      key[13] = 0;
    struct lmc_config cfg = {1, 1, 6, 0, key};
    assert(init_cache(mode, 0, &cfg));
    unsigned count = mode == 1 ? 99 : 13;
    for (unsigned i = 0; i < count; i++)
      raw[i] = (unsigned char)key[i];
    struct lmc_codec reference;
    assert(lmc_key(&reference, raw, count));
    assert(!memcmp(&reference.cipher, &g.cache.codec.cipher,
                   sizeof(reference.cipher)));
    normal_close();
  } else if (!strcmp(s, "codec-arguments")) {
    struct lmc_codec codec;
    assert(lmc_key(&codec, NULL, 0));
    unsigned char out[32];
    uint32_t used = 99;
    assert(!lmc_key(NULL, NULL, 0) && !lmc_key(&codec, "x", 100));
    assert(!lmc_encode(&codec, 0, NULL, 0, out, sizeof(out), &used) && !used);
    assert(!lmc_encode(&codec, 2, "x", 1, out, 7, &used));
    assert(!lmc_decode(&codec, 2, "1234567", 7, out, sizeof(out), &used));
    assert(lmc_encoded_size(2, UINT32_MAX) == 0);
    assert(lmc_encode(&codec, 1, NULL, 0, NULL, 0, &used) && !used);
    unsigned char overlap[32] = {0};
    assert(!lmc_encode(&codec, 3, overlap, 8, overlap + 1, 10, &used));
  } else {
    struct lmc_config c = {1, 1, 6, 0, NULL};
    if (!strcmp(s, "small-budget"))
      c.budget = 8;
    assert(init_cache(!strcmp(s, "corrupt-v2") ? 2 : 3, 1, &c));
    if (!strcmp(s, "read-fail"))
      g.read_fail = 1;
    else if (!strcmp(s, "read-short"))
      g.read_short = 1;
    else if (!strcmp(s, "read-over"))
      g.read_over = 1;
    else if (!strcmp(s, "size-fail"))
      g.size_fail = 1;
    else if (!strcmp(s, "oversize"))
      g.oversize = 1;
    else if (!strcmp(s, "alloc-fail"))
      h.alloc_fail = h.allocs + 1;
    else if (!strcmp(s, "write-fail"))
      g.write_fail = 1;
    else if (!strcmp(s, "write-short"))
      g.write_short = 1;
    else if (!strcmp(s, "write-over"))
      g.write_over = 1;
    else if (!strcmp(s, "flush-fail"))
      g.flush_fail = 1;
    else if (!strcmp(s, "close-fail"))
      g.file_close_fail = g.file_closes + 1;
    else if (!strcmp(s, "profile-fail"))
      g.profile_fail = 1;
    else if (!strcmp(s, "convert-fail"))
      g.convert_fail = g.converts + 1;
    else if (!strcmp(s, "replace-fail"))
      g.replace_fail = 1;
    else if (!strcmp(s, "replace-moved"))
      g.replace_moved = 1;
    else if (!strcmp(s, "move-fail") || !strcmp(s, "move-race")) {
      struct file_record *p = record(g.original_path, 0);
      p->exists = 0;
      g.move_fail = !strcmp(s, "move-fail");
      g.move_race = !strcmp(s, "move-race");
    } else if (!strcmp(s, "delete-fail"))
      g.delete_fail = 1;
    else if (!strcmp(s, "free-fail"))
      h.free_fail = h.frees + 1;
    else if (!strcmp(s, "stage-exhausted"))
      g.collision = 99;
    else if (!strcmp(s, "lock-fail"))
      g.lock_fail = 1;
    else if (!strcmp(s, "corrupt-v2"))
      seed(g.original_path, "bad", 3);
    else if (!strcmp(s, "repeat-after-block"))
      g.replace_fail = 1;
    else
      assert(!strcmp(s, "malformed") || !strcmp(s, "small-budget"));
    int result =
        store_memory(!strcmp(s, "malformed") ? "Good = 1\r\nBad" : body);
    int fatal = g.read_over || g.write_over || g.flush_fail ||
                g.file_close_fail || g.replace_fail || g.replace_moved ||
                g.move_fail || g.move_race || g.delete_fail || h.free_fail;
    assert(result == (fatal ? -1 : 0));
    assert(!g.cache.commits);
    if (!g.replace_moved && !g.move_fail && !g.move_race &&
        strcmp(s, "corrupt-v2"))
      assert(unchanged());
    if (g.move_race) {
      struct file_record *p = record(g.original_path, 0);
      assert(p && p->exists && p->bytes == 5 && !memcmp(p->data, "raced", 5));
    }
    if (g.replace_moved) {
      char name[260];
      narrow(g.cache.backup, name);
      struct file_record *saved = record(name, 0);
      assert(saved && saved->exists && saved->bytes == g.original_bytes &&
             !memcmp(saved->data, g.original, g.original_bytes));
    }
    if (fatal) {
      unsigned calls = g.creates;
      assert(lmc_store(&g.cache, "Memory", body, sizeof(body) - 1) == -1 &&
             g.creates == calls && !lmc_close(&g.cache));
    } else {
      assert(!g.cache.blocked && !g.cache.lock_handle && !g.cache.source &&
             !g.cache.plain && !g.cache.encoded && !g.cache.stage_owned);
      normal_close();
    }
  }
  teardown();
  for (unsigned i = 0; i < g.handles_n; i++)
    free(g.handles[i]);
  printf("%s language monitor cache passed; synthetic files only\n", s);
  return 0;
}
