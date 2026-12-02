# ARMv6 candidate source and attribution inventory

This inventory covers the staged lab56, lab56+fullplaten, and lineart9 artifacts for the configured Pi. The two driver packages are alternative builds of `m1136-independent`. The AirSane companion in this bundle is lineart9. The inventory records the files and notices present in these exact artifacts. Generic and public release eligibility remains open.

| Artifact | SHA-256 |
| --- | --- |
| `m1136-independent_0.1.0~lab56_armhf.deb` | `4efd8c6b72c7e700325cd642d2a0e0a17074f287fa333a370cce6a926fcf6379` |
| `m1136-independent_0.1.0~lab56_source.tar.gz` | `6cc87fffa4af9dcc63837a9911ec41e2ab9136cf13aca8844f7beefe782ab208` |
| `m1136-independent_0.1.0~lab56+fullplaten_armhf.deb` | `d006e25f34ec8faa451fbcead6f96fbc51394e1ac77adb00e1ee98cf29e48057` |
| `m1136-independent_0.1.0~lab56+fullplaten_source.tar.gz` | `1b79b67013626e0d2dc151188dedaa47bb393a93a348da730f4d4aad3deb3069` |
| `m1136-independent-airsane-lineart_0.4.16+lineart9_armhf.deb` | `d938b7033fa2a1adfc16787195a11b32df725a682b9e3b015976556893aca02a` |
| Native reproducible lineart9 build of the same package version | `54fe78c5e3bc1c2ff19e7a788f910b9d0504206c5cd54603b97beb55008ee0c4` |
| `tone-source.tar.gz`, staged AirSane patch and builder set | `02394869caeac8ae9469a37484cf572f9bc26b689a953bf731426239953aa90a` |

Both driver packages contain 84 regular payload files, including six ARM hard-float ELF files. The SANE shared library is the only differing file in the two payloads. Each corresponding source archive contains the same 70 regular files beneath its versioned root, with all contents byte-identical between the two archives. The build epoch is `1796063350`. The full-platen build uses `--full-platen-600-rgb-candidate`. All four audited binary packages passed in-memory verification of their `md5sums` against the exact regular-file payload. [Driver source and build](REPORT.md#lab56-的现场配置来源), [full-platen source and build](../linux-full-platen-600/REPORT.md), [AirSane ARM source and build](../linux-airsane-service/TONE.md#pi-armv6-安装包与网络后端).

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

The lineart9 package contains 15 regular payload files. Its documentation directory contains the full pinned AirSane v0.4.16 upstream archive for commit `e96627ae7a85e700fbb353b23deacfba868869ad` and SHA-256 `0cc662c39978daefa8cfcaa6627054afcb17de166614a0119be4230ad10f1f86`, the matching upstream GPL v3 text, the package copyright notice, a build README, nine ordered patches, and the package builder. All nine patches and the builder match the separately staged `tone-source.tar.gz` byte-for-byte. That smaller tarball contains only the patch set and builder. A standalone source copy can be taken from the full documentation directory inside lineart9. The separately rebuilt ARMv6 lineart9 retains byte-identical source, notices and patches. Its AirSane ELF is the only regular payload with different contents. Its LICENSE, README and copyright files use mode 0644. The runtime and corresponding source of both builds were audited directly. [AirSane upstream](https://github.com/SimulPiscator/AirSane/tree/e96627ae7a85e700fbb353b23deacfba868869ad), [patch order and build](../linux-airsane-service/TONE.md#重建和验证), [native rebuild](../linux-airsane-service/REPRODUCIBLE.md#pi-原生可复现包), [package readback](../../../toolchain/windows-driver-lab/pi-lab56-escl-full-physical.k2FfMx/local-source-attribution.txt).

No original HP Windows payload, captured host state, scanner template, queue spool, or credentials were found in these archives. Both driver builds contain the target Pi hostname check and two embedded site assumptions. The sealed capture helper checks a user-specific build-root path, and the first-page status helper uses the Pi's configured private network address. Site configuration and the reviewed scanner template and digest are supplied by the administrator. Runtime libraries and their source or development packages remain separate system dependencies. Keep stage directories, raw verification receipts, and device data outside the shipping inventory. [Capture path guard](../../../tools/scan_capture_package.py#L103), [status host binding](../../../tools/print_first_page_live_status.py#L23), [scanner unit prerequisites](../../../driver_reimplementation/systemd/m1136-airsaned.service#L6).

## Installed Pi dependencies

The target Pi inventory records the installed versions and SHA-256 of the Debian copyright file for 23 system packages. It includes the direct dependencies of both candidates, the recommended Han font, and the packages owning the invoked CUPS filters, Ghostscript and the legacy observer’s `ip` executable. It transcribes machine-readable license labels when the file supplies them. Nine packages use notices without `License:` fields. Package ownership checks resolve the merged `/usr/sbin/ip` path to the iproute2 database entry for `/sbin/ip`. [Installed package and notice inventory](../../../toolchain/windows-driver-lab/linux-armhf-candidate.90Hgzh/pi-system-dependency-notices-final.txt) · [APT simulation](../../../toolchain/windows-driver-lab/linux-armhf-candidate.90Hgzh/pi-apt-runtime-simulation.txt)

## lab57, lab60 and lineart10 candidate

Direct readback verified the three packages in the current candidate. Lab57 contains 84 regular payload files and its corresponding source archive contains 70. Lab60 adds three packaged scanner modules, for 87 regular payload files and 73 source files. Both install the same JBIG GPL v2 notice recorded above. The lab57 source retains the 19 unannotated files listed above. Lab60 also ships `tools/scan_capture_verify.py` and `tools/scan_configure_verify.py` without individual SPDX notices. Its new `tools/scan_sane_1200.py` carries `GPL-2.0-or-later`. The driver-wide notice and governing attribution of the unannotated material remain open.

The lineart10 companion contains 17 regular payload files, including AirSane's license and package copyright notices, the fixed upstream archive, ten patches, the existing packaging recipe and the additional lineart10 builder. The new bundle also provides the pinned build-input archive. All regular payload files in each Debian package matched its installed checksum table. [Current archive](REPORT.md#当前-pi-验收组合) · [Source and payload inspection](../../../toolchain/windows-driver-lab/linux-armhf-lab60-candidate.LFWg1c/attribution-readback.txt) · [Rebuild instructions](../linux-airsane-service/JOB-RETENTION.md#构建与隔离复验).

## Lab61 and lineart11 update

The lab61 validation archive preserves the lab57 package. Lab61 has 87 regular files. Its payload changes from lab60 only in the AirSane launcher and its byte-identical Python module copy. Both driver packages contain the same JBIG notice. The 19-file AirSane package contains the upstream archive, license, package notice, eleven patches and the three packaging recipes. All three packages matched their checksum inventories. The archive includes the exact eSCL ticket, corresponding driver archives and pinned AirSane build inputs. The driver-wide attribution work above remains open. [Archive and package facts](REPORT.md#lab57lab61-和-lineart11-历史归档) · [Payload readback](../../../toolchain/windows-driver-lab/linux-armhf-lab61-candidate.XhmtmU/payload-readback.txt)

## lab64 candidate and rollback bundle

All four armhf packages extracted from the lab64 bundle matched their package checksum tables. Both AirSane versions include the upstream source archive, license text, copyright notice, their applied patches and package build recipes. The bundle contains the corresponding lab64 and lab33 driver source archives and the separate lineart11 build-input archive. The driver-wide attribution work above remains open. [Bundle inventory](REPORT.md#lab64-的-cups-多份打印候选) · [Package payload readback](../../../toolchain/windows-driver-lab/linux-armhf-lab64-candidate.TM0y46/payload-readback.txt)

## Lab70 candidate

All 90 regular driver payload files matched the Debian checksum table, and the 77 source files match `1543a90`. Only the private gzip and PDF range filters differ from lab69's installed regular payload. The corresponding source adds `tools/m1136_gziptoany.py`, marked `GPL-2.0-or-later`, and modifies the PDF filter and builder. The JBIG notice is unchanged. There is still no installed package-level `copyright` file; the 21 code files without individual SPDX declarations are unchanged. Lineart11 is unchanged. This establishes the exact staged materials, not permission to publish the combined driver. [Readback](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/payload-audit.txt) · [Pi build evidence](REPORT.md#lab70-的压缩-pdf-完整性和空页选择候选)

Lab71 keeps the same file inventories and notices. The only changed source and regular payload is the GPL-2.0-or-later gzip filter, now with per-document staging limits. This does not resolve the driver-wide attribution question. [Lab71 readback](../../../toolchain/windows-driver-lab/local-gzip-budget/payload-audit.txt)

## Lab74 offline release readback

The [release audit tool](../../../tools/audit_m1136_release.py) checks the recorded outer SHA-256, an exact regular-file inventory and its manifest, package identity and checksums, and directly copied source and notice files. It reads but does not install the four Debian packages. `ar` and Python 3.10+ are required. Run from the repo root with the expected pin from the reviewed report, not a hash recalculated from a bundle you intend to verify:

```sh
python3 tools/audit_m1136_release.py "$candidate_archive" \
  --driver '0.1.0~lab74+roi1200' \
  --sha256 c2d0fdf1198483ff366cffd68ce42f0989fb871139b5f5612895ae4d2c8ac657
```

Mac and Pi ARMv6 produced identical results. The four packages contain 90 (lab74), 66 (lab33), 19 (lineart11) and 11 (lineart5) regular payload files. The audit compared 57 and 37 directly installed driver files with their respective source archives; it separately recognized the exact generated renderer forwarder in lab33. All 11 lineart11 patches and three packaged build recipes match the build-input archive, and both AirSane packages contain the same upstream source archive. The JSON includes declared dependencies and recommendations, not an APT upgrade or dependency license audit. Tests reject a wrong trusted pin, unsafe or duplicate archive paths, and self-consistent bundles where checksums, architecture, corresponding files or the build inputs do not match. [Audit result](../../../toolchain/windows-driver-lab/linux-armhf-lab74-candidate/release-audit.json)

**Public release remains open.** Lab74 has no package-level `copyright` file and 21 code files without a per-file SPDX marker; lab33 has no package-level notice and 17 such files. These are observations, not a ruling about the governing license or permission to distribute. The outstanding decision is to document the authorized scope and attribution for unmarked source and packaged configuration, then include the reviewed notice in the relevant driver packages. The upstream AirSane notices and JBIG GPL text are kept separate; file checks do not authorize redistribution of the combined deliverables.

Lab75 adds a declaration of `iproute2`, an existing system dependency of the active legacy AirSane cutover check. It does not redistribute `iproute2`. Pi Bookworm `iproute2` 6.1.0-3 owns `/bin/ip` (also reachable as `/usr/sbin/ip` on that system); the [dependency receipt](../../../toolchain/windows-driver-lab/local-cutover-ip-dependency/pi-dependencies.log) records its installed Debian copyright file hash. The lab75 regular driver payload, including installed notices, matches lab74, so the public release gaps above are unchanged.

## Current lab80 and lab33 review

The [attribution review checklist](ATTRIBUTION-REVIEW.md) lists the exact unmarked source paths in the lab80 candidate and lab33 rollback, the matching Git trees, and the additional configuration and notice scope. It is based on the sealed lab80 archive, not the historical lab74 inventory. Neither driver carries an installed package-level `copyright` file. No license grant or package changes were made.
