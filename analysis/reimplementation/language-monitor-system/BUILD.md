# Native system policy for the partial language monitor

This increment supplies real Win32 implementations for job flags, queue queries,
registry writes, completion counters/events, SetJob/SetPrinter transitions and
status message framing. Reader/queue synchronization, IPC delivery, listener/UI
callbacks, original factories and StartDoc accounting still need their native
owners. This is not an installable replacement monitor. No Windows PE was run.

From `source/` run:

```
python3 -m unittest -v test_language_monitor_system test_language_monitor_end test_language_monitor_stream test_language_monitor
```

The ten checks exercise 89 new system scenarios, 70 EndDoc, 53 stream and 49 base
scenarios in optimized and ASan/UBSan builds, plus independent startup/EOJ byte
oracles. All Win32 APIs, broker callbacks and printer handles are synthetic.
The Pi fixture also links libatomic for ARMv6; Windows emits inline atomics and
has no CRT or libatomic dependency.

Build provisional Windows x86/x64 artifacts with:

```
python3 tools/build_language_monitor_system_win32.py --arch x64 \
  --output /absolute/new-output-directory \
  --clang /absolute/path/to/clang \
  --dlltool /absolute/path/to/llvm-dlltool \
  --linker /absolute/path/to/lld-link
```

Use `--arch x86` for 32 bit; macOS may require `--linker-library-path`.
Exact commands are in the build evidence. The DLL imports 16 KERNEL32 symbols.
Auxiliary spooler functions prefer already-loaded WINSPOOL.DRV, matching the
original static imports. Borrowed-job queries prefer SPOOLSS, matching the
original base. Both paths support symbol fallback to the other loaded module;
neither loads vendor code. Actual Windows handle/provider compatibility remains
unverified.

Initialize fresh zeroed `lmn_port` using SystemPortInit, a cached ANSI printer
name and `lmn_config`. The port owns its critical section; all_done, listener,
UI target and callbacks are borrowed. Seed outstanding with the original
StartDoc accounting; the StartDoc implementation is still pending. Counter
arithmetic wraps as uint32 and signals only when the decrement reaches zero.
The query budget defaults to 16 MiB; callers can select another DWORD budget.

After base Open/Start and StreamBegin, SystemConfigure binds a fresh native
context and EndDoc state. Supply actual worker/queue lifecycle delegates. Native
query, registry, language, command and completion services replace those slots;
absent optional hooks stay absent. Finish uses this composed table. Base-only
End does not provide the upper lifecycle.

SystemComplete operates on the snapshotted job; notifications deliberately use
the port's current job, as in the original. The completion counter, SetEvent,
listener close, 20-byte clear/job messages, UI callback, SetPrinter command 4 and
version-specific release/delete sequence are performed in the original order.
Ordinary command failures retain the original tolerant flow; unknown ownership,
failed free/close, failed event, or broker uncertainty blocks reuse. Do not
replay after partial effects. No forced TerminateThread path is provided.

SystemDetach requires a finished EndDoc, no reader/deferred owner and no retained
resources. SystemPortClose additionally requires no active bindings, no pending
count or listener. Keep all modules and owner state alive when blocked, pending
or detached conditions are not satisfied. The Windows client only checks pure
ABI paths and critical-section setup/teardown; it never queries a real printer.
