# CUPS expanded copy boundary

In isolated Bookworm, a 17-page PDF submitted for two copies through IPP reached the old raster filter but stopped with “CUPS raster page or copy count out of range.” Both collation modes entered `processing-stopped` and emitted zero ZJS bytes. The old shared 32-page limit applied after CUPS expanded the copies. The revised CUPS raster filter accepts the expanded stream within the existing ZJS byte budget. This test covers software output only.

| IPP job | Original filter | Revised filter | Complete ZJS SHA-256 |
| --- | --- | --- | --- |
| 17 input pages, one copy | 17 pages | 17 pages | `15f7b8b189d1d957eeccfb371abd5cb445e64f77acc4c68353cf235aeb130319` |
| 16 input pages, two collated copies | 32 pages | 32 pages | `37665ff4893f9cb208fded5160e88a3751806187435004b8687f9796077a38ba` |
| 17 input pages, two collated copies | Stopped, zero bytes | 34 pages, 13,571 bytes | `1d41b3cc78d502d86d2e7185cd58170099b55b8072dcd2cc6b6e940c170b6225` |
| 17 input pages, two uncollated copies | Stopped, zero bytes | 34 pages, 13,571 bytes | `9a020a1a08d771e5c710d21cb9da33d42754f78c2fe5cdff8e27c3d8f28178f6` |

Every source page has a distinct asymmetric mark position. The verifier captures the 600 dpi CUPS raster and the file backend's complete ZJS. JBIG-KIT 2.2 decodes each impression to the exact corresponding raster bytes. The revised jobs match independent ordering from the one-copy control, both in decoded pixels and in complete ZJS bytes. Collated output contains two complete sets in sequence. Uncollated output duplicates each input page before advancing.

Run from the repository root with the existing Lima `default` VM and the preloaded Bookworm test image.

```sh
python3 -B analysis/reimplementation/linux-print-copies-boundary/replay.py --baseline
python3 -B analysis/reimplementation/linux-print-copies-boundary/replay.py
```

The baseline pins `ba64954fd2ebf13c364f3a2e5591fa1806571f40`. The tested revised filter is `1da678b` with source SHA-256 `6e49e9d86a6811622f91c86143b67299e98547b8f4b4b654de5a5cb3536c920d`. The runner prints the complete native source and image hashes and uses a throwaway scheduler with a private file backend, no external network and no device mounts. The ARM64 image was `sha256:5986ac69875d25aaaca3590f2f079296df79712a965bf6dfb22eaf146c1b7bf4`, with CUPS `2.4.2-3+deb12u10`, cups-filters `1.28.17-3+deb12u2`, Ghostscript `10.0.0~dfsg-11+deb12u9` and QPDF `11.3.0`. [Baseline replay](../../../toolchain/windows-driver-lab/local-ipp-layout.20261130/copy-boundary-baseline.txt) · [Revised replay](../../../toolchain/windows-driver-lab/local-ipp-layout.20261130/copy-boundary-candidate.txt)
