# Completion-count ownership in the standard monitor factory

This increment keeps the original monitor entries and the complete-driver scope.
It fixes the assembled factory's TCP/class-3 count leak. It does not provide
Windows execution, physical TCP printing, special HTTP/shared requests, the
status-server executable, complete UI/SDK, installation, or full-driver acceptance.

Build using `tools/build_language_monitor_factory_win32.py` with the same explicit
compiler/linker arguments as the preceding factory package. It emits the same
partial DLL name and entry-table probe for x86/x64. Exports remain
InitializeMonitorEx ordinal 1, InitializePrintMonitor ordinal 2, and provisional
M1136LMFactorySnapshot ordinal 3. MONITOR/MONITOREX and the six-DWORD diagnostic
ABI are unchanged. All native sources must be rebuilt together because internal
configuration/state structures gained fields.

The new immutable `lmn_config.completion_policy` is:

| Value | Symbol | Behavior |
|---:|---|---|
| 0 | LMN_COUNT_EACH | Original per-call uint32 decrement, including wrap; existing system callers keep this default |
| 1 | LMN_COUNT_ONCE | Consume at most one admitted count per lmn_state; reject a first consumption when no count is admitted |

The standard factory selects COUNT_ONCE. StartDoc still admits exactly one count;
it does not add an artificial extra count for TCP jobs. `counter_consumed` is a
dedicated ownership bit, independent of the diagnostic completion_count. Later
completion calls on that same state retain their SetJob/SetPrinter/UI/job-message
control sequence but do not decrement again, signal all_done again, or close the
count-zero listener a second time. A newly configured binding and a freshly
owned queue node start with an unconsumed bit. Two independent states each consume
their own admitted count. Future custom deferral paths must respect that ownership
instead of treating copied metadata as a new admission.

This is an explicit compatibility deviation in factory lifecycle accounting.
Original x64 EndDoc has class-3 calls to completion at RVAs 0x47cb and 0x4881;
completion unconditionally decrements at RVA 0x539b. The original mode remains
available in the internal system interface and continues to pass its wrap tests.
No claim is made that the original DLL decrements only once, and no original
Windows execution was used to justify this policy.

The existing control sequence for one TCP job is still 7,9,6,7,9 in the native
spooler-command model, followed by the base EndDoc behavior. The logical count
now reaches zero once and the port can close. Two TCP jobs and a TCP-to-bidirectional
transition exercise fresh binding ownership, so a consumed token cannot suppress
the next admitted job. Close still waits for queued metadata cleanup and joined
threads before releasing modules and lower handles.

The system fixture checks invalid policies, repeated completion, two independent
bindings, no-admission rejection, and diagnostic-counter wrap. COUNT_EACH still
has the original underflow case. Reentry/partial cleanup failures retain the
existing blocked-state rules; the ownership bit never authorizes replay of
uncertain spooler or cleanup effects.

Run host tests from the source root:

```
python3 -m unittest -v test_language_monitor_factory test_language_monitor_ipc test_language_monitor_cache test_language_monitor_workers test_language_monitor_reply test_language_monitor_system test_language_monitor_end test_language_monitor_stream test_language_monitor
```

Pi validation additionally builds/runs the 94-case system fixture. All Pi and host
spooler/pipe APIs are synthetic; pthreads are real. The factory fixture disables
cache files through UTEnc=4, and the cache retains its separate format/file-model
checks. The Windows probe only inspects entry tables and an empty diagnostic and
has not been executed. Do not install this partial package over a production
driver or treat the count-model result as Windows or physical-print proof.
