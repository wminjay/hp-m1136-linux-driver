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

Direct CUPS raster controls agreed on ARM64 and with the lab64 package filter on Pi ARMv6. The 32-page control produced 11,243 bytes with SHA-256 `374b9f1211df5bf490089e15c56eca676e2413ad792e96555c1a1db7ded48ee7` in both filter versions. The 34-page control produced 11,939 bytes with SHA-256 `3728d0a5c4c5ed4b694df594df26c6a68ad51fe9e03a18a38010d126fadcb52e` from both file and stdin. Truncation in the final raster row and a synthetic job exceeding the 16 MiB ZJS budget each failed with zero output. The separate IPP page-range and N-up replay passed all 18 jobs and 52 output pages at the revised filter revision. The local print suite passed 83 tests. Two legacy reference test classes were excluded because the pinned reference files were unavailable. [ARM64 raster controls](../../../toolchain/windows-driver-lab/pi-lab64-cups-copies.zCAECw/arm64-budget-test.txt) · [Pi packaged raster controls](../../../toolchain/windows-driver-lab/pi-lab64-cups-copies.zCAECw/pi-packaged-budget.txt) · [Page ranges and N-up replay](../../../toolchain/windows-driver-lab/pi-lab64-cups-copies.zCAECw/arm64-nup-ranges.txt) · [Local print tests](../../../toolchain/windows-driver-lab/pi-lab64-cups-copies.zCAECw/host-print-tests.txt)

## Low-coverage physical witness

A deterministic A/B two-page PDF makes each delivered sheet identifiable without exposing an original document. The [physical procedure](PHYSICAL.md) specifies one job at a time, chronological sheet order, orientation marks, and when to stop rather than resubmit. This is separate from the 34-page boundary test; the latter is not needed on paper to distinguish the two collation modes.

A separate Pi ARMv6 run used Bookworm CUPS and the extracted lab80 filters and backend in a private network and device namespace. Three ordinary IPP `Print-Job` requests settled as completed: single copy `AB` (995 bytes), collated two copies `ABAB` (1,883 bytes), and uncollated two copies `AABB` (1,883 bytes). Each attempted exactly one **simulated** USB transfer. A separately built JBIG-KIT decoder matched all ten outgoing page bitmaps byte-for-byte with the corresponding scheduler raster and the single-copy controls. The original production lease, service states, and installed package versions were identical before and after. No physical sheet was printed. [Pi log and digests](../../../toolchain/windows-driver-lab/local-lab80-copy-witness/final/pi-witness.log) · [generated witness PDF](../../../toolchain/windows-driver-lab/local-lab80-copy-witness/m1136-a4-copy-witness.pdf)

## Packaged Pi replay

The packaged replay uses the extracted PPD and the exact `rastertom1136` and `pdftopdf` executable bytes from the lab64 Debian package. Set `M1136_LAYOUT_PACKAGE_ROOT` to the extracted tree when running the layout harness in an isolated scheduler as root. The harness copies the executable bytes into its temporary filter tree so `cupsd` can enforce root ownership. The Pi systemd unit uses a private network and device namespace, private `/tmp` and `/run/cups`, and hides sysfs USB and the system D-Bus socket. The only backend captures to a file. [Isolation receipt](../../../toolchain/windows-driver-lab/pi-lab64-cups-copies.zCAECw/pi-ipp-copies-isolation.txt)

On Pi ARMv6 with CUPS `2.4.2-3+deb12u9`, cups-filters `1.28.17-3+deb12u2` and Ghostscript `10.0.0~dfsg-11+deb12u8`, all four real loopback IPP jobs completed. The 17, 32, 34 and 34 output pages each passed independent JBIG pixel and ordering checks. All four complete ZJS digests and lengths matched the ARM64 results above. USB transport and physical output are outside this replay. [Pi replay](../../../toolchain/windows-driver-lab/pi-lab64-cups-copies.zCAECw/pi-ipp-copies.txt) · [Cross-platform comparison](../../../toolchain/windows-driver-lab/pi-lab64-cups-copies.zCAECw/pi-ipp-copies-arm64-comparison.txt)
