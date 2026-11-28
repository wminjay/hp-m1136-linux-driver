# Status message transport — partial independent implementation

This package implements the ZLMS message decoder and a typed Windows local-pipe client. It is not an HPM1210SM.exe replacement. No GUI, original command-line parser, C++ zeno message/property ABI, launcher, mapping producer, installer or Windows execution result is supplied. The complete driver remains unfinished. Original vendor binaries are not included.

Build host checks from `source/`:

```sh
python3 -B -m unittest -v test_status_message test_status_message_win32
```

The 36 core and 48 pipe-client scenarios run optimized and with AddressSanitizer/UndefinedBehaviorSanitizer. They exercise bounded framing, fields, filtering, callback failure, independent concurrent I/O, cancellation/unknown completion and partial cleanup. WinAPI calls are synthetic; pthreads are real. The recorded ThreadSanitizer run checks all 48 client scenarios. Pi evidence is ARMv6 Linux native C with those synthetic WinAPI calls, not Windows named pipes or printer hardware.

Cross-build each architecture into a new directory; paths to clang, llvm-dlltool and lld-link must be absolute:

```sh
python3 -B tools/build_status_message_win32.py --arch x64 --output /absolute/new-directory --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Use `--arch x86` for 32-bit. `--linker-library-path` sets the linker's host DYLD_LIBRARY_PATH when required. The DLL links only KERNEL32, uses no CRT/startup/TLS, and has 11 provisional C exports. Ordinals/names are not original SM.exe exports. Windows subsystem minimum is 6.0; the overlapped byte-count output argument is non-null for Windows 7 compatibility. x86 uses stdcall for public functions; callbacks use C calling convention. x64 emits unwind tables and is statically checked for exported/callback code targets. Static checks cannot establish Windows runtime compatibility.

On a disposable Windows test environment, place `test-status-message.exe` and the matching `m1136_status_message_partial.dll` beside each other and execute the probe directly. It loads the DLL by an absolute path derived from its own executable, creates two unique local first-instance pipes, and tests filtering, split document payload, a 5,000-byte OEM message, EOF and a zero-reserved request. It does not touch the spooler, original vendor code, devices, services or user documents. Exit 0 and `status message native Windows pipe probe passed` indicate that probe passed. No such execution has been performed for this release. On failure the isolated process exits without unloading code or freeing uncertain I/O state beneath live actors.

Zero-initialize a fresh `nsm_stream`/`nsm_client`. The core borrows caller payload storage; the native client owns a 1MiB allocation. Feed is serialized/non-reentrant. All callback data is borrowed until callback return, including the message object, raw payload and text spans; copy before posting asynchronously. The core consumes the entire declared payload, saves at most 1MiB and discards excess before printer-id filtering and decode. Malformed magic/partial EOF/callback failure blocks the session. ANSI spans retain ACP bytes; this layer does not convert to original wide property objects.

Client Next and Request can run simultaneously on separate owned OVERLAPPED structures, buffers and events. Stop can signal them concurrently but is not a callback completion barrier. Lifecycle Open/Settle/Close must be coordinated with actors; no new call may race Close. Keep client memory, callbacks and DLL resident until Close succeeds. Unknown GetOverlappedResult observations retain the original request/buffer/handles. Settle observes or cancels that request and only permits safe release; it does not decode abandoned read bytes, revive the blocked channel or retry writes. Known partial write blocks without replay. Cleanup failures retain remaining ownership and do not automatically repeat CloseHandle/LocalFree calls.

Deliberate differences from the acquired implementation: request DWORD offset12 is zeroed instead of sending uninitialized stack bytes; request success means a confirmed full write instead of the original listener's unconditional false return; I/O is overlapped and cooperatively cancellable; read mode setup must succeed and requests FILE_WRITE_ATTRIBUTES; zero-progress read fails; strings/field searches are bounded; invalid serial numbers omit the numeric property, and decimal overflow is explicitly modulo32. Original stack leaks, invalid string reads and NULL writes are not reproduced. See `evidence/original-contract.json` and the repository report for primary static references.

Code is GPL-2.0-or-later; see source SPDX notices and GPL-2.0.txt. Rebuild evidence compares all four shipped PEs byte for byte from archive sources, without running them.
