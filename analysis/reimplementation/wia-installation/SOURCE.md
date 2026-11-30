# Rebuild the independent Windows WIA candidate

The source ZIP contains the WIA 2 minidriver, USB acquisition code, image filter, INF and the matching Windows probes for x86 and x64. It also includes the resource script and build tools used to create the package.

Use Python with `pefile`, Clang with Windows MSVC target support, `llvm-dlltool`, `llvm-rc` and `lld-link`. Set the four tool variables to absolute paths, then run the following commands from the extracted source root.

```sh
for arch in x86 x64; do
  python3 tools/build_wia_com_win32.py --arch "$arch" --output "wia-$arch" \
    --clang "$CLANG" --dlltool "$DLLTOOL" --linker "$LINKER" --resource-compiler "$RESOURCE_COMPILER"
  python3 tools/build_image_filter_com_win32.py --arch "$arch" --output "filter-$arch" \
    --clang "$CLANG" --dlltool "$DLLTOOL" --linker "$LINKER"
done
python3 tools/package_wia_scanner.py --x86-build wia-x86 --x64-build wia-x64 \
  --x86-filter-build filter-x86 --x64-filter-build filter-x64 \
  --include-source --output scanner-package
```

Use the same build tool versions for a byte-for-byte comparison. The WIA candidate is under `scanner-package/candidate`. Compare its `PACKAGE.json` with the digest in `SOURCE-MANIFEST.json`. This manifest also lists every source path and SHA-256 digest. The Windows installation workflow is described in `driver_reimplementation/WINDOWS-SCANNER.md`, and the GPL version 2 text is in `driver_reimplementation/licenses/JBIG-GPL-2.0.txt`.
