/* SPDX-License-Identifier: GPL-2.0-or-later. Synthetic spooler, real pthreads.
 */
#define _POSIX_C_SOURCE 200809L
#include "language_monitor_factory.h"
#include "language_monitor_shared.h"
#define LM_IPC_FIXTURE_MAIN old_ipc_main
#define LM_IPC_FIXTURE_LINKAGE static __attribute__((unused))
#define GetProcAddress old_GetProcAddress
#define WideCharToMultiByte old_WideCharToMultiByte
#define CreateNamedPipeA old_CreateNamedPipeA
#define WaitForMultipleObjects old_WaitForMultipleObjects
#include "test_language_monitor_ipc.c"
#undef GetProcAddress
#undef WideCharToMultiByte
#undef CreateNamedPipeA
#undef WaitForMultipleObjects
#undef LM_IPC_FIXTURE_MAIN
#undef LM_IPC_FIXTURE_LINKAGE
#include "test_language_monitor_shared_fakes.h"
#include "test_language_monitor_launch_fakes.h"
static struct {
  unsigned opens, starts, ends, lower_closes, module_loads, module_frees,
      self_refs, module_refs, probe_reads, timeouts, data_calls, reg_closes,
      direct_reads, write_calls, write_fail;
  unsigned lower_open_fail, lower_open_uncertain, lower_start_fail, module_fail,
      self_fail, read_mode, registry_tcp, timeout_fail, setting_fail, job,
      status_disabled;
  _Atomic unsigned auto_reply, job_status;
  char output[131072];
  size_t bytes;
} f;
static const uint16_t printer_name[] = {'P', 'r', 'i', 'n', 't', 'e', 'r', 0};
static const uint16_t port_name[] = {'U', 'S', 'B', '0', '0', '1', 0};
static const uint16_t root_key[] = {'k', 0};
static const uint16_t doc_name[] = {'D', 'o', 'c', 0};
static const uint16_t special_name[] = {'Z','l','m','s','H','t','t','p','S','e','r','v','e','r',0};
int WideCharToMultiByte(uint32_t cp, uint32_t flags, const uint16_t *in, int n,
                        char *out, int cap, const char *fallback, int *used) {
  assert(!cp && !flags && in && n == -1 && out && cap > 0 && !fallback &&
         !used);
  int i = 0;
  while (in[i]) {
    if (i + 1 >= cap) {
      SetLastError(122);
      return 0;
    }
    assert(in[i] < 128);
    out[i] = (char)in[i];
    i++;
  }
  out[i] = 0;
  return i + 1;
}
uint32_t GetSystemDirectoryW(uint16_t *out, uint32_t n) {
  assert(n >= 12);
  const char *s = "C:\\Windows";
  uint32_t i = 0;
  while (s[i]) {
    out[i] = (unsigned char)s[i];
    i++;
  }
  out[i] = 0;
  return i;
}
void *LoadLibraryW(const uint16_t *name) {
  char text[520];
  assert(WideCharToMultiByte(0, 0, name, -1, text, sizeof(text), NULL, NULL));
  unsigned call = ++f.module_loads;
  if (call == f.module_fail) {
    SetLastError(126);
    return NULL;
  }
  f.module_refs++;
  return strstr(text, "spoolss.dll") ? (void *)(uintptr_t)3
                                     : (void *)(uintptr_t)2;
}
int FreeLibrary(void *module) {
  assert(module == (void *)(uintptr_t)2 || module == (void *)(uintptr_t)3 ||
         module == (void *)(uintptr_t)4);
  f.module_frees++;
  if (module == (void *)(uintptr_t)4) {
    assert(f.self_refs);
    f.self_refs--;
  } else {
    assert(f.module_refs);
    f.module_refs--;
  }
  return 1;
}
int GetModuleHandleExW(uint32_t flags, const uint16_t *address, void **out) {
  assert(flags == 4 && address && out && !*out);
  if (f.self_fail) {
    SetLastError(126);
    return 0;
  }
  f.self_refs++;
  *out = (void *)(uintptr_t)4;
  return 1;
}
int32_t RegOpenKeyExA(void *parent, const char *name, uint32_t options,
                      uint32_t access, void **out) {
  assert(parent && name && !options && access && out && !*out);
  if (!f.registry_tcp) {
    return 2;
  }
  *out = (void *)(uintptr_t)0x66;
  return 0;
}
int32_t RegEnumKeyExA(void *key, uint32_t index, char *name, uint32_t *n,
                      uint32_t *reserved, char *class_name, uint32_t *class_n,
                      void *time) {
  assert(key && name && n && !reserved && !class_name && !class_n && !time);
  if (index)
    return 259;
  const char *s = "Standard TCP/IP Port";
  assert(*n > strlen(s));
  strcpy(name, s);
  *n = (uint32_t)strlen(s);
  return 0;
}
int32_t RegCloseKey(void *key) {
  assert(key == (void *)(uintptr_t)0x66);
  f.reg_closes++;
  return 0;
}
static int open_w(const void *name, void **out, void *defaults) {
  (void)defaults;
  assert(name && out && !*out);
  *out = &h.borrowed_marker;
  return 1;
}
static uint32_t get_setting(void *handle, const char *name, uint32_t *type,
                            void *data, uint32_t cap, uint32_t *needed) {
  assert(handle && name && data && cap == 4 && needed);
  if (type)
    *type = 4;
  *needed = 4;
  if (f.setting_fail) {
    return 2;
  }
  uint32_t value =
      !strcmp(name, "UTEnc")    ? 4
      : !strcmp(name, "Status") ? !f.status_disabled
      : !strcmp(name, "zlmsReadTimeout") || !strcmp(name, "zlmsWriteTimeout")
          ? 1
          : 0;
  memcpy(data, &value, 4);
  return 0;
}
static int get_job_any(void *handle, uint32_t job_id, uint32_t level,
                       void *buffer, uint32_t cap, uint32_t *needed) {
  assert(handle && job_id && level == 1 && needed);
  *needed = sizeof(struct lmn_job1);
  if (!cap) {
    SetLastError(122);
    return 0;
  }
  assert(buffer && cap >= *needed);
  ((struct lmn_job1 *)buffer)->status = f.job_status;
  return 1;
}
static int set_printer_any(void *handle, uint32_t level, const void *data,
                           uint32_t command) {
  assert(handle && !level && command == 4);
  (void)data;
  return 1;
}
static int set_port_any(const uint16_t *server, const uint16_t *port,
                        uint32_t level, const void *info) {
  assert(!server && port && level == 3 && info);
  return 1;
}
void *GetProcAddress(void *module, const char *name) {
  if (!strcmp(name, "OpenPrinterW"))
    return (void *)open_w;
  if (!strcmp(name, "GetPrinterDataA"))
    return (void *)get_setting;
  if (!strcmp(name, "GetJobA") || !strcmp(name, "GetJobW"))
    return (void *)get_job_any;
  if (!strcmp(name, "SetPrinterA"))
    return (void *)set_printer_any;
  if (!strcmp(name, "SetPortW"))
    return (void *)set_port_any;
  if (!strcmp(name, "SetJobW"))
    return (void *)set_job;
  return old_GetProcAddress(module, name);
}
void *CreateNamedPipeA(const char *name, uint32_t access, uint32_t mode,
                       uint32_t max, uint32_t out, uint32_t in,
                       uint32_t timeout, void *security) {
  assert(!strcmp(name, "\\\\.\\pipe\\{EEA90117-F081-4597-BCF1-BB73424C54AC}"));
  struct lmi_security *s = security;
  assert(s && s->descriptor && s->bytes == sizeof(*s) && !s->inherit);
  assert((access & ~0x80000u) == (2u | 0x40000000u) && mode == 6 &&
         max == 255 && out == 4096 && in == 4096 && timeout == 1000);
  assert(!pthread_mutex_lock(&h.mutex));
  assert(g.pipes_n < 64);
  struct pipe *p = calloc(1, sizeof(*p));
  assert(p);
  p->type = 3;
  g.pipes[g.pipes_n++] = p;
  g.creates++;
  assert(!pthread_mutex_unlock(&h.mutex));
  return p;
}
int GetVersionExA(struct lmc_osversion *v) {
  assert(v->bytes == 156 || v->bytes == 148);
  v->major = 6;
  v->minor = 1;
  return 1;
}
static int lower_open(const uint16_t *name, void **out) {
  assert(name && out && !*out);
  f.opens++;
  if (f.lower_open_fail) {
    if (f.lower_open_uncertain)
      *out = &h.lower_marker;
    SetLastError(5);
    return 0;
  }
  *out = &h.lower_marker;
  return 1;
}
static int lower_start(void *handle, const uint16_t *name, uint32_t job_id,
                       uint32_t level, const void *info) {
  assert(handle == &h.lower_marker && name && info &&
         (level == 1 || level == 2));
  assert(level != 1 || !((const struct lm_doc1 *)info)->output);
  f.starts++;
  f.job = job_id;
  if (f.lower_start_fail) {
    SetLastError(5);
    return 0;
  }
  return 1;
}
static int port_read(void *handle, void *buffer, uint32_t n, uint32_t *done) {
  if (!n) {
    assert(handle == &h.lower_marker && !buffer && done);
    f.probe_reads++;
    *done = 0;
    SetLastError(f.read_mode ? 6 : 995);
    return 0;
  }
  if (n == 5) {
    assert(handle == &h.lower_marker && buffer && done);
    f.direct_reads++;
    if (f.direct_reads & 1) {
      const unsigned char response[] = {'R', 0, 255, 'O', 'K'};
      memcpy(buffer, response, 5);
      *done = 5;
      return 1;
    }
    *done = 4;
    SetLastError(995);
    return 0;
  }
  return lower_read(handle, buffer, n, done);
}
static int port_write(void *handle, const void *buffer, uint32_t n,
                      uint32_t *done) {
  assert(handle == &h.lower_marker && buffer && done && n <= 4096);
  char text[4097];
  memcpy(text, buffer, n);
  text[n] = 0;
  assert(!pthread_mutex_lock(&h.mutex));
  assert(f.bytes + n < sizeof(f.output));
  memcpy(f.output + f.bytes, buffer, n);
  f.bytes += n;
  f.output[f.bytes] = 0;
  assert(!pthread_mutex_unlock(&h.mutex));
  *done = n;
  if (++f.write_calls==f.write_fail) {SetLastError(1117);return 0;}
  if (f.auto_reply) {
    if (strstr(text, "@PJL INQUIRE LANG"))
      feed("@PJL INQUIRE LANG\r\nENGLISH\f");
    if (strstr(text, "@PJL EOJ")) {
      char reply[128];
      snprintf(reply, sizeof(reply),
               "@PJL USTATUS JOB\r\nEND\r\nNAME=\"%u\"\r\nRESULT=OK\r\n\f",
               f.job);
      feed(reply);
    }
    char *echo = strstr(text, "@PJL ECHO SYNCEND");
    if (echo) {
      char reply[128];
      snprintf(reply, sizeof(reply), "%s\f", echo);
      feed(reply);
    }
  }
  return 1;
}
static int port_end(void *handle) {
  assert(handle == &h.lower_marker);
  f.ends++;
  return 1;
}
static int lower_close(void *handle) {
  assert(handle == &h.lower_marker);
  f.lower_closes++;
  return 1;
}
static int port_data(void *handle, uint32_t control, const uint16_t *name,
                     const void *in, uint32_t in_n, void *out, uint32_t out_n,
                     uint32_t *done) {
  assert(handle == &h.lower_marker && control == 42 && !name && !in && !in_n &&
         out && out_n == 4 && done);
  f.data_calls++;
  *(uint32_t *)out = 123;
  *done = 4;
  return 1;
}
static int port_timeouts(void *handle, const struct lm_timeouts *t,
                         uint32_t reserved) {
  assert(handle == &h.lower_marker && t && t->read_interval == 1000 &&
         t->read_constant == 1000 && !reserved);
  f.timeouts++;
  return !f.timeout_fail;
}
#define U __attribute__((unused))
void *CreateFileW(const uint16_t *a U, uint32_t b U, uint32_t c U, void *d U,
                  uint32_t e U, uint32_t f0 U, void *g0 U) {
  assert(0);
  return NULL;
}
uint32_t GetFileSize(void *a U, uint32_t *b U) {
  assert(0);
  return 0;
}
int ReadFile(void *a U, void *b U, uint32_t c U, uint32_t *d U, void *e U) {
  assert(0);
  return 0;
}
int FlushFileBuffers(void *a U) {
  assert(0);
  return 0;
}
int DeleteFileW(const uint16_t *a U) {
  assert(0);
  return 0;
}
int ReplaceFileW(const uint16_t *a U, const uint16_t *b U, const uint16_t *c U,
                 uint32_t d U, void *e U, void *f0 U) {
  assert(0);
  return 0;
}
int MoveFileExW(const uint16_t *a U, const uint16_t *b U, uint32_t c U) {
  assert(0);
  return 0;
}
int CreateDirectoryW(const uint16_t *a U, void *b U) {
  assert(0);
  return 0;
}
int MultiByteToWideChar(uint32_t a U, uint32_t b U, const char *c U, int d U,
                        uint16_t *e U, int f0 U) {
  assert(0);
  return 0;
}
int WritePrivateProfileStringW(const uint16_t *a U, const uint16_t *b U,
                               const uint16_t *c U, const uint16_t *d U) {
  assert(0);
  return 0;
}
uint32_t GetCurrentProcessId(void) { return 1136; }
#undef U
static struct lm_monitor monitor(void) {
  struct lm_monitor m = {0};
  m.open = lower_open;
  m.start = lower_start;
  m.write = port_write;
  m.read = port_read;
  m.end = port_end;
  m.close = lower_close;
  m.data = port_data;
  return m;
}
static void check_empty(void) {
  struct lmf_snapshot s;
  assert(lmf_snapshot(&s) && !s.ports && !s.quarantined && !s.broker_refs &&
         !s.broker_state && !f.self_refs && !f.module_refs);
}
static void force_synthetic_shutdown(void) {
  /* Test-only retained-resource teardown, never part of the driver. */
  struct object *objects[512];
  assert(!pthread_mutex_lock(&h.mutex));
  unsigned count = h.objects_n;
  memcpy(objects, h.objects, count * sizeof(*objects));
  assert(!pthread_mutex_unlock(&h.mutex));
  for (unsigned i = 0; i < count; i++) {
    struct object *o = objects[i];
    if (o->type != 2 || o->joined)
      continue;
    uint32_t magic = *(uint32_t *)o->arg;
    if (magic == LMW_MAGIC) {
      struct lmw_state *w = o->arg;
      w->reader_stop = 1;
      w->queue_stop = 1;
      assert(SetEvent(w->wake));
    } else if (magic == LMI_MAGIC) {
      struct lmi_state *b = o->arg;
      b->stopping = 1;
      assert(SetEvent(b->stop));
    }
  }
  for (unsigned i = 0; i < count; i++) {
    struct object *o = objects[i];
    if (o->type == 2 && !o->joined) {
      assert(!WaitForSingleObject(o, 3000));
      assert(!pthread_join(o->thread, NULL));
      o->joined = 1;
    }
  }
  cleanup();
}
static void ordinary_job(struct lm_monitor *m, void *handle,
                         const uint16_t *name, uint32_t job) {
  struct lm_doc1 doc = {name, NULL, NULL};
  size_t first = f.bytes;
  f.auto_reply = 1;
  assert(m->start(handle, printer_name, job, 1, &doc));
  uint32_t done = 0;
  assert(m->write(handle, "ordinary", 8, &done) && done == 8);
  assert(m->end(handle));
  assert(strstr(f.output + first, "@PJL SET DENSITY=") &&
         strstr(f.output + first, "@PJL JOB NAME"));
  struct lmf_snapshot s;
  assert(lmf_snapshot(&s) && !s.outstanding);
  f.auto_reply = 0;
}
static void request_job(struct lm_monitor *m, void *handle, const char *name,
                        uint32_t job, int channel, int no_write) {
  uint16_t document[64];
  size_t n = strlen(name);
  assert(n < 64);
  for (size_t i = 0; i <= n; i++)
    document[i] = (unsigned char)name[i];
  struct lm_doc2 doc = {{document, NULL, NULL}, channel ? 1u : 0u, 0};
  size_t first = f.bytes;
  unsigned probes = f.probe_reads, timeouts = f.timeouts;
  unsigned keys = f.reg_closes, commands = h.command_n, ends = f.ends;
  unsigned borrowed = h.borrowed_jobs;
  assert(m->start(handle, printer_name, job, channel ? 2 : 1, &doc));
  /* Neither request prefix may trigger TCP registry/timeout or bidi probes.
   * They must also produce no output before the first WritePort/EndDoc. */
  assert(f.bytes == first && f.probe_reads == probes && f.timeouts == timeouts &&
         f.reg_closes == keys);
  struct lmf_snapshot s;
  assert(lmf_snapshot(&s) && s.outstanding == 1);
  assert(!m->close(handle) && GetLastError() == 170);
  if (!no_write) {
    uint32_t done = 0;
    assert(m->write(handle, "native-", 7, &done) && done == 7);
    assert(m->write(handle, "job", 3, &done) && done == 3);
    const char *prefix = channel ? "native-job" : "\x1b%-12345X\n@PJL JOB\nnative-job";
    assert(f.bytes - first == strlen(prefix) &&
           !memcmp(f.output + first, prefix, strlen(prefix)));
    unsigned char reply[5];
    const unsigned char expected[] = {'R', 0, 255, 'O', 'K'};
    assert(m->read(handle, reply, sizeof(reply), &done) && done == 5 &&
           !memcmp(reply, expected, 5));
    assert(m->read(handle, reply, sizeof(reply), &done) && done == 0);
  }
  assert(m->end(handle) && f.ends == ends + 1);
  assert(lmf_snapshot(&s) && !s.outstanding);
  if (channel) {
    assert(h.command_n == commands && h.borrowed_jobs == borrowed + 1);
    assert(!strcmp(f.output + first, "native-job"));
  } else {
    const uint32_t expected[] = {7, 9, 6, 7, 9};
    assert(h.command_n == commands + 5);
    for (unsigned i = 0; i < 5; i++)
      assert(h.commands[commands + i] == expected[i]);
    assert(strstr(f.output + first, "@PJL EOJ\n") &&
           !strstr(f.output + first, "DENSITY") &&
           !strstr(f.output + first, "USTATUS JOB = ON"));
  }
}
static void request_scenario(struct lm_monitor *m, void *handle,
                             const char *which) {
  if (!strcmp(which, "request-near")) {
    static const uint16_t lower[] = {'z','l','m','s','P','J','L','P','a','s','s',0};
    static const uint16_t short_name[] = {'Z','l','m','s','P','J','L','P','a',0};
    ordinary_job(m, handle, lower, 121);
    ordinary_job(m, handle, short_name, 122);
  } else {
    if (!strcmp(which, "request-after-bidi"))
      ordinary_job(m, handle, doc_name, 122);
    const char *name = strstr(which, "app") ? "ZlmsAppRequest" : "ZlmsPJLPass";
    if (!strcmp(which, "request-app-suffix"))
      name = "ZlmsAppRequest#token=42";
    if (!strcmp(which, "request-pjl-suffix"))
      name = "ZlmsPJLPass#token=42";
    if (!strcmp(which, "request-start-fail")) {
      static const uint16_t fail_name[] = {'Z','l','m','s','P','J','L','P','a','s','s',0};
      struct lm_doc1 doc = {fail_name, NULL, NULL};
      f.lower_start_fail = 1;
      assert(!m->start(handle, printer_name, 120, 1, &doc) &&
             GetLastError() == 5 && !f.bytes && !f.probe_reads);
      struct lmf_snapshot s;
      assert(lmf_snapshot(&s) && !s.outstanding);
      f.lower_start_fail = 0;
    }
    request_job(m, handle, name, 123, !strcmp(which, "request-channel"),
                 !strcmp(which, "request-empty"));
    if (!strcmp(which, "request-two-jobs"))
      request_job(m, handle, "ZlmsAppRequest", 124, 0, 0);
    if (!strcmp(which, "request-then-bidi"))
      ordinary_job(m, handle, doc_name, 124);
  }
  assert(m->close(handle));
  check_empty();
}
struct http_peer {struct lm_monitor *monitor;void *handle;const char *which;size_t first;};
static void *http_peer_main(void *ctx) {
  struct http_peer *p=ctx;
  shared_post(0,0x1000,5);shared_ack(0);
  assert(shared_value(16)==1&&shared_value(24)==5&&sh.memory[0x1000]=='R'&&sh.memory[0x1001]==0&&sh.memory[0x1002]==255);
  assert(!p->monitor->close(p->handle)&&GetLastError()==170);
  if(!strcmp(p->which,"http-read995")) {
    shared_post(0,0x1000,5);shared_ack(0);assert(shared_value(16)==1&&shared_value(24)==0);
  }
  uint32_t offset=!strcmp(p->which,"http-bad-range")?8:0x2000;
  shared_post(1,offset,5000);shared_ack(1);
  int failed=!strcmp(p->which,"http-write-fail")||!strcmp(p->which,"http-bad-range");
  assert(!!shared_value(0x22c)==!failed);
  if(!failed) {
    assert(shared_value(0x234)==5000&&f.bytes-p->first==5000);
    assert(!memcmp(f.output+p->first,sh.memory+0x2000,5000));
  }
  assert(SetEvent(sh.event[4]));return NULL;
}
static void http_job(struct lm_monitor *m,void *handle,const char *which) {
  const char *title="ZlmsHttpServer session=1136";
  uint16_t name[64];for(size_t i=0;i<=strlen(title);i++)name[i]=(unsigned char)title[i];
  shared_prepare(title);
  for(unsigned i=0;i<5000;i++)sh.memory[0x2000+i]=(unsigned char)(37*i);
  struct lm_doc1 doc={name,NULL,NULL};
  unsigned commands=h.command_n,borrowed=h.borrowed_jobs;
  size_t first=f.bytes;
  f.auto_reply=0;f.direct_reads=0;
  if(!strcmp(which,"http-owner-reject"))sh.owner_mismatch=7;
  int started=m->start(handle,printer_name,125,1,&doc);
  if(!strcmp(which,"http-owner-reject")) {
    assert(!started&&GetLastError()==5&&sh.unmaps==1&&f.bytes==first);
    struct lmf_snapshot s;assert(lmf_snapshot(&s)&&!s.outstanding);return;
  }
  assert(started&&sh.mapping_opens==1&&f.bytes==first);
  if(strcmp(which,"http-empty")) {
    if(!strcmp(which,"http-write-fail"))f.write_fail=f.write_calls+1;
    struct http_peer peer={m,handle,which,first};pthread_t thread;
    assert(!pthread_create(&thread,NULL,http_peer_main,&peer));
    uint32_t done=99;int result=m->write(handle,"trigger",7,&done);
    assert(!pthread_join(thread,NULL));
    if(!strcmp(which,"http-write-fail")||!strcmp(which,"http-bad-range")) {
      assert(!result&&!done&&!sh.unmaps);
      unsigned calls=f.write_calls;
      assert(!m->write(handle,"again",5,&done)&&f.write_calls==calls&&!m->close(handle));
      return;
    }
    assert(result&&done==7&&f.bytes-first==5000);
    assert(m->write(handle,"again",5,&done)&&done==5&&f.bytes-first==5000);
  }
  assert(m->end(handle)&&sh.unmaps==1);
  const uint32_t expected[]={6,7,9};
  assert(h.command_n==commands+3&&h.borrowed_jobs==borrowed+1);
  for(unsigned i=0;i<3;i++)assert(h.commands[commands+i]==expected[i]);
  struct lmf_snapshot s;assert(lmf_snapshot(&s)&&!s.outstanding);
  assert(f.bytes-first==(!strcmp(which,"http-empty")?0u:5000u));
}
static void http_scenario(struct lm_monitor *m,void *handle,const char *which) {
  if(!strcmp(which,"http-channel")) {
    shared_prepare("ZlmsHttpServer session=1136");
    request_job(m,handle,"ZlmsHttpServer session=1136",123,1,0);
    assert(!sh.mapping_opens&&!sh.unmaps);
  } else {
    if(!strcmp(which,"http-after-bidi"))ordinary_job(m,handle,doc_name,122);
    if(!strcmp(which,"http-unidirectional"))f.read_mode=1;
    if(!strcmp(which,"http-tcp"))f.registry_tcp=1;
    http_job(m,handle,which);
    if(!strcmp(which,"http-write-fail")||!strcmp(which,"http-bad-range"))return;
    if(!strcmp(which,"http-two-jobs"))http_job(m,handle,"http");
    if(!strcmp(which,"http-then-bidi"))ordinary_job(m,handle,doc_name,126);
  }
  assert(m->close(handle));check_empty();
}
static void launch_scenario(struct lm_monitor *m,void *handle,const char *which) {
  la.process_user=1;la.console=7;
  if(!strcmp(which,"launch-request")) {
    request_job(m,handle,"ZlmsAppRequest",123,0,0);
    assert(!la.thread_opens&&!la.as_user&&m->close(handle));check_empty();return;
  }
  if(!strcmp(which,"launch-http")) {
    http_scenario(m,handle,"http-empty");assert(!la.thread_opens&&!la.as_user);return;
  }
  if(!strcmp(which,"launch-disabled"))f.status_disabled=1;
  if(!strcmp(which,"launch-fail"))la.process_fail=2;
  if(!strcmp(which,"launch-uncertain"))la.process_uncertain=1;
  if(!strcmp(which,"launch-busy"))la.hold=1;
  if(!strcmp(which,"launch-disabled")) {
    struct lm_doc1 doc={doc_name,NULL,NULL};uint32_t done=0;
    f.auto_reply=1;
    assert(m->start(handle,printer_name,123,1,&doc)&&m->write(handle,"ordinary",8,&done)&&done==8&&m->end(handle));
    assert(!la.thread_opens&&!la.as_user&&m->close(handle));check_empty();return;
  }
  ordinary_job(m,handle,doc_name,123);
  uint32_t begin=GetTickCount();while(!la.entered) {assert(GetTickCount()-begin<3000);Sleep(1);}
  if(!strcmp(which,"launch-busy")) {
    unsigned refs=f.self_refs;
    assert(!m->close(handle)&&GetLastError()==170&&f.self_refs==refs&&f.module_refs==2);
    struct lmf_snapshot snapshot;assert(lmf_snapshot(&snapshot)&&snapshot.ports==1&&snapshot.broker_refs==1);
    la.hold=0;
  }
  if(!strcmp(which,"launch-uncertain")) {
    assert(!m->close(handle)&&GetLastError()==5023&&f.self_refs==1&&f.module_refs==2);
    unsigned calls=la.as_user,closes=h.closes;
    assert(!m->close(handle)&&h.closes==closes&&la.as_user==calls);
    ordinary_job(m,handle,doc_name,124);assert(la.as_user==calls);return;
  }
  if(!strcmp(which,"launch-two-jobs")) {
    /* StartDoc may only reuse the launcher after the preceding worker joins. */
    uint32_t start=GetTickCount();
    while(la.environment_destroys!=1) {assert(GetTickCount()-start<3000);Sleep(1);}
    Sleep(5);ordinary_job(m,handle,doc_name,124);
  }
  assert(m->close(handle));check_empty();
  assert(la.as_user==(!strcmp(which,"launch-two-jobs")?2u:1u)&&!la.as_self);
}
static int LM_CALL monitor2_lower_open(void *instance, const uint16_t *name, void **port) {
  assert(instance == &f);
  return monitor().open(name, port);
}

static uint32_t LM_CALL monitor2_lower_bidi(void *port, uint32_t access,
                                           const uint16_t *action, void *request, void **response) {
  assert(port && access == 7 && action == printer_name && request == &f);
  *response = &h;
  return 0;
}

static void monitor2_scenario(const char *job_file) {
  struct lmf_monitor_init init = {.bytes = sizeof(init)};
  void *instance = &f;
  assert(!InitializePrintMonitor2(NULL, &instance) && !instance && GetLastError() == 87);
  assert(!InitializePrintMonitor2(&init, NULL) && GetLastError() == 87);
  const struct lmf_monitor2 *table = InitializePrintMonitor2(&init, &instance);
  assert(instance && table && table->bytes == sizeof(*table));
  void *other_instance = NULL;
  assert(InitializePrintMonitor2(&init, &other_instance) == table && other_instance != instance);
  table->shutdown(other_instance);

  const struct lm_monitor legacy = monitor();
  struct lmf_monitor2 lower = {
    .bytes = offsetof(struct lmf_monitor2, close), .open = monitor2_lower_open,
    .start = legacy.start, .write = legacy.write, .read = legacy.read,
    .end = legacy.end, .close = legacy.close, .data = legacy.data, .bidi = monitor2_lower_bidi,
  };
  void *handle = &f;
  assert(!table->open_ex(instance, &f, port_name, printer_name, &handle, &lower) &&
         !handle && GetLastError() == 3000);
  lower.bytes = offsetof(struct lmf_monitor2, data);
  assert(table->open_ex(instance, &f, port_name, printer_name, &handle, &lower));
  void *response = &f;
  assert(table->bidi(handle, 7, printer_name, &f, &response) == 50 && !response);
  assert(table->close(handle));

  lower.bytes = sizeof(lower);
  const uint16_t *job_port = job_file ? u"C:\\M1136-GDI-Lab\\collated.zjs" : port_name;
  assert(table->open_ex(instance, &f, job_port, printer_name, &handle, &lower));
  lower.data = NULL;
  lower.bidi = NULL;
  assert(table->bidi(handle, 7, printer_name, &f, &response) == 0 && response == &h);
  uint32_t out = 0, done = 0;
  assert(table->data(handle, 42, NULL, NULL, 0, &out, sizeof(out), &done) && out == 123);
  struct lm_doc1 doc = {doc_name, NULL, NULL};
  f.read_mode = 1;
  assert(table->start(handle, printer_name, job_file ? 42 : 9, 1, &doc));
  if (job_file) {
    static unsigned char job[sizeof(f.output) - 1024];
    FILE *source = fopen(job_file, "rb");
    assert(source);
    size_t bytes = fread(job, 1, sizeof(job), source);
    assert(bytes && fgetc(source) == EOF && !ferror(source));
    assert(!fclose(source));
    assert(table->write(handle, job, (uint32_t)bytes, &done) && done == bytes);
  } else {
    assert(table->write(handle, "modern-job", 10, &done) && done == 10);
  }
  assert(table->end(handle) && f.ends == 1);
  assert(table->close(handle));
  assert(table->bidi(handle, 7, printer_name, &f, &response) == 6 && !response);
  table->shutdown(instance);
  check_empty();
  if (job_file) {
    assert(fwrite(f.output, 1, f.bytes, stdout) == f.bytes && !fflush(stdout));
  } else {
    assert(strstr(f.output, "modern-job"));
  }
}

int main(int argc, char **argv) {
  assert(argc == 2 || (argc == 3 && !strcmp(argv[1], "monitor2")));
  const char *which = argv[1];
  assert(!pthread_mutex_init(&h.mutex, NULL) &&
         !pthread_cond_init(&h.cv, NULL));
  struct lm_monitor_ex *table = InitializePrintMonitor(root_key);
  assert(table && table->bytes == 14 * sizeof(void *));
  struct lm_monitor *m = &table->monitor;
  struct lm_monitor lower = monitor();
  if (!strcmp(which, "timeouts") || !strcmp(which, "timeout-fail")) {
    lower.timeouts = port_timeouts;
    f.timeout_fail = !strcmp(which, "timeout-fail");
  }
  if (!strcmp(which, "monitor2")) {
    monitor2_scenario(argc == 3 ? argv[2] : NULL);
  } else if (!strcmp(which, "legacy")) {
    struct lm_monitor_legacy legacy;
    void *handle = NULL;
    assert(InitializeMonitorEx(NULL, &legacy));
    assert(legacy.open_ex(port_name, printer_name, &handle, &lower));
    struct lm_doc1 d = {doc_name, NULL, NULL};
    uint32_t done = 0;
    assert(legacy.start(handle, printer_name, 10, 1, &d) &&
           legacy.write(handle, "base-job", 8, &done) && done == 8 &&
           legacy.end(handle) && legacy.close(handle));
    assert(f.bytes == 8 && !memcmp(f.output, "base-job", 8) && !g.creates);
    check_empty();
  } else if (!strcmp(which, "table")) {
    assert(!InitializePrintMonitor(NULL) &&
           !InitializePrintMonitor((const uint16_t[]){0}));
    assert(!InitializeMonitorEx(NULL, NULL));
    struct lm_monitor_legacy legacy;
    assert(InitializeMonitorEx(NULL, &legacy) && legacy.open_ex &&
           legacy.start && legacy.write && legacy.read && legacy.end &&
           legacy.close && legacy.data && !legacy.enum_ports && !legacy.open &&
           !legacy.timeouts);
    assert(m->open_ex && m->start && m->write && m->read && m->end &&
           m->close && m->data && !m->enum_ports && !m->open && !m->timeouts &&
           !m->add_ex);
    check_empty();
  } else {
    if (!strcmp(which, "module-fail"))
      f.module_fail = 2;
    if (!strcmp(which, "self-fail"))
      f.self_fail = 1;
    if (!strcmp(which, "lower-open-fail") ||
        !strcmp(which, "lower-open-uncertain")) {
      f.lower_open_fail = 1;
      f.lower_open_uncertain = !strcmp(which, "lower-open-uncertain");
    }
    if (!strcmp(which, "notify"))
      g.permit = 1;
    void *handle = NULL;
    int opened = m->open_ex(port_name, printer_name, &handle, &lower);
    if (f.module_fail || f.self_fail || f.lower_open_fail) {
      assert(!opened && !handle);
      if (f.lower_open_uncertain) {
        struct lmf_snapshot s;
        assert(lmf_snapshot(&s) && s.quarantined == 1 && f.self_refs == 1);
      } else
        check_empty();
    } else {
      assert(opened && handle);
      if (!strcmp(which, "notify")) {
        uint32_t tick = GetTickCount();
        for (;;) {
          struct lmf_snapshot s;
          assert(lmf_snapshot(&s));
          if (s.clients == 1)
            break;
          assert(GetTickCount() - tick < 3000);
          Sleep(1);
        }
      }
      struct lm_doc1 doc = {doc_name, NULL, NULL};
      if (!strcmp(which, "close-fail")) {
        h.close_fail = h.closes + 1;
        assert(!m->close(handle));
        unsigned calls = h.closes;
        assert(!m->close(handle) && h.closes == calls && f.self_refs == 1);
      } else if (!strcmp(which, "open-close")) {
        assert(m->close(handle));
        check_empty();
      } else if (!strcmp(which, "invalid-handle")) {
        uint32_t n = 0;
        assert(!m->write((void *)(uintptr_t)0x777, "a", 1, &n) &&
               !m->close((void *)(uintptr_t)0x777));
        assert(m->close(handle));
        check_empty();
      } else if (!strcmp(which, "data")) {
        uint32_t out = 0, n = 0;
        assert(m->data(handle, 42, NULL, NULL, 0, &out, 4, &n) && out == 123 &&
               n == 4 && f.data_calls == 1);
        assert(m->close(handle));
        check_empty();
      } else if (!strcmp(which, "multi-port")) {
        void *second = NULL;
        assert(m->open_ex(port_name, printer_name, &second, &lower));
        struct lmf_snapshot s;
        assert(lmf_snapshot(&s) && s.ports == 2 && s.broker_refs == 2);
        assert(m->close(handle));
        assert(lmf_snapshot(&s) && s.ports == 1 && s.broker_refs == 1);
        assert(m->close(second));
        check_empty();
      } else if (!strncmp(which, "launch-", 7)) {
        launch_scenario(m,handle,which);
      } else if (!strncmp(which, "request-", 8)) {
        request_scenario(m, handle, which);
      } else if (!strcmp(which,"http")||!strncmp(which,"http-",5)) {
        http_scenario(m,handle,which);
      } else {
        if (!strcmp(which, "lower-start-fail"))
          f.lower_start_fail = 1;
        f.read_mode = 1;
        if (!strcmp(which, "bidi") || !strcmp(which, "deferred") ||
            !strcmp(which, "notify") || !strcmp(which, "timeouts")) {
          f.read_mode = 0;
          f.auto_reply = 1;
        }
        if (!strncmp(which, "tcp",3))
          f.registry_tcp = 1;
        if (!strcmp(which, "special"))
          doc.name = special_name;
        int started = m->start(handle, printer_name, 123, 1, &doc);
        if (f.lower_start_fail || !strcmp(which, "special")) {
          assert(!started && !f.bytes);
          if(!strcmp(which,"special"))assert(GetLastError()==2&&f.starts==1&&f.ends==1);
          assert(m->close(handle));
          check_empty();
        } else {
          assert(started);
          assert(!m->close(handle) && GetLastError() == 170);
          uint32_t done = 0;
          assert(m->write(handle, "native-job", 10, &done) && done == 10);
          if (!strcmp(which, "deferred"))
            h.pending = 2;
          int ended = m->end(handle);
          assert(ended || !strcmp(which, "deferred"));
          assert(f.ends == 1 && strstr(f.output, "native-job") &&
                 strstr(f.output, "@PJL JOB"));
          if (!strncmp(which, "tcp",3))
            assert(f.reg_closes >= 4 && !strstr(f.output, "DENSITY"));
          if(!strncmp(which,"tcp",3)){
            struct lmf_snapshot s;assert(lmf_snapshot(&s)&&s.outstanding==0);
            assert(h.command_n==5&&h.commands[0]==7&&h.commands[1]==9&&h.commands[2]==6&&h.commands[3]==7&&h.commands[4]==9);
          }
          if (!strcmp(which, "two-jobs")||!strcmp(which,"tcp-two-jobs")||!strcmp(which,"tcp-then-bidi")) {
            if(!strcmp(which,"tcp-then-bidi")){f.registry_tcp=0;f.read_mode=0;f.auto_reply=1;}
            assert(m->start(handle, printer_name, 124, 1, &doc));
            assert(m->write(handle, "second-job", 10, &done));
            assert(m->end(handle) && f.ends == 2);
          }
          {
            assert(m->close(handle));
            if (!strcmp(which, "notify")) {
              struct pipe *client = NULL;
              for (unsigned i = 0; i < g.pipes_n; i++)
                if (g.pipes[i]->accepted)
                  client = g.pipes[i];
              assert(client && client->messages == 10 &&
                     client->data[0].bytes[8] == 1 &&
                     client->data[1].size == 34 &&
                     !memcmp(client->data[1].bytes, port_name, sizeof(port_name)) &&
                     !memcmp(client->data[1].bytes + sizeof(port_name), printer_name, sizeof(printer_name)) &&
                     !memcmp(client->data[1].bytes + 30, "\0\0\0\0", 4) &&
                     client->data[2].bytes[8] == 9 &&
                     client->data[3].bytes[8] == 3 &&
                     client->data[4].size == 12 &&
                     client->data[4].bytes[0] == 123 &&
                     client->data[4].bytes[4] == 'D');
            }
            check_empty();
          }
        }
      }
    }
  }
  force_synthetic_shutdown();
  if (argc == 3)
    return 0;
  printf("%s language monitor factory passed; synthetic spooler only\n", which);
  return 0;
}
