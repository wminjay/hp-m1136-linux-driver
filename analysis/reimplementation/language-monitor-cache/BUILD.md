# Provisional native status-cache backend

This package extends the existing reader/queue monitor with a per-port cache owner and all three recovered formats. There are 47 temporary M1136LM exports and no original InitializeMonitorEx/InitializePrintMonitor factories. It is not an installable replacement driver. No Windows PE or vendor DLL has been executed.

Build either architecture from the source root with absolute LLVM tool paths and a new absolute output directory:

```sh
python3 tools/build_language_monitor_cache_win32.py --arch x64 --output /absolute/new-directory --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Use x86 for 32 bit. macOS may need --linker-library-path. Product DLL imports 37 KERNEL32 APIs and MSVCRT.strtod/rand, resolving spooler functions from loaded system modules. It has no OpenSSL or vendor dependency. The CPU-only Windows client exercises existing temporary interfaces and the cache cipher; it does not initialize real cache storage or contact a printer.

Run portable checks (OpenSSL's independent low-level Blowfish API must be available for the mathematical oracles):

```sh
python3 -m unittest -v test_language_monitor_cache test_language_monitor_workers test_language_monitor_reply test_language_monitor_system test_language_monitor_end test_language_monitor_stream test_language_monitor
```

The new module runs 60 named synthetic-file scenarios and 1,458 independent byte vectors in optimized and ASan/UBSan configurations. Separate tests compare 99 expanded keys, 6,336 blocks and 666 format/alias cases to the system OpenSSL implementation. Reproduce ThreadSanitizer with:

```sh
python3 -c "import unittest; from test_language_monitor_cache import Native; Native.test_thread=lambda self:self.scenarios(['-O1','-g','-fsanitize=thread']); result=unittest.TextTestRunner().run(unittest.TestSuite([Native('test_thread')])); raise SystemExit(not result.wasSuccessful())"
```

Use fresh zeroed caller-owned objects for CacheInit and WorkerInit.

CacheMode preserves UTEnc: a successful zero value selects 3; 1/2/3 select themselves; invalid values disable; query failure uses the explicit fallback. CacheInit queries through an owned printer handle with access 8. Disabled or non-Unicode state does not store reports. For enabled Unicode state, it obtains the current architecture's printer-driver directory, appends the original OS-major-dependent \2\UT\ or \3\UT\ suffix, and uses the filtered first port name and .ini/.v2/.v3 extension. The original case-sensitive LPT alias and character filter are retained. Empty or overlong resulting names/paths are rejected. os_major=0 uses GetVersionExA with the original structure-size fallback. This is not XP/Win9x runtime acceptance.

CacheKey/Block/Size/Encode/Decode expose the independent compatibility core. Version 2 has a little-endian plaintext byte-count header and 8-byte blocks; version 3 is plaintext. Version 1 retains 2,048-byte chunks, 4,096-byte workspace, physical 16-byte stride with word offsets 0 and 8, and logical 8-byte counts. It is intentionally not replaced with ordinary contiguous ECB. The original out-of-bounds empty-tail scan is bounded, and version-2 uninitialized heap padding is zeroed. No deterministic equality claim is made for original uninitialized bytes. File decoders honor the stored length and do not need the old padding contents. The mathematical constants match both acquired architectures.

CacheInit accepts an optional UTF16 key. Mode 1 uses the low byte of the first 99 code units, as recovered. Mode 2 converts through the system ANSI code page with a 99-byte bound; no key means the original public default. Mode 3 ignores keys. Codec workspace belongs to the caller and must be serialized; exact input/output alias is supported, partial overlap is rejected. Malformed version-2 lengths and arithmetic overflows are rejected. Default per-buffer/file budget is 16 MiB, configurable in DWORD range.

CacheStore serializes through its own critical section and acquires an exclusive delete-on-close lock file for that port. It reads/decrypts an existing target, stages plaintext in the same directory, calls the actual Windows profile API for each parsed property, flushes/readbacks that stage, encodes and flushes a separate publication stage. An existing target uses ReplaceFileW with a unique old-data backup and no ignore-ACL flags; a new target uses MoveFileExW without replacement or cross-volume copy. ReplaceFile can move names on failure: retain all paths, handles, buffers and backup rather than assuming rollback. Old-format variants are pruned only after successful publication. This changes the original delete-before-rewrite failure ordering to preserve prior data. No crash-durability or Windows filesystem claim is inferred from synthetic tests.

Store returns positive after a confirmed publication and cleanup, zero on ordinary failure/disabled state, and negative when blocked/uncertain. Confirmed short reads/writes abort the staged update without looping. Failed flush/replacement/owned close/free/delete blocks reuse and retains evidence/resources. Do not retry a partially committed report. Profile conversion or parse failures leave the target alone; original ignored/partial profile-write behavior is not reproduced. Unicode/ACP, actual profile merging, ACLs, filesystem replacement and cross-process behavior still need Windows validation.

CacheWorkerInit wraps the configuration's effects, supplying the native store_report and forwarding other hooks without inventing success defaults. Keep both objects resident. CacheClose refuses a retained worker reference. First complete WorkerClose (all reader/queue threads and references confirmed closed), then call CacheReleaseWorker while that worker object is still alive, and finally CacheClose. The original worker lifecycle/queue contracts remain required. No worker or upper factory may close the lower port or unload callback code prematurely.

The original factory/StartDoc accounting, native IPC/status-server and upper buffer/shared owners, real Windows spooler/installation, UI/SDK and hardware acceptance remain open. These tests use real pthreads and synthetic Win32/file/profile APIs only; no root, USB, services, real queue changes, printing or private images.

GPL-2.0-or-later; see GPL-2.0.txt and source SPDX headers.
