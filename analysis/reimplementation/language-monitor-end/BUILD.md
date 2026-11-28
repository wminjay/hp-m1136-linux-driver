# Injectable EndDoc core, unregistered partial monitor

This increment adds the acquired monitor's upper EndDoc and default EOJ control
flow. It requires injected reader/queue/spooler lifecycle services. Those native
services, the original factory, StartDoc classification, status parser and IPC
are still missing. Do not register this partial DLL as HPM1210LM or infer that
the driver is complete. No Windows PE has been executed for this increment.

From `source/`, run:

```
python3 -m unittest -v test_language_monitor_end test_language_monitor_stream test_language_monitor
```

This runs eight checks: 70 EndDoc, 53 stream and 49 base synthetic scenarios in
optimized and ASan/UBSan configurations, plus independent EOJ and startup byte
oracles. The C EndDoc and stream fixtures also each consume 1,600 independent
vectors. All printer and system APIs are fakes; no device or image is accessed.

Build Windows x86/x64 partial artifacts with:

```
python3 tools/build_language_monitor_end_win32.py --arch x64 \
  --output /absolute/new-output-directory \
  --clang /absolute/path/to/clang \
  --dlltool /absolute/path/to/llvm-dlltool \
  --linker /absolute/path/to/lld-link
```

Use `--arch x86` for 32 bit. The macOS linker may need an explicit
`--linker-library-path`. Evidence records contain exact tool paths and commands.
The DLL imports only eight KERNEL32 functions, with spooler symbols resolved
dynamically as in the previous increment. There is no CRT or vendor dependency.

After base Open/Start and StreamBegin, `M1136LMEndConfigure` takes a fresh zeroed
`lme_state`, the active stream, a complete `lme_services` table and optional
borrowed suffix. `M1136LMFinish` runs the upper sequence. The two original
monitor factory names are not exported. `M1136LMEOJ` only builds a frame and
does not send it. Original temporary base and stream APIs remain available.

Service callbacks own reader/queue synchronization, status notification,
GetJob/EnumJobs policy, registry writes, completion bookkeeping, shared finish
and buffered-data cleanup. They must implement the contracts in the header;
there is no default native service owner yet. A reader must use its own lower
port owner, not the serialized `lms_read` while finish holds stream busy.
Publish private reader snapshots only synchronously inside service callbacks.
Set `legacy_platform` explicitly for the original Win9x offline branch.

`finished` means that this software EndDoc sequence and base cleanup returned.
It is separate from the function return: the original named/deferred successful
hook returns zero from upper EndDoc and suppresses base completion. A live
reader and deferred queue retain independent owners beyond base EndDoc. Preserve
their code, state and services. `reader_present`, blocked state or failed joins
are not permission to free handles. There is no forced TerminateThread path.

Unknown writes, failed joins and failed lifecycle callbacks retain/block the
state and prevent replay or repeated Finish. Worker waits are 500/5000 ms in the
original branches, with an infinite thread join for SYNCEND; services must make
those waits observable and cancellable. Do not use the base-only End API as a
substitute for the upper lifecycle. Synthetic success is not physical output.
