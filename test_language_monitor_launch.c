/* SPDX-License-Identifier: GPL-2.0-or-later. Real pthreads, synthetic Win32. */
#define LM_WORKERS_FIXTURE_LINKAGE static __attribute__((unused))
#define main old_launch_workers_main
#include "test_language_monitor_workers.c"
#undef main
#undef LM_WORKERS_FIXTURE_LINKAGE
#include "test_language_monitor_launch_fakes.h"
static void launch_cleanup(void) {
  /* Test-only freeing of retained fake handles after all real threads join. */
  for (unsigned i = 0; i < h.objects_n; i++) {
    struct object *o = h.objects[i];
    if (o->type == 2 && !o->joined) {
      assert(!WaitForSingleObject(o, 3000));
      assert(!pthread_join(o->thread, NULL));
    }
    assert(!pthread_mutex_destroy(&o->mutex) && !pthread_cond_destroy(&o->cv));
    free(o);
  }
  assert(!pthread_mutex_destroy(&h.mutex) && !pthread_cond_destroy(&h.cv));
}
static void wait_entered(void) {
  uint32_t begin = GetTickCount();
  while (!la.entered) {
    assert(GetTickCount() - begin < 3000);
    Sleep(1);
  }
}
int main(int argc, char **argv) {
  assert(argc == 2);
  const char *which = argv[1];
  assert(!pthread_mutex_init(&h.mutex, NULL) &&
         !pthread_cond_init(&h.cv, NULL));
  struct lml_state s = {0};
  void *module = (void *)(uintptr_t)4;
  const char *pipe = "\\\\.\\pipe\\launch-model";
  if (!strcmp(which, "plan") || !strcmp(which, "plan-unicode") ||
      !strcmp(which, "plan-root") || !strcmp(which, "plan-invalid")) {
    struct lml_plan p;
    if (!strcmp(which, "plan-unicode"))
      la.module = u"D:\\驱动 程序\\monitor.dll";
    if (!strcmp(which, "plan-root"))
      la.module = u"D:\\monitor.dll";
    assert(lml_plan(module, pipe, UINT32_MAX, &p));
    uint16_t *tail = p.command;
    while (*tail)
      tail++;
    assert(tail - p.command > 21);
    assert(!memcmp(tail - 21, u" printerid=4294967295", 42));
    assert(!la.process_opens && !la.thread_opens && !la.as_user && !h.threads);
    if (!strcmp(which, "plan-root"))
      assert(!memcmp(p.directory, u"D:\\", 8));
    if (!strcmp(which, "plan-invalid")) {
      assert(!lml_plan(NULL, pipe, 0, &p) && !lml_plan(module, NULL, 0, &p) &&
             !lml_plan(module, pipe, 0, NULL));
      const char *bad[] = {"",
                           "pipe",
                           "\\\\.\\pipe\\",
                           "\\\\.\\pipe\\bad name",
                           "\\\\.\\pipe\\bad\"name",
                           "\\\\.\\pipe\\bad\\name",
                           "\\\\.\\pipe\\bad/name"};
      for (unsigned i = 0; i < sizeof(bad) / sizeof(*bad); i++)
        assert(!lml_plan(module, bad[i], 0, &p));
      const uint16_t *paths[] = {
          u"relative.dll", u"\\\\server\\share\\monitor.dll", u"C:monitor.dll",
          u"C:\\bad\"name\\monitor.dll", u"C:\\bad\nname\\monitor.dll"};
      for (unsigned i = 0; i < sizeof(paths) / sizeof(*paths); i++) {
        la.module = paths[i];
        assert(!lml_plan(module, pipe, 0, &p));
      }
      uint16_t long_path[300];
      for (unsigned i = 0; i < 299; i++)
        long_path[i] = 'x';
      long_path[299] = 0;
      la.module = long_path;
      assert(!lml_plan(module, pipe, 0, &p));
    }
  } else if (!strcmp(which, "invalid")) {
    assert(!lml_start(NULL, module, pipe, 0) && !lml_join(NULL, 0) &&
           !lml_close(NULL, 0));
    assert(lml_close(&s, 0));
    s.magic = 3;
    assert(!lml_start(&s, module, pipe, 0) && !lml_join(&s, 0) &&
           !lml_close(&s, 0));
  } else {
    la.process_user = 1;
    la.console = 7;
    if (!strcmp(which, "caller") || !strcmp(which, "caller-no-fallback"))
      la.thread_user = 3;
    if (!strcmp(which, "caller-no-fallback"))
      la.process_fail = 1314;
    if (!strcmp(which, "thread-denied"))
      la.deny_thread = 1;
    if (!strcmp(which, "thread-service"))
      la.thread_user = 19;
    if (!strcmp(which, "thread-session0"))
      la.thread_user = 2;
    if (!strcmp(which, "no-user"))
      la.process_user = 0;
    if (!strcmp(which, "service"))
      la.process_user = 19;
    if (!strcmp(which, "session0"))
      la.process_user = 2;
    if (!strncmp(which, "console", 7) || !strcmp(which, "system-thread"))
      la.process_user = 18;
    if (!strcmp(which, "system-thread"))
      la.thread_user = 18;
    if (!strcmp(which, "console-none"))
      la.console = UINT32_MAX;
    if (!strcmp(which, "console-zero"))
      la.console = 0;
    if (!strcmp(which, "console-denied"))
      la.wts_fail = 1;
    if (!strcmp(which, "console-wrong"))
      la.wts_wrong = 1;
    if (!strcmp(which, "console-service"))
      la.wts_service = 1;
    if (!strcmp(which, "console-switch"))
      la.console_switch = 1;
    if (!strcmp(which, "token-invalid"))
      la.token_invalid = 1;
    if (!strcmp(which, "token-session-fail"))
      la.token_session_fail = 1;
    if (!strcmp(which, "duplicate-fail"))
      la.duplicate_fail = 1;
    if (!strcmp(which, "duplicate-uncertain"))
      la.duplicate_uncertain = 1;
    if (!strcmp(which, "open-uncertain"))
      la.open_uncertain = 1;
    if (!strcmp(which, "thread-fail"))
      h.thread_fail = 1;
    if (!strcmp(which, "worker-user"))
      la.worker_user = 1;
    if (!strcmp(which, "environment-fail"))
      la.environment_fail = 1;
    if (!strcmp(which, "environment-null"))
      la.environment_null = 1;
    if (!strcmp(which, "environment-uncertain"))
      la.environment_uncertain = 1;
    if (!strcmp(which, "destroy-fail"))
      la.destroy_fail = 1;
    if (!strcmp(which, "process-fail"))
      la.process_fail = 2;
    if (!strcmp(which, "process-uncertain"))
      la.process_uncertain = 1;
    if (!strcmp(which, "process-partial"))
      la.process_partial = 1;
    if (!strncmp(which, "fallback", 8) || !strcmp(which, "identity-change"))
      la.process_fail = 1314;
    if (!strcmp(which, "fallback-fail"))
      la.fallback_fail = 2;
    if (!strcmp(which, "fallback-uncertain"))
      la.fallback_uncertain = 1;
    if (!strcmp(which, "identity-change"))
      la.identity_change = 1;
    if (!strcmp(which, "busy"))
      la.hold = 1;
    if (!strcmp(which, "source-close-fail"))
      h.close_fail = 1;
    if (!strcmp(which, "child-thread-close-fail"))
      h.close_fail = 2;
    if (!strcmp(which, "child-process-close-fail"))
      h.close_fail = 3;
    if (!strcmp(which, "primary-close-fail"))
      h.close_fail = 4;
    int started = lml_start(&s, module, pipe, 43);
    assert(s.requested == 1);
    if (!strcmp(which, "busy")) {
      assert(started == 1);
      wait_entered();
      void *worker = s.worker;
      assert(!lml_join(&s, 0) && GetLastError() == 170 && !lml_close(&s, 0));
      assert(!lml_start(&s, module, pipe, 44) && s.worker == worker &&
             s.requested == 1 && h.threads == 1);
      la.hold = 0;
    }
    if (started == 1)
      assert(WaitForSingleObject(s.worker, 3000) == 0);
    if (!strcmp(which, "join-exit-fail")) {
      h.exit_fail = 1;
      assert(!lml_join(&s, 0) && s.worker);
      h.exit_fail = 0;
    }
    if (!strcmp(which, "join-wait-fail")) {
      h.worker.reader = s.worker;
      h.wait_fail = 1;
      assert(!lml_join(&s, 0) && s.worker && GetLastError() == 6);
      h.wait_fail = 0;
      h.worker.reader = NULL;
    }
    if (!strcmp(which, "join-close-fail"))
      h.close_fail = h.closes + 1;
    int joined = lml_join(&s, 3000);
    unsigned fatal =
        !strcmp(which, "worker-user") || !strcmp(which, "environment-null") ||
        !strcmp(which, "environment-uncertain") ||
        !strcmp(which, "destroy-fail") || !strcmp(which, "process-uncertain") ||
        !strcmp(which, "process-partial") ||
        !strcmp(which, "fallback-uncertain") ||
        !strcmp(which, "source-close-fail") ||
        !strcmp(which, "join-close-fail") || !strcmp(which, "open-uncertain") ||
        !strcmp(which, "duplicate-uncertain");
    fatal = fatal || !strcmp(which, "child-thread-close-fail") ||
            !strcmp(which, "child-process-close-fail") ||
            !strcmp(which, "primary-close-fail");
    assert((joined < 0) == (int)fatal);
    unsigned expected =
        (!strcmp(which, "self") || !strcmp(which, "caller") ||
         !strcmp(which, "console") || !strcmp(which, "system-thread") ||
         !strcmp(which, "busy") || !strcmp(which, "two-jobs") ||
         !strcmp(which, "join-exit-fail") || !strcmp(which, "join-wait-fail") ||
         !strcmp(which, "join-close-fail") || !strcmp(which, "fallback") ||
         !strcmp(which, "destroy-fail") ||
         !strcmp(which, "child-thread-close-fail") ||
         !strcmp(which, "child-process-close-fail") ||
         !strcmp(which, "primary-close-fail"));
    assert(s.launched == expected);
    if (la.as_user || la.as_self) {
      struct lml_plan expected_plan;
      assert(lml_plan(module, pipe, 43, &expected_plan));
      assert(!memcmp(la.last_command, expected_plan.command,
                     sizeof(la.last_command)));
    }
    if (!strcmp(which, "caller") || !strcmp(which, "caller-no-fallback"))
      assert(s.selection == LML_CALLER && s.target.session == 8 &&
             !la.process_opens && !la.as_self);
    if (!strcmp(which, "console") || !strcmp(which, "system-thread"))
      assert(s.selection == LML_CONSOLE && s.target.session == 7 &&
             la.wts == 1);
    if (!strcmp(which, "fallback"))
      assert(la.as_user == 1 && la.as_self == 1 && la.last_command[0] == '"');
    if (!strcmp(which, "identity-change"))
      assert(la.as_user == 1 && !la.as_self);
    if (!strcmp(which, "process-uncertain") ||
        !strcmp(which, "fallback-uncertain") ||
        !strcmp(which, "process-partial"))
      assert(s.uncertain && s.child.process && s.primary && s.environment &&
             !la.environment_destroys);
    if (!strcmp(which, "two-jobs")) {
      assert(lml_start(&s, module, pipe, 44) == 1 && lml_join(&s, 3000) == 1 &&
             s.launched == 2 && s.requested == 2 && h.threads == 2);
    }
    unsigned creates = la.as_user + la.as_self, closes = h.closes;
    if (fatal) {
      assert(!lml_close(&s, 0) && s.magic == LML_MAGIC &&
             lml_start(&s, module, pipe, 45) < 0);
      assert(la.as_user + la.as_self == creates && h.closes == closes);
    } else {
      assert(lml_close(&s, 3000) && !s.magic && !s.primary && !s.source_token &&
             !s.environment && !s.worker);
      assert(h.closes ==
             h.events + h.threads - (!strcmp(which, "thread-fail") ? 1u : 0u));
    }
  }
  launch_cleanup();
  printf("%s language monitor launch passed; pthread Win32 model only\n",
         which);
  return 0;
}
