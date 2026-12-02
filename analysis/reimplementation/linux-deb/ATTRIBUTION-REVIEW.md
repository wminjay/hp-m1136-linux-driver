# lab80 and lab33 driver attribution review

**Status: private acceptance artifacts only. This is a review checklist, not a license grant or redistribution approval.** It covers the two `m1136-independent` driver packages in the [lab80 assembly manifest](assembly/lab80/manifest.json), including the production rollback. Do not interpret a Git commit, similarity to older code, or notices in related projects as proof of rights.

## Verified artifact correspondence

The pinned outer archive SHA-256 is `c8833aeaa00cead233098e647ef2508f8e836e51be052967e27eff2b4f0962d1`. [Offline readback](../../../toolchain/windows-driver-lab/linux-armhf-lab80-candidate/release-audit.json) verifies its inventory, all four Debian packages and their directly copied sources/notices. A separate byte comparison checked **every regular member** of the corresponding driver source archives against `git show <tree>:<path>`:

| Driver | Matching Git tree | Source members | Code files without SPDX marker | Installed package-level `copyright` |
| --- | --- | ---: | ---: | --- |
| `0.1.0~lab80+roi1200` | `d1b1153` | 77 | 21 | absent |
| `0.1.0~lab33` | `aeb91c741ad415bfbc2d526a5a8a6f8a1cd538c5` | 54 | 17 | absent |

The lab33 tree is a byte match for the source archive, not an assertion about unrecorded build provenance. Of the 17 unmarked paths present in both archives, **7 are byte-identical and 10 differ**; four additional unmarked files occur only in lab80. `09364b7` is the initial Git import; a path first appearing there needs provenance from before that import. The first-addition and last-touch commits below are leads for the reviewer, not authorship or permission records.

## Unmarked code

| Source path | First addition on lab80 history | lab80 last touch | lab33 last touch | Archived bytes |
| --- | --- | --- | --- | --- |
| `device_protocol.py` | `09364b7` | `04666cf` | `ceccda6` | differ |
| `driver_reimplementation/__init__.py` | `09364b7` | `09364b7` | `09364b7` | same |
| `driver_reimplementation/loader.py` | `09364b7` | `09364b7` | `09364b7` | same |
| `driver_reimplementation/print_zjs.py` | `09364b7` | `09364b7` | `09364b7` | same |
| `driver_reimplementation/scanner_bridge.py` | `09364b7` | `547dd84` | `09364b7` | differ |
| `driver_reimplementation/scanner_completion.py` | `09364b7` | `09364b7` | `09364b7` | same |
| `driver_reimplementation/scanner_rows.py` | `09364b7` | `09364b7` | `09364b7` | same |
| `driver_reimplementation/scanner_session.py` | `09364b7` | `547dd84` | `09364b7` | differ |
| `driver_reimplementation/scanner_settings.py` | `09364b7` | `09364b7` | `09364b7` | same |
| `driver_reimplementation/scanner_transport.py` | `09364b7` | `547dd84` | `09364b7` | differ |
| `driver_reimplementation/scanner_wire.py` | `09364b7` | `09364b7` | `09364b7` | same |
| `tools/build_m1136_linux_deb.py` | `f032620` | `96d74d4` | `aeb91c7` | differ |
| `tools/m1136_cups_prepare.sh` | `26f76bb` | `566e245` | `5c8c53a` | differ |
| `tools/management_once.py` | `09364b7` | `d5ce688` | `2c9c8ff` | differ |
| `tools/print_recover_reconnect.py` | `983f123` | `983f123` | — | lab80 only |
| `tools/scan_capture_once.py` | `09364b7` | `547dd84` | `a7f530e` | differ |
| `tools/scan_capture_package.py` | `09364b7` | `3d44412` | — | lab80 only |
| `tools/scan_capture_verify.py` | `09364b7` | `e4f1771` | — | lab80 only |
| `tools/scan_configure_once.py` | `09364b7` | `020098b` | `b325955` | differ |
| `tools/scan_configure_verify.py` | `09364b7` | `e4f1771` | — | lab80 only |
| `tools/scan_recover_reconnect.py` | `01636d6` | `d1b1153` | `ab7359f` | differ |

## Notices and other file types

- Existing `GPL-2.0-or-later` file notices need to be carried forward. Three marked headers in lab80 use punctuation or prose on the SPDX line (`print_jbig_internal.h`, `print_job_tables.h`, `scan_contrast.h` in `driver_reimplementation/native/`); the first two also occur in lab33. Marker counts alone are not a syntax check. Review the intended declarations before normalizing them in a future source revision.
- Review the non-code sources as well: `analysis/reimplementation/linux-deb/BUILD.md`, `driver_reimplementation/native/m1136-cups.ppd`, and `driver_reimplementation/systemd/{legacy-usb-guard.conf,m1136-airsaned.service,m1136-cupsd.service,m1136-legacy-usb-guard.service}` occur in both. The lab80 source also includes `m1136-independent-boot.target` and `m1136-independent-usb-guard.service`. Account for generated installed files (such as launchers and maintainer scripts) through their build recipes; the archive README and the eSCL example are separate assembly inputs.
- The JBIG-KIT adaptation and shipped GPL v2 text keep their existing attribution. AirSane lineart11 and lineart5 retain their own upstream source and notices. Neither supplies a license for the unmarked M1136 driver material. System runtime and build dependencies remain separate from this source review; [existing notice inventory](LICENSES.md#installed-pi-dependencies) is a baseline, not a complete license decision for a new distribution.

## Decision needed before a public release

1. Identify the authority to grant redistribution rights for the unmarked code and non-code files, including pre-import material and changes between the two driver trees. Record any third-party source and applicable terms, or explicitly exclude unresolved material. If distributing a rollback package, review that tree as well; do not assume approval for newer source covers the older copy.
2. Agree on the scope and attribution to publish, then review the package-level notices and corresponding source for both distributable driver packages. Keep the existing JBIG/AirSane notices and account for the separate dependency and toolchain terms. Decide whether public artifacts should include the site-specific rollback, a generic replacement, or no rollback artifact; keep the existing verified operator rollback regardless.
3. Put any reviewed notices into **new** artifacts and re-run source/payload, reproducibility, and lifecycle verification. Do not change lab80, lab33, or their pins in place. Until then, the public release gate remains open and this checklist must not be included as an affirmative rights statement.
