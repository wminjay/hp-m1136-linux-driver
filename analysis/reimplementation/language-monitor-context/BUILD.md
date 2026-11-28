# Status context in the language monitor (partial driver)

The NT upper monitor now sends the original ZLMS category 0 / subcode 1
printer context before job notifications. Its payload is a NUL-terminated
UTF-16LE port name, a NUL-terminated UTF-16LE printer name, and four zero bytes.
The context belongs to a binding/job. It is copied into owned storage and
replayed to a new pipe peer before that peer becomes eligible for other
notifications. Completion removes only the matching job's saved context.

The existing broker lock protects the binding list, context replacement,
header/payload pairs, accept publication and release. A stop during replay
does not publish the new peer. Known failed writes drop that peer; uncertain
I/O retains its original OVERLAPPED/buffer/handle and blocks the broker.
Failed security-descriptor release now returns false to BOOL-style callers.

The standalone IPC probe interface uses **layout ABI 2** and the new filename
`m1136_language_monitor_ipc_v2_partial.dll`. Rebuild its private clients with
the same header. Existing private ordinals 1–54 remain in place; the new
`M1136LMIpcContext` is ordinal 55. The monitor's original MONITOR/MONITOREX
interfaces and original entry names are unchanged. This does not establish
binary compatibility between old/new private structure layouts.

## Source build and model tests

Use Python 3 with a C11 compiler and pthreads. From the source root:

```sh
python3 -m unittest test_language_monitor_context test_language_monitor_ipc test_language_monitor_factory
```

The fixtures replace Windows APIs, pipes, printer services and EWS effects.
They exercise real pthreads plus the real message decoder/controller, with
independent Python UTF-16/header byte expectations. Optimized, ASan/UBSan and
selected ThreadSanitizer configurations are included. They do not access a
printer or prove Windows behavior. Pi validation uses ordinary-user ARMv6
GCC O0/O2 builds of these replacements, without USB or service changes.

## Windows cross builds

Supply explicit absolute tool paths and fresh output directories:

```sh
python3 tools/build_language_monitor_ipc_win32.py \
  --arch x64 --output /absolute/path/to/new-ipc-output \
  --clang /absolute/path/to/clang --dlltool /absolute/path/to/llvm-dlltool \
  --linker /absolute/path/to/lld-link
python3 tools/build_language_monitor_factory_win32.py \
  --arch x64 --output /absolute/path/to/new-factory-output \
  --clang /absolute/path/to/clang --dlltool /absolute/path/to/llvm-dlltool \
  --linker /absolute/path/to/lld-link
```

Use `--arch x86` for the other architecture. A linker-only dylib search path
can be supplied with `--linker-library-path` on the development Mac. The local
builds used clang/dlltool 20.1.2 and lld-link 23.1.6. The four build groups
produce eight PE files. They have not executed in Windows.

`test-language-monitor-ipc.exe` is a local named-pipe probe. It registers a
synthetic port identity, connects after context registration, reads the two
messages with bounded overlapped waits and checks the bytes. It submits no
print job and does not open a printer. Pending client I/O storage stays
resident through the process boundary if completion cannot be established.

The monitor DLL still has no installer or automatic status-application
launcher. The existing standalone status application must be started
separately with its pipe/printer ID options. The acquired launcher's bounded
retry policy is replaced here by saved context replay; exact timing, Windows
spooler integration, original C++ ABI, user/session handling and complete
UI/SDK/installation acceptance remain open.

The source-only archive includes the corresponding sources, tests, build
scripts and GPL-2.0 license text. It contains no HP binary/resources, compiled
Windows code, OS media, toolchain or credentials. Independent components are
GPL-2.0-or-later; Windows system dependencies retain their own terms. This is
a component source archive, not the full replicated driver distribution.
