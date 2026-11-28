# Portable image filter COM increment

This is source for the application-side COM/caching layer with injected
services. It is not an installable HPImgFlt.dll. The default Windows property,
memory-stream and RAW conversion services have not been implemented here.
No Windows PE or original vendor code has been executed.

Run the routing, cleanup and COM-to-processing-core fixtures on macOS/Linux:

```sh
python3 -m unittest -v test_image_filter_com
```

A C11 compiler is required. The four tests run 61 routing/fault scenarios under
optimization and ASan/UBSan, plus one integrated processor scenario in each
configuration. Every GDI+ symbol and WIA service in these tests is synthetic.
The integration scenario checks a known 78-byte BMP writer output, not decoding
or image adjustment by real GDI+.

`image_filter_com.h` defines the injected backend. `deallocate` returns zero
only when the allocation was freed; a failure must leave it valid. Successful
interface outputs carry one owned reference. Failed calls with nonnull outputs
have unresolved ownership and block the enclosing object without releasing the
unproven reference. A blocked processing job owns its own extra input/output
references. Services/context must outlive all objects and retained jobs.
Method calls/backend calls must be serialized. Only reference counters and
module accounting use atomics; this is not a full multithreaded COM apartment
implementation.

The known GUIDs, seven IWiaImageFilter slots, five application callback slots,
14 IStream slots, by-value RECT and 16/24-byte PROPVARIANT carrier compile for
Windows x86 and x64. The separate audit script creates COFF objects and checks
their machine types, absent undefined symbols and x64 unwind section. These
are object-only checks, not PE loading or execution. The older processing-core
DLL and ABI probe remain separate artifacts.

For deterministic COFF output use Clang's
`-mno-incremental-linker-compatible` as well as `-fno-ident`; otherwise the
object header contains the current compilation time. The audit also uses
`-ffreestanding -fno-builtin -fno-stack-protector -O2 -std=c11 -Wall -Wextra
-Werror` and, for x64, `-fasynchronous-unwind-tables`.

The optional project Pi validator runs as ordinary uid1000 on the explicitly
authorized project Pi. Its remote endpoint is fixed for this workspace; do not
use it as a generic deployment tool.

License: GPL-2.0-or-later; see GPL-2.0.txt.
