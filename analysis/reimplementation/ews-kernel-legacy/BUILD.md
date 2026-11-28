# EWS kernel target builds (unvalidated)

These are source and build preparations. No candidate has been signed,
installed, loaded or used for a USB transfer. Each target produces a separate
`.sys` and an INF with the matching architecture, OS minimum and KMDF version.
The M1136 installation ID remains `USB\VID_03F0&PID_042A&MI_01`.

| OS minimum | Architecture | WDK inputs | KMDF binding |
|---|---|---|---|
| Windows 7 | x86 / x64 | 19041.5738, win7 import libraries | 1.9.7600 / 396 functions |
| Windows 10 | x86 / x64 | 19041.5738 | 1.15.0 / 444 functions |
| Windows 10 | x64 | 26100.6584 | 1.15.0 / 444 functions |

The default current-kit Windows 10 x64 output matches the previous candidate
byte for byte. Different WDK stubs can produce different output even when both
bind KMDF 1.15. The acquired HP binaries bind 1.5.6000 / 387 functions; that is
not the same as the acquired INF's 1.9 installer requirement.

## Inputs

[Microsoft's supported WDK list](https://learn.microsoft.com/en-us/windows-hardware/drivers/other-wdk-downloads)
provides WDK 19041.5738 for older-system development. Its official bootstrap
is at `https://download.microsoft.com/download/1b122713-4a55-4a95-8848-279de832a4c9/wdk/wdksetup.exe`.
It was extracted as data, never run. Three header/library MSI packages and
their sixteen CAB payloads were downloaded from the same official base URL.
All lengths and SHA1 values match the embedded Burn manifest. Extracted files
were checked against MSI lengths and available MsiFileHash MD5 records; SHA256
receipts are retained as well. These checks do not assert independent
Authenticode certificate-chain validation.

The matching SDK header input is the official NuGet package
`Microsoft.Windows.SDK.CPP` 10.0.19041.5. Extract `c/Include/10.0.19041.0/shared`
and `ucrt`. Its SHA256 is
`35074cafacc99a47e87c25641f98e0952576487fe29607103f83d61540ad0523`.
The WDK extracted layout is `c/Include/10.0.19041.0/km`,
`c/Include/wdf/kmdf/{1.9,1.15}`, `c/Lib/wdf/kmdf/{x86,x64}/{1.9,1.15}`,
`c/Lib/10.0.19041.0/km/{x86,x64}` and `c/Lib/win7/km/{x86,x64}`.

The source archive does not redistribute Microsoft's installers, headers,
libraries or OS media. Obtain them separately under their licenses. Clang
20.1.2 and lld-link 23.1.6 were used on the development Mac; no Windows code
was executed during cross compilation.

## Command

From the extracted source root, using actual absolute tool/input paths and a
new output directory:

```sh
python3 tools/build_ews_kernel.py \
  --arch x86 --minimum-windows 7 --kit-version 10.0.19041.0 \
  --wdk /absolute/path/to/wdk-19041.5738 \
  --sdk /absolute/path/to/sdk-cpp-10.0.19041.5 \
  --clang /absolute/path/to/clang \
  --linker /absolute/path/to/lld-link \
  --output /absolute/path/to/new-output
```

Use `--arch x64` or `--minimum-windows 10` for the other old-kit targets.
For the current-kit regression, use the 26100 package roots and omit these
three options. If a dynamically linked lld-link requires a library search
path, supply `--linker-library-path`; it applies only to the linker child.

The manifest records compiled header dependencies, source/INF/tool inputs,
library hashes and compile/analyze/link returns. Structural inspection uses
Python with `pefile` and `capstone`:

```sh
python3 analysis/reimplementation/ews-kernel-legacy/audit_kernel.py /absolute/path/to/output
```

This checks PE architecture/minimums/checksum, imports, KMDF table and entry,
cookie, x86 stdcall names and observed return cleanup, x64 unwind coverage,
and INF target metadata. x86 has NO_SEH and no exception-handler table; it is
not evidence of a tested exception-recovery mechanism.

Windows 7 uses its older executable nonpaged pool. Windows 10 uses NX pool;
see [Microsoft's pool-type contract](https://learn.microsoft.com/en-us/windows-hardware/drivers/kernel/nx-and-execute-pool-types).
The old-kit clang x64 path implements the header's IRQL read with the same
kernel `mov cr8` instruction. Neither target change establishes runtime safety.
XP/Vista, actual Windows loading/Verifier/PnP/power/cancel/USB behavior,
catalog/signature and installer acceptance remain open.
