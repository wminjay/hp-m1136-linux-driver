# Partial default image filter COM module

This is an independently written implementation of the acquired HPImgFlt COM
component, with its original CLSID and four export names/ordinals. The DLL is
deliberately named `m1136_image_filter_partial.dll`. It is not an installer or a
complete driver package. No Windows PE or real GDI+ image has been executed in
this validation. Do not replace a system driver with this unvalidated artifact.

The default adapter uses system IWiaItem2/IWiaPropertyStorage, OLE memory
streams, BSTR/PROPVARIANT cleanup, GDI+ and the system MSVCRT math functions.
No HP DLL or MSVCR90 is imported. Registration/unregistration exports return
S_OK without changing registration, matching the acquired component. Device
INF installation and signing are separate work.

On macOS/Linux, with Python 3 and a C11 compiler:

```sh
python3 -m unittest -v test_image_filter_default test_image_filter_com
```

These nine tests exercise synthetic Windows/GDI/WIA APIs. They do not contact
a device. Both optimized and ASan/UBSan builds run 50 default service scenarios,
61 prior COM routes and one prior processor integration. Header tests compare
both numeric modes against integer/float oracles, including overflow. The
larger existing project also runs its previous processing-core regression.

To cross-build, supply absolute LLVM tool paths and a fresh output directory:

```sh
python3 tools/build_image_filter_com_win32.py --arch x64 --output /absolute/new/output \
  --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Use `--arch x86` for the 32-bit build. If the linker requires private shared
libraries on macOS, pass their colon-separated directories with
`--linker-library-path`. The archive contains every project source input to
both DLL/probe builds. `build_image_filter_win32.py` supplies the existing GDI+
import list; the new builder adds OLE32 and OLEAUT32.

On an isolated compatible Windows machine, a future ABI-only check is to put
the matching DLL beside `test-image-filter-com.exe` and run the EXE. It checks
class factory creation, interface identity, by-value RECT, null-argument paths,
reference accounting and no-op registration. It does not initialize WIA, read
properties, create images, access hardware or prove GDI+ effects. This EXE has
only been cross-built and statically checked here.

RAW conversion preserves the acquired RGB24-only restrictions and header
quirks: BMP bfSize14, RAW tight BytesPerLine, DataType6 with unchanged BGR
payload, and biSizeImage in PhotometricInterp and RawDataSize. RAW stride and
data-offset fields are ignored; remaining bytes are copied until EOF. These
are compatibility choices, not claims that the headers are ideal WIA output.
The x86 DPI conversion uses the exact promoted float constant and extended
precision result; x64 rounds intermediate results to single precision.

Additional checks reject invalid dimensions/types, arithmetic overflow and
output-budget excess. Processing has a 64 MiB stream budget, not a hard process
RSS limit; GDI+ can allocate internally before output dimensions are checked.
Method/backend calls remain serialized/non-reentrant. Unresolved owned outputs
and cleanup failures keep objects and their module resident; do not retry or
discard a blocked job. Failed writes report confirmed bytes and are not replayed.
RAW previews finish input conversion before requesting an application output
stream. Invalid RAW input therefore cannot trigger that output callback.

License: GPL-2.0-or-later; see GPL-2.0.txt.
