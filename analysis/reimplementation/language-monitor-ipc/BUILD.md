# Native local notification broker, partial monitor

This is an unregistered increment of the complete-driver project. It retains
the previous 47 provisional APIs and adds seven IPC APIs. It does not export
the original monitor factories and cannot replace the installed HP monitor.
No Windows PE has been executed. Pi results use synthetic pipe/Win32 APIs and
real pthreads; they do not prove Windows named-pipe interoperability.

The builder is `tools/build_language_monitor_ipc_win32.py`, with the same
`--arch`, `--output`, `--clang`, `--dlltool`, `--linker`, and
`--linker-library-path` arguments as the preceding cache builder. It copies 24
native inputs, compiles 13 C files, and emits a partial DLL and local IPC smoke
probe for x86 or x64. Run host checks from the source root with:

```
python3 -m unittest -v test_language_monitor_ipc test_language_monitor_cache test_language_monitor_workers test_language_monitor_reply test_language_monitor_system test_language_monitor_end test_language_monitor_stream test_language_monitor
```

The new entry points, appended at ordinals 48–54, are:

| Export suffix | x86 stack bytes | Implementation |
|---|---:|---|
| IpcHeader | 20 | lmi_header |
| IpcInit | 12 | lmi_initialize |
| IpcNotify | 20 | lmi_notify |
| IpcAttach | 20 | lmi_attach |
| IpcRelease | 4 | lmi_release |
| IpcStop | 8 | lmi_stop |
| IpcClose | 4 | lmi_close |

Each export starts with `M1136LM`. The DLL imports KERNEL32, ADVAPI32 security
descriptor conversion, and MSVCRT `rand`/`strtod`. It dynamically resolves the
same spooler functions as the preceding implementation. The OS subsystem
minimum remains Windows 6.0; Windows 5.x and actual Windows API behavior remain
unverified. The local probe creates a PID-specific pipe and closes the listener
without accessing a printer. If shutdown cannot be confirmed it retains the
module until process exit. It has not been executed.

Use fresh zeroed caller-owned broker and binding storage. The broker name is
required factory configuration, up to 246 bytes excluding the local pipe prefix.
It accepts a basename, never an arbitrary path. The first instance is created
before returning from IpcInit, preventing a name collision from silently sharing
an existing server. The server thread handles a client connecting before
ConnectNamedPipe and overlapped pending connections.

Construction order is broker initialization, SystemPortInit with notifications
temporarily disabled, IpcAttach, then setting the port's notifications flag under
its CS before initializing any worker. Attach installs native notify/broadcast/
job_signal and returns a composed effects table. Pass that table as the worker
effects, or into CacheWorkerInit so cache storage wraps it. Other effects and
listener/UI hooks remain explicit borrowed delegates; attach supplies no fake
setting/status/UI success functions. Attach refuses a live worker/port binding
or a second IPC binding on the same port.

The server has a 255-client resource budget and a 4,096-byte payload limit.
All five header DWORDs are explicitly little endian. Header and payload remain
two separate message writes and are serialized together for each recipient.
For the existing system completion callbacks, broadcast sends both the event-4
header and current-job DWORD atomically; job_signal acknowledges that same
payload instead of sending it twice. Event 10 has no payload. A newly connected
peer cannot receive a payload without its header. Any complete recipient counts
as a delivery; zero recipients remains an ordinary no-delivery result.

Each peer owns its manual-reset event, OVERLAPPED, write buffer and API-count
storage. WriteFile receives a non-null count pointer for Windows 7, while only
GetOverlappedResult determines actual completion and bytes. Config defaults are
1,000 ms for write and cancellation observation and 5,000 ms for thread join;
infinite configured waits are rejected. Cancellation uses CancelIo on the
issuing thread. Cancellation alone never authorizes buffer/handle release.
Incomplete or invalid completion observation, overcount, and unknown close/free
failure block the owner and retain the affected resources. Short writes and
completed broken-pipe errors remove that recipient without replay. Stop can
reobserve its original thread handle after a failed wait/exit query; it never
starts another listener. A failed thread-handle close is retained without retry.

Shutdown order is to complete/detach jobs and confirm WorkerClose, release any
cache's worker reference, SystemPortClose, IpcRelease while both owner objects
still exist, then CacheClose and IpcClose. Broker close refuses live bindings.
Stop alone does not release port bindings. Borrowed callbacks and all module
code must remain resident throughout this order; a blocked owner retains them.

Compared with the original, the ACL denies network access, grants full control
to LocalSystem/administrators/owner, and grants authenticated local clients
read and FILE_WRITE_ATTRIBUTES without FILE_CREATE_PIPE_INSTANCE. Handles are
not inheritable. Null DACL, thread termination, unbounded/zero-progress write
loops, global list races and cross-client header/payload delivery are not
reproduced. ACLs, cancellation timing, message-read-mode clients and 255-client
load still require Windows testing. Status-server launch/request handling,
default listener/UI hooks, factory/StartDoc and complete installation remain
open work under the original full scope.
