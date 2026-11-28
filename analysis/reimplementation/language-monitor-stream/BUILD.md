# Partial language monitor stream build

This is an unregistered, incomplete HPM1210LM-compatible implementation. It
provides a caller-owned base port/job layer plus upper read/write phases and
default PJL startup. It is not a replacement installed language monitor. It
does not export InitializeMonitorEx or InitializePrintMonitor. Original factory,
StartDoc classification, worker/IPC lifecycle, status parsing and upper EndDoc
are still pending. No Windows PE has been executed for this increment.

From `source/`, run `python3 -m unittest -v test_language_monitor_stream
test_language_monitor`. These compile synthetic APIs and never open a device.
The three stream checks include 53 scenarios in optimized and ASan/UBSan builds,
1,600 independent Python byte expectations and the same vectors in both C
fixtures. The two base checks cover 49 existing scenarios each.

Cross-build each architecture with:

```
python3 tools/build_language_monitor_stream_win32.py --arch x64 \
  --output /absolute/new-output-directory \
  --clang /absolute/path/to/clang \
  --dlltool /absolute/path/to/llvm-dlltool \
  --linker /absolute/path/to/lld-link
```

Use `--arch x86` for 32 bit. On macOS the linker may additionally need
`--linker-library-path` for its shared libraries. Exact tool paths and commands
are in `evidence/x86-build.json` and `evidence/x64-build.json`. There is no vendor
DLL dependency or SDK header download. The DLL imports eight KERNEL32 symbols
and resolves already-loaded SPOOLSS or WINSPOOL.DRV functions dynamically.

The API requires fresh zeroed `lm_state` and `lms_state`. First call
`M1136LMOpen` and `M1136LMStart`, then `M1136LMStreamBegin`. The caller must
currently supply port class, reader availability and named-job state. Send
through `M1136LMStreamWrite` and `M1136LMStreamRead`. These temporary APIs do not
provide a complete upper EndDoc or worker shutdown contract; base End/Close
alone cannot stand in for the original monitor's full lifecycle.

Serialize calls and keep all state, modules, lower callbacks and backend data
alive while the job is active or blocked. Failed writes and failed owned-handle
cleanup block reuse. Retained unknown handles are not automatically closed.
The original sometimes trusted dirty failure counts; this implementation
preserves uncertainty and does not replay them. Successful zero writes during
the PJL prefix retry until the original strict unsigned timeout expires.
`GetTickCount` must advance; synthetic frozen clocks are not supported.

The included Windows client tests ABI entry points, the pure prefix and a
synthetic lower port. It does not call real StartDoc or create a spooler job.
Its presence is not evidence of Windows execution or printer compatibility.
