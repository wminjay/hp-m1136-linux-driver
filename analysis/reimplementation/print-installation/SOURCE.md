# Rebuild the independent Windows print candidate

This archive contains the source and build scripts for the M1136 print device DLL, queue configuration DLL, RAW/IMF processor, language monitor, status application, INF and device description. The contents include separate x86 and x64 build support.

Use Python with `pefile`, a Clang compiler that supports Windows MSVC targets, `llvm-dlltool` and `lld-link`. From the extracted source root, build into a new directory.

```sh
python3 tools/build_print_package_win32.py \
  --output ./print-build \
  --clang /path/to/clang \
  --dlltool /path/to/llvm-dlltool \
  --linker /path/to/lld-link
```

The build writes the unsigned candidate under `print-build/driver` and records each member's hash, architecture and PE imports and exports in `print-build/manifest.json`. Compare this manifest and the driver files with the corresponding unsigned candidate before signing. Use the same compiler and linker versions for a byte-for-byte comparison.

`SOURCE-MANIFEST.json` lists the source archive's paths and SHA-256 digests. Read the license notices in the source files and the GPL version 2 text in `driver_reimplementation/licenses/JBIG-GPL-2.0.txt`. The driver uses Windows system libraries at runtime.

To regenerate the source ZIP from the extracted tree, run `python3 -m tools.package_print_source --output ./m1136-print-source.zip`.
