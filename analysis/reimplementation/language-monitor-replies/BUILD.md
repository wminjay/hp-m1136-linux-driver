# Provisional HPM1210LM reply and reader core

This source package is an incremental implementation, not a registered printer driver. No vendor DLL is linked or executed. There are 26 temporary M1136LM exports, including ReplyInit, ReplyFrame, ReplyBatch, ReplyRun, ReplyStatus, ReplyDuplex and ReplyProperties. Original InitializeMonitorEx/InitializePrintMonitor factories are absent.

Build each architecture from source with Python 3, LLVM clang, llvm-dlltool and lld-link, using absolute paths:

```sh
python3 tools/build_language_monitor_reply_win32.py --arch x64 --output /absolute/new-directory --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Use `--arch x86` for 32 bit. macOS may require `--linker-library-path` to the linker's dylib directories. Output directories must be new. The DLL imports 16 KERNEL32 functions and MSVCRT.strtod; spooler functions are dynamically resolved from already loaded system modules. System modules and all callbacks must remain resident while referenced. PE files are cross-built and statically audited; Windows execution is still outstanding.

Run the portable tests from the source root:

```sh
python3 -m unittest -v test_language_monitor_reply test_language_monitor_system test_language_monitor_end test_language_monitor_stream test_language_monitor
```

ReplyInit requires a zeroed caller-owned state and all mandatory effects. Only class_hook and status_gate are optional. Return values greater than zero mean success, zero means ordinary failure/no recipient and negative means fatal/uncertain effects. Payload spans are borrowed during callbacks; asynchronous consumers must copy them before returning. pending_job must search the owner's queued jobs only, returning zero for an unknown job; it is not permission to issue a system command against an arbitrary printer job.

One reader exclusively owns lmp_state and must publish snapshots through its thread owner. busy rejects reentry but is not cross-thread synchronization. ReplyBatch is one successful ReadPort result, at most 4095 bytes: it changes embedded NUL to !, dispatches each FF-terminated frame in order, processes remaining complete frames after an exit request, and discards an unfinished tail exactly as the recovered worker does. Fatal callback failures block reuse and retain failed/unprocessed data; do not replay effects. ReplyFrame is a direct complete-frame helper; it sanitizes NUL to ! but does not split FF.

ReplyRun implements the portable loop, with an unlimited initial wait, configurable subsequent timeout and 50ms default polling, strict uint32 elapsed comparison, and error 995 mapped to zero progress. The input owner must provide finite/cancellable reads, stop synchronization, actual thread creation/cancel/join and event/queue ownership. A normal stop is distinct from read failure. An unconfirmed join must retain the state, port and executable code. Do not mutate state from EndDoc concurrently. ReplyRun does not create a Windows thread or bind native I/O.

Default inquiry hooks update through effects; status maps and notification/report dispatch preserve the recovered priority and data shapes. Report storage effects and the profile-property visitor are parsing boundaries, not native cache files, versioning or encryption. Nonstandard arbitrary decimal duplex strings, x86 x87 intermediates and Windows CRT locale behavior remain unverified; valid printer half-integer offsets have independent uint32 round-trip checks.

SystemPortInit/Configure/Complete/Detach/Close retain the previous ownership rules. Configure still requires reader and completion-queue services. Pending/uncertain readers, resources or jobs prevent detach/destruction. The upper factory, StartDoc classification/counters, native reader/queue/IPC/cache owners and actual Windows spooler integration remain to be implemented. Do not register or replace an installed language monitor with this partial DLL.

The full original driver scope, UI/SDK and install/uninstall verification remain open. The packaged tests use synthetic APIs only and do not access USB, queues, services, printing or private images. GPL-2.0-or-later; see GPL-2.0.txt and source SPDX headers.
