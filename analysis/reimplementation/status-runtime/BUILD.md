# Partial status application runtime

This independent GPL-2.0-or-later package adds option parsing, owned message clones, a GUI-facing lease queue and a native receiver-thread owner to the preceding status pipe client. It is not a replacement status application: windows, dialog/controller policy, original C++ ABI, an application entry point, monitor launcher, HTTP mapping producer and installer are still absent. Windows executions remain zero. No vendor executable/resource DLL is distributed.

From the extracted `source/` directory:

```sh
python3 -B -m unittest -v test_status_message test_status_message_win32 test_status_runtime test_status_runtime_win32
```

Eight methods cover optimized and ASan/UBSan builds: 36 frame scenarios, 48 client scenarios, 26 options/clone scenarios and 33 runtime-owner scenarios. WinAPI calls are synthetic; pthreads and their synchronization are real. ThreadSanitizer evidence covers both threaded groups. Pi evidence runs native ARMv6/32-bit C with the same synthetic WinAPI model, not Windows API execution or hardware.

Cross-build each architecture into a fresh directory, specifying absolute tool paths:

```sh
python3 -B tools/build_status_runtime_win32.py --arch x64 --output /absolute/new-directory --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

`--arch x86` selects 32-bit stdcall exports. Callbacks use C convention. `--linker-library-path` sets host DYLD_LIBRARY_PATH if required. The Windows-6.0-minimum DLL contains 23 provisional C exports, only KERNEL32 imports, no CRT startup/TLS, and x64 unwind tables. It includes the previous 11 message/client exports. New parsing/clone/runtime names and ordinals are not original C++ exports. Rebuild verification compares all four shipped PEs byte for byte without executing them.

The matching `test-status-runtime.exe` and `m1136_status_runtime_partial.dll` must be adjacent for a future isolated Windows run. The probe loads the DLL by an absolute path derived from its own executable, creates two unique local first-instance pipes and exercises corrected configuration parsing, a receiver thread, filtering, split document payload, a 5000-byte OEM message, stable simultaneous leases across receiver exit, request output and cleanup. It uses neither spooler/device nor original vendor code. Exit 0 plus `status runtime native Windows pipe probe passed` would indicate that probe passed. No such execution has occurred. Failure exits this isolated process with uncertain objects/code retained until the process boundary.

Zero-initialize fresh options/runtime objects. `NSAParseTokens` accepts already-separated UTF16 tokens, including empty values and ordinary empty-valued flags. It splits only the first `=`, compares keys case-sensitively and uses last assignment. Empty keys are ignored. `inputPipe` is copied to a 256-unit buffer; `printerid` is parsed as decimal into a DWORD and unsuccessful conversion preserves the previous value. Numeric overflow is explicitly modulo32. Other properties borrow immutable token storage. Limits are 128 distinct ordinary properties, 256 arguments and 32767 UTF16 units per input/token; oversized inputPipe is rejected instead of invoking a terminating CRT constraint handler.

`NSAParseLine` splits literal spaces, with no quote/backslash processing and no tab delimiter. Mode `NSA_ORIGINAL_SPLIT=0` reproduces the acquired raw splitter's absolute delimiter-index-as-substring-count anomaly. For `inputPipe=in outputPipe=out printerid=123`, the second property becomes `out printerid=12`. `NSA_CORRECTED_SPLIT=1` explicitly fixes the count to delimiter-start; the Windows probe selects this policy. This is not evidence that the original program parses that line correctly. The typed argument API is useful when an application already has a properly separated vector.

Message clones own their struct, raw prefix and all rebased text spans, including inline media text. Size/clone validate bounds and reject overlap. The runtime opens existing pipes through the preceding client, copies needed names/configuration, and runs Next on its own receiver thread. It owns one manual `ready` event for a future GUI wait. Take returns a const message lease; Release must succeed before that lease disappears. The budget (default 16MiB, maximum configurable 64MiB) includes queued and leased messages. Exhaustion is reported and stops reception; it never silently drops/replays messages. This bound is a deliberate difference from an unconstrained original C++ broker.

Take/Release may run concurrently under the runtime lock. Stop may run concurrently with receiver/request actors; it is a cooperative signal, not an I/O or callback completion barrier. Queue insertion, ready resets, terminal publication and Stop's ready publication use the same critical section. A controlled Stop/ResetEvent test fails against the retained pre-fix source and passes against the corrected source. Join re-observes the same receiver handle after a timeout/query failure. A confirmed join is required before code/owner release. Unknown client I/O remains retained until Settle confirms completion of that original operation.

Open/Join/Close must be serialized by the application with public calls. Close signals stop and joins the receiver, requires both queue and lease lists empty, then settles/closes the original client before releasing ready/critical-section ownership. Call Take/Release to drain known messages after joining. A timeout does not authorize freeing/retrying requests. Failed handle/heap cleanup retains ownership and blocks automatic repeats; keep runtime memory, DLL and callbacks resident. A ready event is borrowed and must never be closed by its GUI consumer. There is no TerminateThread or automatic output replay.

See evidence JSONs for precise scope. The portable/controller-facing queue is implemented; status display, ACP conversion for UI, controller policies, localization, settings persistence and full Windows integration are still required by the complete driver goal.
