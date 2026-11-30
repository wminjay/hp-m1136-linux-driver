# Original monitor entries and standard lifecycle, partial implementation

The language monitor assembles the base, PJL, EndDoc, system, reader, queue,
cache and IPC modules behind the original exports and the Windows 10
MONITOR2 entry. The [report](REPORT.md) records the Windows PE checks and
remaining Spooler and installation work.

Build with `tools/build_language_monitor_factory_win32.py` and supply
`--arch`, `--output`, `--clang`, `--dlltool` and `--linker`. Use
`--linker-library-path` when the linker dependencies require it. The 30 native
inputs produce 16 C objects for the DLL.

| Ordinal | Name | x86 stack bytes |
|---|---|---:|
| 1 | InitializeMonitorEx | 8 |
| 2 | InitializePrintMonitor | 4 |
| 3 | M1136LMFactorySnapshot | 4 |
| 4 | M1136LMPlanLaunch | 16 |
| 5 | InitializePrintMonitor2 | 8 |

The first two names/ordinals match the original. The third is a provisional
diagnostic returning six DWORDs: published ports, quarantined failed opens,
broker references, broker state, outstanding count and connected clients.
It is not an original API. The preceding 54 test-only exports are not exposed
by this DLL. Both original entry tables remain in the module for its lifetime.

On Windows 10, `InitializePrintMonitor2` publishes the MONITOR2 table and
allocates a handle for each instance. Shutdown releases that handle. OpenPortEx
passes the lower monitor instance to its OpenPort callback and copies the
callbacks available within the lower monitor's advertised table size. It
retains the returned lower port handle for subsequent calls. If the lower
monitor implements SendRecvBidiDataFromPort, the adapter forwards the request
and returns the lower callback's result. The current native checks and package
status are in the [report](REPORT.md#当前-windows-的-monitor2-入口).

InitializeMonitorEx copies the common 13-slot table. InitializePrintMonitor
requires a nonempty registry-root argument and returns the NT MONITOREX table.
Its advertised size is the 14-pointer MONITOR member: 56 bytes on x86 and 112
on x64; the full structures occupy 60 and 120 bytes. The unused/optional slots
stay null as in the original tables. The legacy table uses the common base
job path, without PJL/upper services. Current platform configuration is NT
Unicode with Windows 6.0 as the PE subsystem minimum; ANSI/Windows 5.x are not
claimed to work.

OpenPortEx validates the required lower callbacks, copies its table through the
base owner and retains the lower port. It acquires its own module reference by
code address and loads SPOOLSS/WINSPOOL from absolute SystemDirectory paths.
The upper path owns two events, serialized public/setting locks, the existing
system port, cache, reader/queue owner, IPC binding and a shared broker reference.
The original notification GUID is used. Broker creation is eager at upper
OpenPortEx in this increment, unlike the original conditional StartDoc setup.
Opening beside an existing owner of the original pipe name can therefore fail.

Public handles are checked against the factory's list before dereferencing.
Calls reserve a reference before taking the port lock; close refuses active
calls and live jobs. Failed opens with uncertain lower handles/cleanup remain
quarantined with their resources and code references. Unknown close/free results
are retained, not replayed. The diagnostic exposes those retained owners.

Standard StartDoc increments the outstanding counter and delegates the lower
start. Known lower failures decrement it exactly once. Classification retains
the NulPort prefix, monitor-registry TCP/IP lookup, optional timeout provider,
and zero-length read probe (success/995/1450 select bidirectional class 1;
unsupported read selects class 2; TCP selects class 3). The Status DWORD and
read/write timeout DWORDs select worker behavior. Queue-name changes are rejected
with ERROR_BUSY while this owner is associated with the original name.

The composed default effects use actual Get/SetPrinterData, GetJob,
SetPort/SetPrinter, online events, cache storage and IPC. Start emits the listener
and Unicode document/job notifications when enabled. The document payload budget
is 2,045 UTF16 units including its terminator. Default deleting notification is
category 2/event 19. Empty standard auxiliary/shared-buffer sets are checked at
release; no shared-memory channel is fabricated. Channels opened through the
base DOC_INFO_2 mode bypass PJL startup. HTTP/AppRequest/PJLPass document prefixes
currently return ERROR_NOT_SUPPORTED before lower StartDoc. Their proper
implementations, the status-server executable and optional model hooks remain
required future work.

Write/Read use the existing stream core, EndDoc uses the existing reader/system
binding and unbinds only after finish. A deferred job keeps its independent queue
copy and port reference. Close waits for outstanding jobs and then queue node
cleanup; the completion event alone does not prove that bookkeeping has finished.
Only after joining reader/queue and closing their events may it release cache
and IPC references, lower port, spooler modules and the self-module reference.

There is a deliberately open class-3 issue: the assembled EndDoc core executes
two completion calls after a single StartDoc count, producing 0xffffffff. The
test records the underflow and verifies that close retains the port with
ERROR_BUSY. This is not a successful TCP lifecycle. Static original control
flow also has these two calls, but actual original Windows reachability has not
been tested. Do not change the counter to make this test superficially green.
Resolve the original callback/counter contract before claiming P04 completion.

Original control flow returns zero from the class-3 EOJ stop branch. This
increment makes that return explicit and asserts hook_result==0 in the existing
EndDoc fixture. The preceding helper already returned zero, so this is a source
clarification and a stronger assertion, not a behavior fix; the four PEs are
unchanged from the preceding source snapshot. The two completion calls and
outstanding-counter problem remain visible.

Host validation:

```
python3 -m unittest -v test_language_monitor_factory test_language_monitor_ipc test_language_monitor_cache test_language_monitor_workers test_language_monitor_reply test_language_monitor_system test_language_monitor_end test_language_monitor_stream test_language_monitor
```

The Windows executable loads the DLL, calls the entry points and checks cleanup
after OpenPortEx fails with the missing WinPE Spooler dependency. Pi tests use
real pthreads and synthetic Win32, Spooler and pipe functions, with cache
disabled through the acquired UTEnc setting. The cache has separate format
and file tests. Full Spooler and physical printing still require device and
queue validation.
