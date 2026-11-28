# Partial TWAIN unit container compatibility

GPL-2.0-or-later source; see COPYING. This increment does not complete the HP
driver. Host tests require Python 3, C11 `cc` with address/undefined sanitizers,
and Pillow 12.0.0 for the existing independent image decoders.

```sh
python3 -B -m unittest -v test_twain_cap_units test_twain_brightness test_twain_bw test_capture_win32 test_twain_core test_twain_scan_settings test_twain_native test_twain_file test_twain_units test_twain_settings_reference test_twain_dib_reference test_twain_bmp_reference
```

All host tests use synthetic inputs and fake OS/device APIs. No original binary
is required. The tests never scan, read user documents or register a driver.

Unit GET/GETCURRENT/GETDEFAULT/RESET now share the original container policy:

- Explicit ENUMERATION4 and ONEVALUE5 override process-name routing.
- Otherwise, case-insensitive executable stem prefixes winword, excel,
  infopath, msaccess, mspub, outlook and powerpnt select ENUMERATION4;
  other names select ONEVALUE5. This is prefix matching, not exact matching.
- Enumeration elements are INT16; ONEVALUE is UINT16. GETDEFAULT retains the
  current unit and enumeration CurrentIndex, with DefaultIndex0. RESET stores
  inches0 before allocating its return container, including on allocation error.

Both Windows frontends query the current process module filename only when a
valid owner makes an unspecified unit read request. They do not query it for
explicit containers, foreign callers, invalid states or quarantined sources.
Failure/260-character truncation deterministically falls back to ONEVALUE;
bounded parsing avoids relying on the original uninitialized failure buffer.
Only the original default C-locale ASCII matching behavior is implemented.

Physical width/height RESET now returns their current FIX32 value in state4;
it does not change the unit. Original cached pixel dimensions after resolution
changes and other non-unit capability semantics still require more work.
The existing independent QUERYSUPPORT extension reflects RESET support.

Cross-build using explicit absolute LLVM tool paths and new output directories:

```sh
python3 tools/build_twain_win32.py --arch x86 --client --output /absolute/new-unbound-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
python3 tools/build_capture_win32.py --arch x86 --output /absolute/new-capture-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Repeat with x64 and fresh paths. macOS may need `--linker-library-path` for
lld dependencies. This builds four DS files and two EXEs without execution,
registration or installation. The EXE targets the same-directory unbound
m1136_twain_partial.ds and expects NODS on ENABLEDS. Do not substitute the
physical capture DS when running that diagnostic.

Default RGB150/NATIVE0, brightness processing and the existing six-unit layout
quirks remain. Full capabilities/defaults/states/errors, CRT locale variants,
DSM/UI, real Windows/scan images, complete SDK/install/legacy-platform behavior
and the entire driver remain unaccepted.
