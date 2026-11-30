# ARMv6 candidate source and attribution inventory

This inventory covers the staged lab55, lab55+fullplaten, and lineart9 artifacts for the configured Pi. The two driver packages are alternative builds of `m1136-independent`. The AirSane companion in this bundle is lineart9. The inventory records the files and notices present in these exact artifacts. Generic and public release eligibility remains open.

| Artifact | SHA-256 |
| --- | --- |
| `m1136-independent_0.1.0~lab55_armhf.deb` | `870e85ce4964ce1bd49cab26a167db99549690d526409befe70ed95003b0ebb5` |
| `m1136-independent_0.1.0~lab55_source.tar.gz` | `283005c3a63470c3a3cc897e1f0775b56e4dcb4eec7384011390ff540ac6d4c3` |
| `m1136-independent_0.1.0~lab55+fullplaten_armhf.deb` | `4e91afea17b4c63095a0ea6ef7c58d6887ca11ba0a5cfc7789259ccff21b9bec` |
| `m1136-independent_0.1.0~lab55+fullplaten_source.tar.gz` | `6965e071df48e915fafe478f519e0489a3e714aa141a7895b45ffb7526cd20b8` |
| `m1136-independent-airsane-lineart_0.4.16+lineart9_armhf.deb` | `d938b7033fa2a1adfc16787195a11b32df725a682b9e3b015976556893aca02a` |
| `tone-source.tar.gz`, staged AirSane patch and builder set | `02394869caeac8ae9469a37484cf572f9bc26b689a953bf731426239953aa90a` |

Both driver packages contain 84 regular payload files, including six ARM hard-float ELF files. The SANE shared library is the only differing file in the two payloads. Each corresponding source archive contains the same 70 regular files beneath its versioned root, with all contents byte-identical between the two archives. The build epoch is `1796047628`. The full-platen build uses `--full-platen-600-rgb-candidate`. All three binary packages passed in-memory verification of their `md5sums` against the exact regular-file payload. [Driver source and build](REPORT.md#lab55-的-pdf-源页选择), [full-platen source and build](../linux-full-platen-600/REPORT.md#lab55-的整平板安装候选), [AirSane ARM source and build](../linux-airsane-service/TONE.md#pi-armv6-安装包与网络后端).

## Independent driver notices

Both driver packages install the same GNU GPL v2 text as `driver_reimplementation/licenses/JBIG-GPL-2.0.txt` in the source archives. Its SHA-256 is `91df39d1816bfb17a4dda2d3d2c83b1f6f2d38d53e53e41e8f97ad5ac46a0cad`. The JBIG C and Python sources identify Markus Kuhn's JBIG-KIT 2.2 as the source of adapted algorithm code and identify their modifications. The supplied build document directs the reader to source headers and identifies the bundled GNU GPL text as accompanying the JBIG code. The matrix describes the implementation as independent of the HP runtime and separately tracks provenance and Linux dependency licensing. [Native JBIG attribution](../../../driver_reimplementation/native/print_job.c), [Python JBIG attribution](../../../driver_reimplementation/print_jbig.py), [JBIG license text](../../../driver_reimplementation/licenses/JBIG-GPL-2.0.txt), [build instructions](BUILD.md), [reimplementation matrix](../../full-driver/REIMPLEMENTATION-MATRIX.md).

The 61 files with `.py`, `.c`, `.cc`, `.h`, or `.sh` extensions in each driver source archive include 39 standard `GPL-2.0-or-later` SPDX tags and three tags followed by a period in `print_jbig_internal.h`, `print_job_tables.h`, and `scan_contrast.h`. The remaining 19 files lack an SPDX identifier and an individual license notice in the audited copies.

```text
device_protocol.py
driver_reimplementation/__init__.py
driver_reimplementation/loader.py
driver_reimplementation/print_zjs.py
driver_reimplementation/scanner_bridge.py
driver_reimplementation/scanner_completion.py
driver_reimplementation/scanner_rows.py
driver_reimplementation/scanner_session.py
driver_reimplementation/scanner_settings.py
driver_reimplementation/scanner_transport.py
driver_reimplementation/scanner_wire.py
tools/build_m1136_linux_deb.py
tools/m1136_cups_prepare.sh
tools/management_once.py
tools/print_recover_reconnect.py
tools/scan_capture_once.py
tools/scan_capture_package.py
tools/scan_configure_once.py
tools/scan_recover_reconnect.py
```

A driver-wide governing license or installed package-level `copyright` file was not found in these artifacts. The repository's MIT notice is in the separate kernel directory and is absent from both driver payloads and source archives. The governing permissions and attribution for the unannotated source and packaged configuration remain to be confirmed. [Separate kernel notice](../../../driver_reimplementation/kernel/LICENSE).

## AirSane companion and scope boundaries

The lineart9 package contains 15 regular payload files. Its documentation directory contains the full pinned AirSane v0.4.16 upstream archive for commit `e96627ae7a85e700fbb353b23deacfba868869ad` and SHA-256 `0cc662c39978daefa8cfcaa6627054afcb17de166614a0119be4230ad10f1f86`, the matching upstream GPL v3 text, the package copyright notice, a build README, nine ordered patches, and the package builder. All nine patches and the builder match the separately staged `tone-source.tar.gz` byte-for-byte. That smaller tarball contains only the patch set and builder. A standalone source copy can be taken from the full documentation directory inside lineart9. [AirSane upstream](https://github.com/SimulPiscator/AirSane/tree/e96627ae7a85e700fbb353b23deacfba868869ad), [patch order and build](../linux-airsane-service/TONE.md#重建和验证).

No original HP Windows payload, captured host state, scanner template, queue spool, or credentials were found in these archives. Both driver builds contain the target Pi hostname check and two embedded site assumptions. The sealed capture helper checks a user-specific build-root path, and the first-page status helper uses the Pi's configured private network address. Site configuration and the reviewed scanner template and digest are supplied by the administrator. Runtime libraries and their source or development packages remain separate system dependencies. Keep stage directories, raw verification receipts, and device data outside the shipping inventory. [Capture path guard](../../../tools/scan_capture_package.py#L103), [status host binding](../../../tools/print_first_page_live_status.py#L23), [scanner unit prerequisites](../../../driver_reimplementation/systemd/m1136-airsaned.service#L6).

## Installed Pi dependencies

The target Pi inventory records the installed versions and SHA-256 of the Debian copyright file for 23 system packages. It includes the direct dependencies of both candidates, the recommended Han font, and the packages owning the invoked CUPS filters, Ghostscript and the legacy observer’s `ip` executable. It transcribes machine-readable license labels when the file supplies them. Nine packages use notices without `License:` fields. Package ownership checks resolve the merged `/usr/sbin/ip` path to the iproute2 database entry for `/sbin/ip`. [Installed package and notice inventory](../../../toolchain/windows-driver-lab/linux-armhf-candidate.90Hgzh/pi-system-dependency-notices-final.txt) · [APT simulation](../../../toolchain/windows-driver-lab/linux-armhf-candidate.90Hgzh/pi-apt-runtime-simulation.txt)
