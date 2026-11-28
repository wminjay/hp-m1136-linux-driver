# Provisional native language-monitor reader and completion queue

This is an unregistered partial monitor, with 35 temporary M1136LM exports and no original factory exports. It imports 24 KERNEL32 APIs plus MSVCRT.strtod and rand, and resolves spooler APIs and optional CancelSynchronousIo from loaded system modules. The PE files have not been executed on Windows.

Build from source, specifying new absolute output and absolute LLVM tool paths:

```sh
python3 tools/build_language_monitor_workers_win32.py --arch x64 --output /absolute/new-directory --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Select x86 for 32 bit. macOS may require --linker-library-path. Run the synthetic native tests from the source root:

```sh
python3 -m unittest -v test_language_monitor_workers test_language_monitor_reply test_language_monitor_system test_language_monitor_end test_language_monitor_stream test_language_monitor
```

Reproduce the separate ThreadSanitizer check with a compiler that supports it:

```sh
python3 -c "import unittest; from test_language_monitor_workers import Native; Native.test_thread=lambda self:self.scenarios(['-O1','-g','-fsanitize=thread']); result=unittest.TextTestRunner().run(unittest.TestSuite([Native('test_thread')])); raise SystemExit(not result.wasSuccessful())"
```

The worker tests use real pthreads and synthetic Win32/port/spooler functions. Each configuration runs 44 scenarios and 19 additional early-response races. ASan/UBSan and a separate ThreadSanitizer run exercise the same ownership paths. These are not Windows kernel or printer tests.

WorkerInit borrows a live immutable lower ReadPort and port handle from the base, owns a critical section, two manual-reset reply events, one manual-reset queue event, and a persistent completion thread. It holds a port active reference. Effects for settings, notifications, online/status, deleting and reports must be thread-safe and independently own all references needed after the current EndDoc is detached. Upper notify_deleting and release_buffers are required; readback/shared_end/end_hook are optional. There is no fake default broker, cache or buffer factory.

WorkerStart creates the reader with CreateThread and priority -2. Call it before WorkerBind when the stream declares reader_active. The binding's read_seconds must match the owner's configuration. CreateThread may run before the creating call returns; thread entries do not read their own handle fields. Reader state is exclusively owned by that thread. A locked control copy and a separate published snapshot bridge EndDoc, including sync tokens before the corresponding write. EndDoc's optional publish hook is installed by WorkerBind. Queued events are signaled only after the batch snapshot is published.

WorkerBind composes native lifecycle services with SystemConfigure. WorkerFinish executes the existing EndDoc flow. A deferred named job can return zero with finished=1; do not retry it. The queue owns a copied job id and independent native completion context, not EndDoc/stream/base pointers. WorkerUnbind requires finished and transfers the reader and copied queue job references entirely to this port owner before SystemDetach. The caller may then release its EndDoc/stream binding, but must keep the lower port, owner, callbacks and executable code alive. Each copied queue job separately pins the port until completion and successful free.

Replies mark only owned queued jobs. An early terminal reply is latched only for the current owned binding, and the first accepted terminal result wins. END uses command 7, CANCELED uses 3, and reader exit drains remaining unmarked jobs with 5. Default queued command is 6. One persistent worker completes jobs exactly once through the existing native completion policy. It replaces the original per-reply unjoined threads and unsafe list races; allocation layout is private, not an original binary object ABI.

WorkerStop requests cooperative stop and, when available, CancelSynchronousIo. Cancellation is not a join. WorkerJoin confirms a signaled thread, obtains its non-259 exit status and closes its handle. A failed/expired observation retains the same handle, lower port, state and code; a later Join can observe it again. Failed handle closes are never retried automatically. No TerminateThread is used. Providers must offer bounded or cancelable ReadPort behavior; a cancellation race or noncancelable provider can leave the reader retained. XP/older provider compatibility and Windows execution are not verified by the pthread model.

WorkerClose refuses a live binding, queued/inflight job or failed retained completion. Otherwise it stops/joins the reader, stops/joins the completion worker, closes its three events and deletes its lock, then releases its port reference. Keep synchronization objects open until every waiter is joined. Fatal effects, unknown cleanup or partial completion block new work and retain evidence/resources instead of repeating commands, notifications or outstanding-count changes.

The upper factory/StartDoc and outstanding accounting are still external. Caller entry points are serialized; busy fields elsewhere are not a replacement for that serialization. The snapshot reports reader state; owner errors/blocked state are also recorded in the owner's atomic fields. A future factory must publish snapshots before user I/O and prevent base/lower Close while this owner remains alive. Native IPC/cache storage, upper buffer/shared owners, full Windows spooler integration, UI/SDK, installation and hardware acceptance remain open. Do not register this DLL as a replacement driver.

GPL-2.0-or-later; see GPL-2.0.txt and SPDX headers.
