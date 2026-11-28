# Partial language-monitor status launcher

This source bundle contains an independent C11 Windows monitor and its sibling
status application. It is not an installed, signed, or accepted complete driver.
The original two monitor entry names and tables remain unchanged. The private
diagnostic export `M1136LMPlanLaunch` (ordinal 4) only constructs a launch plan;
the Windows entry probe does not launch a child, register a monitor, or print.

The NT upper monitor requests the optional status application on a normal
bidirectional job with notifications enabled. It excludes the special request
and HTTP/shared paths. The image is always the monitor DLL directory plus
`m1136-status.exe`, passed as an explicit absolute application name. The owned,
mutable command line is:

```
"<same directory>\m1136-status.exe" inputPipe=\\.\pipe\<broker> printerid=<decimal>
```

The existing application uses the corrected argument split mode. No output
pipe/control bus is implemented. Paths are local drive-absolute UTF-16, shorter
than 260 code units; UNC and long-path deployment are not supported here.

The launcher captures an existing interactive caller token, otherwise its own
interactive process token. LocalSystem/session 0 may request the active console
user through WTSQueryUserToken. Other service/session-0 cases are skipped.
No process-token harvesting, credential prompts, explicit privilege enabling,
caller impersonation changes, or desktop ACL changes are used. The worker
requires its own thread to be unimpersonated. It builds a Unicode user
environment without inheriting the service environment and passes
`bInheritHandles=FALSE`. Desktop access and an already available user profile
remain OS prerequisites. RDP-only service fallback is not implemented.

An ordinary same-process user can fall back to CreateProcessW after a known
1314 failure with untouched output, only after rechecking its SID/session.
Caller and console selections cannot use that fallback. Unknown creation or
cleanup results retain their state. A live launcher prevents port/DLL release;
a later close can reobserve that same worker. There is no thread termination,
blind child replay, or waiting for the independent GUI process to exit. Process
creation success does not prove that the GUI became ready or received a frame.

## Tests

On a host with Python 3, a C11 compiler, pthreads and the named sanitizers:

```
python3 -m unittest -v test_language_monitor_launch test_language_monitor_factory
```

The suite runs 49 launcher cases and 54 factory cases under optimization and
ASan/UBSan, plus six launcher cases under ThreadSanitizer: 212 model executions.
All identities, Windows APIs and child processes are synthetic; only pthread
threads/memory are real. ARMv6/32-bit GCC O0/O2 validation is recorded separately
as 206 model executions. It is not Windows runtime or printer acceptance.

## Windows cross-build

Use absolute paths to clang, llvm-dlltool and lld-link. Each output directory
must be absent with an existing parent. Repeat with x86 and x64:

```
python3 tools/build_language_monitor_factory_win32.py --output /absolute/build/factory-x64 --arch x64 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
python3 tools/build_status_gui_win32.py --output /absolute/build/gui-x64 --arch x64 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

On macOS, a linker with nonstandard shared-library dependencies may also need
`--linker-library-path` with its actual colon-separated library directories.
The factory imports KERNEL32, ADVAPI32, MSVCRT, USERENV and WTSAPI32. This candidate
has subsystem 6.0 and does not establish XP support. x86 and x64 structure sizes
and calling conventions are checked at compile time. Static PE checks and exact
rebuilds are not execution evidence.

Keep the matching architecture's `m1136-status.exe` beside
`m1136_language_monitor_factory_partial.dll` in a protected installation
directory for future isolated Windows testing. No registration or installation
is authorized by these build commands. The source package deliberately contains
no binaries, VM media, proprietary DLLs, captured documents, or credentials.

## Remaining acceptance and license

Windows service/user/session/desktop execution, actual spooler and GUI linkage,
missing-executable/error behavior on Windows, original C++ ABI, output control
pipe, cross-job/sticky UI lifecycle, all actions/localization, install/uninstall
and rollback remain open. Independent scanner image acquisition and the full
SDK/legacy platform matrix are separate unfinished requirements.

Project source files carry SPDX license notices. GPL-2.0-or-later code is
accompanied by `driver_reimplementation/licenses/JBIG-GPL-2.0.txt`. No clean-room
or proprietary binary redistribution claim is made.
