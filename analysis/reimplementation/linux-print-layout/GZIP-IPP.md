# IPP gzip PDF on the private CUPS instance

The private CUPS instance advertises `gzip` in `compression-supported`.
CUPS accepts a PDF encoded with gzip when the IPP operation supplies
`document-format=application/pdf` and `compression=gzip`, then runs
`gziptoany` from the scheduler's `ServerBin/filter` before the PDF filters.
The lab67 private filter directory omitted this program. Debian Bookworm
provides it in `cups-core-drivers`, a dependency of the driver's existing
`cups` dependency.

Lab68 and lab69 provide a private, root-owned 0555 `filter/gziptoany`
wrapper that executes the distro filter. The newer private implementation
validates all gzip members before publishing decoded bytes.

## Reproduction

```sh
sh analysis/reimplementation/linux-print-layout/replay_gzip_ipp.sh
```

The replay sends the original gzip bytes over loopback HTTP inside the IPP
request. A precompressed `ipptool FILE` can reach CUPS as plain bytes because
ipptool opens its fixture through the CUPS file API, which decodes gzip.
[OpenPrinting ipptool source](https://github.com/OpenPrinting/cups/blob/v2.4.2/tools/ipptool.c#L1291-L1305)

The replay uses the cached Lima/nerdctl
`m1136-ipp-layout-native-env:local` ARM64 Bookworm image
(`sha256:5986ac69875d25aaaca3590f2f079296df79712a965bf6dfb22eaf146c1b7bf4`),
with CUPS `2.4.2-3+deb12u10`, cups-filters `1.28.17-3+deb12u2`,
QPDF 11.3.0 and Ghostscript `10.0.0~dfsg-11+deb12u9`. It builds
and extracts a scratch Debian archive from the current corresponding source,
using the build function on ARM64 for the CUPS replay. The release CLI remains
restricted to native armhf. The replay uses the extracted PDF filter, raster
filter and PPD, a loopback scheduler with private paths, and a file backend.
The container has no external network or USB nodes.

| PDF submission | Private helper absent | Packaged helper present |
| --- | --- | --- |
| Uncompressed `Print-Job` | Completed, 503 ZJS bytes | Control |
| Gzip `Print-Job` | `processing-stopped`, zero ZJS bytes | Completed, 503 ZJS bytes |
| Gzip `Create-Job` and one `Send-Document` | `processing-stopped`, zero ZJS bytes | Completed, 503 ZJS bytes |

The failure log says `Unable to start filter "gziptoany"`. For both
successful gzip jobs, the scheduler launched the restored private wrapper and
the complete ZJS stream matched the uncompressed control byte for byte
(`eea4bc63cdad5cce305dcda13b418eb129357b1ca7c9338e767d5de3aa512d82`,
SHA-256). The independently decoded JBIG page also matched the captured
CUPS raster and the control page. This replay qualifies valid gzip PDF
filter-chain selection with a file backend.

## Gzip member boundaries

A direct comparison on Bookworm `cups-core-drivers` 2.4.2-3+deb12u10
showed that the system `gziptoany` returns success and copies only the
first gzip member. GNU `gzip -t` accepts the one-member and two-member
controls and returns a nonzero status for a truncated later header, a
truncated later trailer, and trailing non-member bytes.
[Direct filter comparison](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/arm64-gzip-integrity-controls.txt)

The extracted lab69 package reproduced the behavior through real
loopback IPP by sending the original gzip bytes in raw HTTP requests. In both Print-Job and Send-Document, a valid PDF split
across two gzip members stopped with zero ZJS bytes. With the full
PDF in the first member, a truncated later header, a truncated later
trailer, or trailing non-member bytes each produced the same 503-byte
ZJS stream as the single-member control. These results establish that
success from the system filter cannot attest completion of the
compressed input. [Raw IPP comparison](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/arm64-gzip-wire-stock.txt)

A scratch replacement used GNU gzip and spooled decoded bytes until
the helper exited successfully. The valid two-member PDF matched the
single-member control, and all six malformed requests stopped before
producing ZJS. This prototype covered nonempty output through the file
backend. The packaged lab69 still forwards to the system filter.
[Prototype raw IPP replay](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/arm64-gzip-wire-strict.txt)

## Private backend replay

```sh
sh analysis/reimplementation/linux-print-layout/replay.sh --gzip-wire
sh analysis/reimplementation/linux-print-layout/replay.sh --multi-document-empty
sh analysis/reimplementation/linux-print-layout/replay.sh --single-document-partial
```

The wire test uses the actual private backend and fake USB. Both Print-Job
and Send-Document submit a one-member PDF control and a two-member PDF split
inside its header. Each produces one transfer with the exact raster and ZJS
of the plain control. The malformed cases start with a full printable PDF
as the first member, followed by a truncated header, truncated trailer,
incorrect CRC, or trailing bytes. In both submission paths they fail before
the backend opens USB. [ARM64 raw wire receipt](../../../toolchain/windows-driver-lab/local-gzip-wire.20261130/gzip-wire-cf70e8e.txt)

## Verified empty selections in compressed PDF jobs

Without a PDF-side consumer for the gzip completion record, the first
compressed empty document canceled the job even though its uncompressed
sibling could print. The private PDF filter now accepts the `M13G` header
only on its private document pipe. It verifies the scheduler's render token
and stages exactly the declared decoded byte count through EOF. The header
is not passed to QPDF or the system filter. The same strict QPDF checks used
for regular files apply to verified gzip input, including the system filter
confirmation for 1-up. An ordinary input pipe still cannot attest an empty
selection from EOF alone. This uses two temporary disk spools, not an
in-memory copy or a new public IPP document format.

The ARM64 Bookworm replay passed 30 real IPP jobs with simulated USB. It
checked both 1-up and 2-up, compressed empty documents before and after
printable documents, exact pixels for selected pages from compressed PDFs,
and zero USB attempts when every document was empty or any document had
corrupt gzip or a malformed PDF. Direct filter controls also rejected a
truncated header, a wrong token and short or extra decoded bodies before
emitting anything. The gzip wire, mixed-format, multi-document, N-up
and unframed pipe replays passed their existing checks; the ordinary layout
replay still reports Bookworm's known PDF auto-rotation differences. The
renderer test confirmed gzip-encoded direct CUPS Raster parity and zero
writes after late Ghostscript failure. These are isolated checks, not
physical printing. The Pi ARMv6 replay used the filters from the extracted lab70
archive with a private loopback network and no USB devices. Its 30 IPP
outcomes and both direct header controls matched the ARM64 run.

Pi also reproduced all 13 raw wire jobs. The four good compressed
submissions matched the plain 503-byte control exactly, and the eight
malformed submissions had zero USB attempts. The initial Pi wire replay
stopped on its plain control because the test did not strip the render
receipt when it loaded the packaged wrapper rather than a staged source
script. After the test checked the scheduler's active filter link, the same
package passed. [Initial harness failure](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/pi-wire-harness-failure.log) ·
[Pi raw wire receipt](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/pi-wire.log) ·
[Cross-architecture wire results](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/cross-arch-wire.txt)

[Empty selection](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/multi-document-empty.txt) ·
[Pi packaged replay](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/pi-empty.log) ·
[Cross-architecture outcomes](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/cross-arch-empty.txt) ·
[Raw wire](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/gzip-wire.txt) ·
[Renderer failure](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/single-document-partial.txt) ·
[Unframed PDF pipe](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/unframed-pipe-layout.txt)

## Gzip spool limits after lab70

The private helper limits each gzip document to 129 MiB of compressed
input, 128 MiB of decoded data, and 4,096 members (including empty members).
The limits are cumulative across members and inclusive. Temporary output
is written in 64 KiB blocks; decoded data is published only after the
input ends and all members pass. These are per-document limits for the
private gzip filter, not filesystem quotas, limits on the scheduler's
initial upload, or changes to the existing 16 MiB ZJS job limit. The PDF
filter may separately spool the verified decoded document.

ARM64 Bookworm and the extracted lab71 package on Pi ARMv6 matched on
all 15 raw IPP jobs. They sent a complete printable PDF followed by an
otherwise-valid member exceeding the decoded byte budget, and a PDF
followed by too many empty members. Both were canceled before a USB
attempt. All 32 page-selection jobs and both direct header controls also
matched across architectures. Multi-document submissions with a good
first document and an over-limit second document canceled before USB for
both 1-up and 2-up.
Ten direct tests passed on ARM64 and Pi ARMv6. They cover exact-limit
acceptance, rejection one unit past each limit, short writes, an actual
OS-imposed spool-file write failure and no receipt on budget rejection.
[ARMv6 direct tests](../../../toolchain/windows-driver-lab/local-gzip-budget/pi-unit.txt) ·
[ARM64 raw IPP](../../../toolchain/windows-driver-lab/local-gzip-budget/gzip-wire.txt) ·
[Pi raw IPP](../../../toolchain/windows-driver-lab/local-gzip-budget/pi-wire.log) ·
[Cross-architecture wire comparison](../../../toolchain/windows-driver-lab/local-gzip-budget/cross-arch-wire.txt) ·
[ARM64 multi-document replay](../../../toolchain/windows-driver-lab/local-gzip-budget/multi-document-empty.txt) ·
[Pi multi-document replay](../../../toolchain/windows-driver-lab/local-gzip-budget/pi-empty.log) ·
[Cross-architecture page selections](../../../toolchain/windows-driver-lab/local-gzip-budget/cross-arch-empty.txt)

## PNG, plain text and explicit raw ZJS

```sh
sh analysis/reimplementation/linux-print-layout/replay.sh --gzip-formats
```

The lab submits the original compressed bytes over loopback IPP, not through
`ipptool`'s file reader. For each of PNG, plain text and explicit raw ZJS,
both `Print-Job` and `Send-Document` exercise a single gzip member, two
members split after the first three input bytes, and a valid first member
followed by a truncated trailer. PNG and text controls compare against exact
rendered ZJS, while the raw control compares the backend write against the
original ZJS bytes. Raw fixtures use one document and one copy, the supported
passthrough contract. A mixed PNG/text job compares decoded page order and
complete ZJS with an uncompressed control; corrupting either compressed
member stream rejects the whole job before USB.

A historical control at `00219be` used Bookworm's system gzip filter.
It printed the single-member PNG but canceled the PNG split into two valid
members. The same two-member input passes with the private helper.
[System helper baseline](../../../toolchain/windows-driver-lab/local-gzip-formats/stock-gzip-baseline.txt)

The isolated ARM64 Bookworm replay and the extracted lab73 package on Pi
ARMv6 matched on 25 jobs: four plain controls, 13 successful compressed jobs
byte-identical to their controls, and eight failures without a simulated USB
attempt or persistent attempt record. The fixture uses the production
backend with a modeled USB transport; the result is not a physical print
or a new supported document format.
[ARM64 results](../../../toolchain/windows-driver-lab/local-gzip-formats/arm64.txt) ·
[Pi packaged results](../../../toolchain/windows-driver-lab/local-gzip-formats/pi-formats.log) ·
[Cross-architecture comparison](../../../toolchain/windows-driver-lab/local-gzip-formats/cross-arch.txt)
