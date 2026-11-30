/* SPDX-License-Identifier: GPL-2.0-or-later. Factory and dependency probe. */
#include "language_monitor_factory.h"
LM_IMPORT void LM_CALL ExitProcess(uint32_t);
LM_IMPORT void *LM_CALL GetStdHandle(uint32_t);
typedef int(LM_CALL *legacy_fn)(void *,struct lm_monitor_legacy *);
typedef struct lm_monitor_ex *(LM_CALL *factory_fn)(const uint16_t *);
typedef int(LM_CALL *snapshot_fn)(struct lmf_snapshot *);
typedef int(LM_CALL *plan_fn)(void *,const char *,uint32_t,struct lml_plan *);

static unsigned lower_calls;

static int LM_CALL lower_open(const uint16_t *port, void **out) {
    (void)port;
    (void)out;
    ++lower_calls;
    return 0;
}

static int LM_CALL lower_start(void *port, const uint16_t *printer, uint32_t job,
                              uint32_t level, const void *doc) {
    (void)port;
    (void)printer;
    (void)job;
    (void)level;
    (void)doc;
    ++lower_calls;
    return 0;
}

static int LM_CALL lower_write(void *port, const void *data, uint32_t size, uint32_t *done) {
    (void)port;
    (void)data;
    (void)size;
    (void)done;
    ++lower_calls;
    return 0;
}

static int LM_CALL lower_read(void *port, void *data, uint32_t size, uint32_t *done) {
    return lower_write(port, data, size, done);
}

static int LM_CALL lower_finish(void *port) {
    (void)port;
    ++lower_calls;
    return 0;
}

static int factory_empty(snapshot_fn snapshot) {
    struct lmf_snapshot s;
    return snapshot(&s) && !s.ports && !s.quarantined && !s.broker_refs &&
           !s.broker_state && !s.outstanding && !s.clients;
}

static int absent_spooler_cleanup(const struct lm_monitor *monitor, snapshot_fn snapshot) {
    static const uint16_t suffix[] = L"\\spoolss.dll";
    static uint16_t path[520];
    uint32_t length = GetSystemDirectoryW(path, 500);
    if (!length || length >= 500)
        return 0;
    for (unsigned i = 0; i < sizeof(suffix) / sizeof(*suffix); ++i)
        path[length + i] = suffix[i];
    void *spooler = LoadLibraryW(path);
    if (spooler)
        return FreeLibrary(spooler) ? 2 : 0;
    if (GetLastError() != 126)
        return 0;

    static const struct lm_monitor lower = {
        .open = lower_open, .start = lower_start, .write = lower_write,
        .read = lower_read, .end = lower_finish, .close = lower_finish,
    };
    for (unsigned attempt = 0; attempt < 2; ++attempt) {
        void *port = (void *)monitor;
        if (monitor->open_ex(L"USB001", L"M1136 Validation", &port, &lower) ||
            GetLastError() != 126 || port || lower_calls || !factory_empty(snapshot))
            return 0;
    }
    return 1;
}

void lm_probe_main(void){
  void *module=LoadLibraryW(L"m1136_language_monitor_factory_partial.dll");if(!module){ExitProcess(2);return;}
  legacy_fn legacy=(legacy_fn)GetProcAddress(module,"InitializeMonitorEx");
  factory_fn factory=(factory_fn)GetProcAddress(module,"InitializePrintMonitor");
  snapshot_fn snapshot=(snapshot_fn)GetProcAddress(module,"M1136LMFactorySnapshot");
  plan_fn plan=(plan_fn)GetProcAddress(module,"M1136LMPlanLaunch");
  int pass=legacy&&factory&&snapshot&&plan;
  int dependency_result=0;
  if(pass){
    struct lm_monitor_legacy old;
    pass=!factory(NULL)&&GetLastError()==87&&!legacy(NULL,NULL)&&legacy(NULL,&old)&&old.open_ex&&old.start&&old.write&&old.read&&old.end&&old.close&&old.data&&!old.timeouts;
    struct lm_monitor_ex *table=factory(L"synthetic-registry-key");
    pass=pass&&table&&table->bytes==14*sizeof(void *)&&table->monitor.open_ex&&table->monitor.start&&table->monitor.write&&table->monitor.read&&table->monitor.end&&table->monitor.close&&table->monitor.data&&!table->monitor.timeouts;
    pass=pass&&factory_empty(snapshot);
    struct lml_plan launch;
    pass=pass&&plan(module,"\\\\.\\pipe\\m1136-synthetic-plan",1136,&launch)&&launch.printer_id==1136&&launch.image[0]&&launch.command[0]=='"';
    pass=pass&&!plan(module,"not-a-pipe",0,&launch)&&GetLastError()==123;
    if(pass)dependency_result=absent_spooler_cleanup(&table->monitor,snapshot);
  }
  if(!FreeLibrary(module)||GetModuleHandleA("m1136_language_monitor_factory_partial.dll"))pass=0;
  pass=pass&&dependency_result;
  const char *message=!pass?"monitor factory probe failed\r\n":
      dependency_result==1?"monitor entry tables and absent spoolss cleanup passed\r\n":
      "monitor entry tables passed; spoolss available\r\n";
  uint32_t n=0,done;while(message[n])n++;(void)WriteFile(GetStdHandle((uint32_t)-11),message,n,&done,NULL);ExitProcess(pass?0:1);
}
