/* SPDX-License-Identifier: GPL-2.0-or-later. Entry table probe, no spooler I/O. */
#include "language_monitor_factory.h"
LM_IMPORT void LM_CALL ExitProcess(uint32_t);
LM_IMPORT void *LM_CALL GetStdHandle(uint32_t);
typedef int(LM_CALL *legacy_fn)(void *,struct lm_monitor_legacy *);
typedef struct lm_monitor_ex *(LM_CALL *factory_fn)(const uint16_t *);
typedef int(LM_CALL *snapshot_fn)(struct lmf_snapshot *);
typedef int(LM_CALL *plan_fn)(void *,const char *,uint32_t,struct lml_plan *);
void lm_probe_main(void){
  void *module=LoadLibraryW(L"m1136_language_monitor_factory_partial.dll");if(!module){ExitProcess(2);return;}
  legacy_fn legacy=(legacy_fn)GetProcAddress(module,"InitializeMonitorEx");
  factory_fn factory=(factory_fn)GetProcAddress(module,"InitializePrintMonitor");
  snapshot_fn snapshot=(snapshot_fn)GetProcAddress(module,"M1136LMFactorySnapshot");
  plan_fn plan=(plan_fn)GetProcAddress(module,"M1136LMPlanLaunch");
  int pass=legacy&&factory&&snapshot&&plan;
  if(pass){
    struct lm_monitor_legacy old;struct lmf_snapshot s;
    pass=!factory(NULL)&&GetLastError()==87&&!legacy(NULL,NULL)&&legacy(NULL,&old)&&old.open_ex&&old.start&&old.write&&old.read&&old.end&&old.close&&old.data&&!old.timeouts;
    struct lm_monitor_ex *table=factory(L"synthetic-registry-key");
    pass=pass&&table&&table->bytes==14*sizeof(void *)&&table->monitor.open_ex&&table->monitor.start&&table->monitor.write&&table->monitor.read&&table->monitor.end&&table->monitor.close&&table->monitor.data&&!table->monitor.timeouts;
    pass=pass&&snapshot(&s)&&!s.ports&&!s.quarantined&&!s.broker_refs&&!s.broker_state&&!s.outstanding&&!s.clients;
    struct lml_plan launch;
    pass=pass&&plan(module,"\\\\.\\pipe\\m1136-synthetic-plan",1136,&launch)&&launch.printer_id==1136&&launch.image[0]&&launch.command[0]=='"';
    pass=pass&&!plan(module,"not-a-pipe",0,&launch)&&GetLastError()==123;
  }
  if(!FreeLibrary(module))pass=0;
  const char *message=pass?"monitor entry tables passed; no spooler I/O\n":"monitor entry tables failed\n";
  uint32_t n=0,done;while(message[n])n++;(void)WriteFile(GetStdHandle((uint32_t)-11),message,n,&done,NULL);ExitProcess(pass?0:1);
}
