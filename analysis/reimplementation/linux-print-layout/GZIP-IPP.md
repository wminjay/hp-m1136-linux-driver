# IPP gzip PDF on the private CUPS instance

The private CUPS instance advertises `gzip` in `compression-supported`.
CUPS accepts a PDF encoded with gzip when the IPP operation supplies
`document-format=application/pdf` and `compression=gzip`, then runs
`gziptoany` from the scheduler's `ServerBin/filter` before the PDF filters.
The lab67 private filter directory omitted this program. Debian Bookworm
provides it in `cups-core-drivers`, a dependency of the driver's existing
`cups` dependency.

The Debian builder now provides the private, root-owned 0555
`filter/gziptoany` wrapper that executes the distro filter. The scheduler
continues to do the decompression in its normal filter chain.

## Reproduction

```sh
sh analysis/reimplementation/linux-print-layout/replay_gzip_ipp.sh
```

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
transport with a file backend.
