# Linux CUPS PDF layout verification

The stock Bookworm CUPS filter chain rendered 21 synthetic PDF jobs into 26 A4 impressions. The lab captured the 1-bit 600 dpi CUPS raster immediately before `rastertom1136` and the final ZJS written to a file backend. JBIG-KIT 2.2 decoded every ZJS bitmap to the exact CUPS raster, with A4 paper ID 9, 4800 × 6827 pixels and one copy on every impression. The ARM64 container had private loopback and no USB backend. The result covers software rendering for single-document `application/pdf`, with physical feed, ruler dimensions, and client-specific behavior still open.

| IPP job | Result |
| --- | --- |
| Landscape A4 PDF with default job options | The asymmetric landscape page reaches the raster rotated by 90° for the printer's feed axes. |
| Portrait A4 PDF with `orientation-requested` 3–6 and default PDF auto-rotation | 3 and 5 give identical output. 4 and 6 give identical output with the two marks rotated 180° from the 3/5 result. Both `print-scaling=none` and `fit` reproduce the pairing. |
| Portrait A4 PDF with `orientation-requested` 3–6, `print-scaling=fit`, and Boolean `pdfAutoRotate=false` | Four distinct layouts with the expected mark directions. `pdfAutoRotate` is a cups-filters option supplied with IPP attribute fidelity disabled. |
| `print-scaling=none` and `fit` for a 200 × 300 pt PDF | The large 80 × 60 pt source rectangle is 667 × 501 pixels with `none` and 1822 × 1367 with `fit`, consistent with the PPD's 819.24 pt imageable height at 600 dpi. |
| `page-ranges=2-3` on four distinct input pages | Two impressions exactly match input pages 2 and 3 of the unfiltered selection. |
| `page-ranges=2-3` with `number-up=2` | The scheduler accepts the job and emits source pages **3 and 4**, the exact second impression of 2-up without ranges. A PDF preselected to pages 2 and 3 gives the intended content and distinct bytes. Changing `number-up-layout` from `lrtb` to `rltb` reverses the two tiles. |

The asymmetric markers identify original content after rotation and scaling. The combined range and 2-up job, the second unrestricted 2-up impression, and the preselected 2-up control have decoded bitmap SHA-256 values as follows.

| Output | SHA-256 |
| --- | --- |
| `page-ranges=2-3`, 2-up, `lrtb` | `529c31df0215b560cb973099efe8fa09fd91efccb611c6f5eb813bdd0480af76` |
| 2-up, second impression | `529c31df0215b560cb973099efe8fa09fd91efccb611c6f5eb813bdd0480af76` |
| PDF containing input pages 2 and 3, 2-up | `8c8a51048421d8216d231c89b20e98a0abe97d8ebb764adf8a804652873c4d08` |

## CUPS routing

RFC 8011 specifies input-page selection before imposition. Bookworm's `pdftopdf` parses `page-ranges` and tests the range against the imposed page counter in `processPDFTOPDF`. Its auto-rotation runs before imposition and explicit final rotation. Both behaviors occur upstream of the product's CUPS Raster filter. The Debian `1.28.17-3+deb12u2` patch series includes no corresponding PDF processor change. [RFC 8011 section 5.2.7](https://www.rfc-editor.org/rfc/rfc8011.html#section-5.2.7), [cups-filters 1.28.17 PDF processing](https://github.com/OpenPrinting/cups-filters/blob/1.28.17/filter/pdftopdf/pdftopdf_processor.cc#L143-L169), [cups-filters range check during imposition](https://github.com/OpenPrinting/cups-filters/blob/1.28.17/filter/pdftopdf/pdftopdf_processor.cc#L317-L350), [Debian patch archive](https://deb.debian.org/debian/pool/main/c/cups-filters/cups-filters_1.28.17-3+deb12u2.debian.tar.xz).

The installed PPD routes CUPS Raster to `rastertom1136` and delegates PDF handling to the distribution's filter chain. The source contains a per-job `pdfAutoRotate` override. The range predicate has no corresponding option for input-page numbering. Clients can select input pages in the submitted PDF before requesting 2-up, as demonstrated by the control. Applying a different auto-rotation policy to all jobs also affects PDF files whose page orientation is already encoded. [cups-filters 1.28.17 job options](https://github.com/OpenPrinting/cups-filters/blob/1.28.17/filter/pdftopdf/pdftopdf.cc#L622-L639), [native PPD](../../../driver_reimplementation/native/m1136-cups.ppd).

## Independent scheduler's PDF input ranges

The package installs `print_pdf_ranges.cc` in its private CUPS `ServerBin` as `filter/pdftopdf`. For PDF jobs with both a page range and a supported multi-page `number-up` value, QPDF selects source pages in their original order and preserves the PDF's page boxes, rotation and encryption settings. The filter removes the consumed range from the options passed to the distribution `pdftopdf`. The other job options retain their CUPS-parsed values. The private filter runs within the scheduler's filter PID and uses disk-backed anonymous spools. It checks the same printing permissions as Bookworm `pdftopdf` and fails without output on an unreadable PDF. For verified empty selections in lab69, see below. Jobs outside the combined range path directly execute the distribution filter with their original arguments. System CUPS queues keep their usual filter chain. [OpenPrinting QPDF print permission predicate](https://github.com/OpenPrinting/cups-filters/blob/1.28.17/filter/pdftopdf/qpdf_pdftopdf_processor.cc#L560-L567), [private PDF range filter](../../../driver_reimplementation/native/print_pdf_ranges.cc).

The independent filter produces the exact preselected hashes for source 2–3 and for the disjoint ranges 2 and 4 on cropped and rotated pages. The 19 unaffected PDF jobs produce complete ZJS identical to the stock run. All 21 original test jobs produce identical ZJS whether the scheduler delivers the PDF by filename or stdin. Default PDF auto-rotation retains the behavior measured in the stock run.

The stock path on the ARMv6 Pi reproduced all layout results from the container across 21 IPP jobs and 26 impressions. JBIG-KIT decoded every result to the captured raster. The Pi built source SHA-256 `4cf08340710176c23b637d41b03fe2042b1eeac48d3db350610660a80ea9ee1f` with QPDF 11.3.0. Both the resulting filter's file and pipe inputs produced the exact full ZJS of the independently preselected pages through the Pi's `gstoraster` and packaged raster filter. The isolated survey kept the production queue, service invocations, and USB transfer count identical. [Pi stock replay](../../../toolchain/windows-driver-lab/pi-pdf-layout.CfLgg3/pi-layout-audit.txt) · [ARMv6 compiler and ELF evidence](../../../toolchain/windows-driver-lab/pi-pdf-layout.CfLgg3/pi-provisional-build.txt) · [ARMv6 file and pipe comparison](../../../toolchain/windows-driver-lab/pi-pdf-layout.CfLgg3/pi-provisional-direct.txt)

The orientation attribute can have format-specific support under IPP. The measured automatic rotation remains a limitation for PDF jobs requesting four distinct orientations on the tested CUPS stack. [RFC 8011 section 5.2.10](https://www.rfc-editor.org/rfc/rfc8011.html#section-5.2.10)

The private ARMv6 CUPS replay loaded the exact PDF and raster filters extracted from lab55. Both page-range and N-up combinations selected the intended source pages. The complete ZJS hashes for the 19 ordinary jobs matched the stock ARMv6 run. Controls for cropped or rotated pages, encrypted print permissions, failure propagation, and cancellation also passed with the packaged filter. The production configuration and cached USB counter remained unchanged. [Packaged ARMv6 replay](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/pi-packaged-layout.txt) · [Complete ZJS comparison](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/pi-layout-wire-compare.txt)

## PDF orientation defaults and cropping

The follow-up submitted 108 PDF jobs and compared the final ZJS and independently decoded raster pixels for 124 impressions. A diagnostic filter recorded the options and environment received by the real Bookworm `pdftopdf`. Under the shipped queue's unset orientation default, an omitted `orientation-requested` yields no orientation option and the filter receives each explicit value verbatim. Setting `orientation-requested-default=3` or `4` makes the omitted case and the equal explicit request produce the same `orientation-requested=N`, print options, filter environment, and complete ZJS. The captures contain different UUIDs and option order, but carry no provenance field. CUPS adds the queue default directly to the job before serializing its filter arguments. [CUPS default application](https://github.com/OpenPrinting/cups/blob/v2.4.2/scheduler/ipp.c#L2910-L2953).

| A4 PDF with `orientation-requested=4` or `5` | Effect of explicitly sending `pdfAutoRotate=false` |
| --- | --- |
| Portrait-source PDF, `print-scaling=fit` | Output pixels distinguish the two requested right-angle directions. |
| Already-landscape PDF, `fit` | Complete ZJS is identical to stock for three encodings: landscape MediaBox, portrait MediaBox with `/Rotate 90`, and landscape TrimBox. |
| Mixed portrait and landscape PDF, `fit` | Only the portrait impression changes. A separate landscape-only 2-up document is byte-identical to stock. |
| Already-landscape PDF with `/Rotate 90`, `none`, `auto`, or `fill` | The change drops one asymmetric test mark and displaces the other for either requested direction. The equivalent landscape MediaBox preserves both marks. |

For direction 4 with `none`, the `/Rotate 90` control starts with two ink regions and 118,581 black pixels. After the override it has one ink region and 96,140 black pixels. The surviving mark also moves. The crop pass and the preliminary page rotation share the same `autoRotate` parameter. The `fit` path skips that crop pass. Disabling auto-rotation for orientations 3 or 6 also changes preoriented landscape output with `fit`. These results leave the production policy in place. The fit-only evidence covers the tested A4 documents. Other paper geometry, client-generated layouts, crop-mode behavior, and physical acceptance remain open. [Bookworm crop pass](https://github.com/OpenPrinting/cups-filters/blob/1.28.17/filter/pdftopdf/pdftopdf_processor.cc#L220-L273), [QPDF crop behavior](https://github.com/OpenPrinting/cups-filters/blob/1.28.17/filter/pdftopdf/qpdf_pdftopdf_processor.cc#L179-L244).

### Page rotation normalization

Flattening `/Rotate 90` with QPDF 11.3.0 before disabling CUPS auto-rotation restores both marks lost or displaced by the original crop counterexample. QPDF transforms the page stream, MediaBox, CropBox, and TrimBox together. Its CLI left a negative `/Rotate -90` and a rotation inherited from `/Pages` untouched. The scratch C++ probe first materializes inherited attributes, reduces signed rotations modulo 360, and then calls `QPDFPageObjectHelper::flattenRotation`. The 48 exact ZJS comparisons against independent MediaBox controls cover orientations 4 and 5, `none`, `auto`, `fill`, and `fit`, positive, negative and inherited rotation, nonzero crop and trim bounds, and mixed portrait and landscape documents at 1-up and 2-up. A separate 24-case comparison also matched stock output for already-landscape pages, including a nonzero MediaBox origin. A passwordless encrypted PDF allowing low-resolution printing retained its encryption permissions and printed the expected fixture through the file backend. The probe used the stock permission predicate and rejected a print-denied PDF with zero output. [QPDF 11.3.0 rotation implementation](https://github.com/qpdf/qpdf/blob/v11.3.0/libqpdf/QPDFPageObjectHelper.cc#L956-L1081), [Normalized comparisons](../../../toolchain/windows-driver-lab/local-ipp-layout.20261130/rotation-normalization-controls.txt), [Stock comparisons](../../../toolchain/windows-driver-lab/local-ipp-layout.20261130/rotation-normalization-stock-parity.txt).

Content-stream rotation remains incompatible with a blanket override. The following inputs use two asymmetric black rectangles, `180 470 18 18 re f` and `550 130 55 25 re f`, in default PDF user units. The direct landscape reference uses `/MediaBox [0 0 841.89 595.28]` and those drawing commands. The page metadata fixture uses `/MediaBox [0 0 595.28 841.89]`, `/Rotate 90`, and inverse coordinates `107.28 180 18 18 re f` and `440.28 550 25 55 re f`. The content-stream fixture uses the same portrait MediaBox with no `/Rotate` and adds `0 -1 1 0 0 841.89 cm` before the two landscape reference commands. Here QPDF leaves portrait page geometry in place.

| Input with `orientation-requested=4` and `print-scaling=none` | Complete ZJS SHA-256 |
| --- | --- |
| Direct landscape MediaBox reference with `pdfAutoRotate=false` | `4bc796df902f1ecadd36e10cc3a006a2d6635458c1e8c02b6f432227cb230a50` |
| Raw `/Rotate 90` with `pdfAutoRotate=false`, one mark remains | `e707b9e66fbaa816f9ae4f70b41836de14784541389d6f13a7104741e943cfef` |
| Normalized `/Rotate 90` with `pdfAutoRotate=false`, both marks restored | `4bc796df902f1ecadd36e10cc3a006a2d6635458c1e8c02b6f432227cb230a50` |
| Raw portrait MediaBox plus the content-stream transform, stock auto-rotation | `4bc796df902f1ecadd36e10cc3a006a2d6635458c1e8c02b6f432227cb230a50` |
| Normalized content-stream fixture with `pdfAutoRotate=false` | `59ef5ce449402d44e7aa25daa8db0a7797b14bd264c2454a34e003a36b18c0cc` |

With the override, the content-stream fixture's larger mark changes from 209 × 459 pixels to 460 × 210. The metadata alone cannot reveal that the client supplied sideways content for stock CUPS to turn. Rotation flattening is effective for the tested page-metadata encodings. A general rule also needs to preserve content-layer orientation and distinguish client intent where the queue supplies a default. Production PDF orientation remains unchanged. [Exact content-layer counterexample](../../../toolchain/windows-driver-lab/local-ipp-layout.20261130/rotation-content-transform-aligned.txt).

### Separating orientation and crop decisions

A scratch build of Bookworm `pdftopdf` split its initial page auto-rotation from its crop policy. It suppressed the initial pass for `orientation-requested=4` or `5` and kept the stock crop flag. In 82 ordinary loopback IPP submissions, the 24 already-landscape PDF controls and the landscape pages in eight mixed cases kept their original output. The omitted-orientation control also matched stock. This split alone clipped an upright 18-point square at the page edge under `none`, with 89 of its expected 151 raster columns surviving. The equivalent content-stream landscape fixture lost one mark, even though the stock filter printed both. [Stock comparison and split-stage results](../../../toolchain/windows-driver-lab/local-ipp-layout.20261130/orientation-split-stock.txt).

A second scratch build tested a cooperative client contract on the same IPP `Print-Job` entry point. With attribute fidelity disabled, the client sent the experimental enum `m1136-pdf-orientation-requested=4` or `5` alongside the equal standard orientation value. An aware client uses the extra attribute to request that the printer apply that orientation. The filter skips the initial auto-rotation and uses the stock crop policy on pages whose effective PDF geometry already matches the orientation. The other pages use the direct orientation crop calculation. This uses PDF page geometry and the job declaration. Existing layout options still take precedence if the client supplied a legacy landscape or PDF auto-rotation setting.

All 118 jobs in the declared-intent run passed final ZJS and independent raster comparison. The eight upright orientation and scaling cases matched the separately submitted explicit-orientation control. The 24 landscape MediaBox, `/Rotate` and crop-box cases were byte-identical to stock, and the opted-in mixed pages preserved both already-landscape impressions. Standard-only jobs, omitted orientation, mismatched declarations, and omitted jobs with a configured default retained stock output. Those controls included the content-layer fixture that previously regressed under automatic inference. The scratch tests establish an opt-in path for cooperative clients. Standard-only clients still provide insufficient information about client-side rotation, and a filter that depends on explicit-versus-default provenance needs a scheduler change before default insertion. Neither prototype changes the packaged filter or the advertised CUPS attributes. [Declared-intent results](../../../toolchain/windows-driver-lab/local-ipp-layout.20261130/orientation-declared-intent.txt), [CUPS default application](https://github.com/OpenPrinting/cups/blob/v2.4.2/scheduler/ipp.c#L2910-L2953).

## Replay

From the repository root on a host with the Lima `default` VM and the Bookworm lab image installed:

```sh
sh analysis/reimplementation/linux-print-layout/replay.sh
sh analysis/reimplementation/linux-print-layout/replay.sh --require-conformance
sh analysis/reimplementation/linux-print-layout/replay.sh --orientation-audit
M1136_LAYOUT_NATIVE_RANGES=1 sh analysis/reimplementation/linux-print-layout/replay.sh
M1136_LAYOUT_NATIVE_RANGES=1 M1136_LAYOUT_PDF_STDIN=1 sh analysis/reimplementation/linux-print-layout/replay.sh
```

The first command reports recognized limitations as `KNOWN FAILURE` and exits 0 if the complete pixel checks pass. The conformance invocation exits 1 while any recognized limitation is present. Unexpected output and raster corruption fail both modes.

The orientation audit runs the distribution PDF filter and verifies that the pinned stack reproduces both the `fit` results and the cropping counterexample. Its receipt prints the effective filter options, PDF filter environment, marker bounds, and complete ZJS digest for each job. It only reconfigures the queue inside the throwaway scheduler. [Orientation replay receipt](../../../toolchain/windows-driver-lab/local-ipp-layout.20261130/orientation-audit.txt).

The captured normalization experiment has a separate scratch replay. Pass `controls` for the box, mixed-document and permission cases, `stock` for stock parity, or `content` for the content-stream counterexample. It uses the same pinned baseline and the native Bookworm lab image. [Scratch normalizer and replay](../../../toolchain/windows-driver-lab/local-ipp-layout.20261130/rotation-normalization/replay.sh).

The orientation and crop experiment has a separate scratch replay. Pass `split` for the stage separation counterexample or `intent` for the declared-intent comparison. It compiles only the PDF filter in the throwaway ARM64 container, from Debian's `cups-filters_1.28.17.orig.tar.gz` at SHA-256 `ade6e4327e7eba1646881aaa4ca82a0df5d44e3b3b16326a5d3f04e975ab595c`. The scratch lab selects the rebuilt or stock filter by synthetic job name to compare both through the same ordinary scheduler. [Scratch orientation replay](../../../toolchain/windows-driver-lab/local-ipp-layout.20261130/orientation-intent/replay.sh), [Debian source archive metadata](https://deb.debian.org/debian/pool/main/c/cups-filters/cups-filters_1.28.17-3%2Bdeb12u2.dsc).

The native modes compile the private PDF filter from the working tree and print its source digest. They require the expected source pages and additionally verify the encrypted printable and restricted documents, downstream failure and cancellation. The default native image `m1136-ipp-layout-native-env:local` adds G++, Bookworm's QPDF 11.3.0 headers and `qpdf` test utilities to the baseline requirements. Its ARM64 image ID was `sha256:5986ac69875d25aaaca3590f2f079296df79712a965bf6dfb22eaf146c1b7bf4`. The traces label complete ZJS digests with `wire` for cross-run comparison.

The replay archives project revision `c37e30d43a9206a441cb8ac235bafaab30afeaae` and checks the local JBIG-KIT 2.2 archive against SHA-256 `3302109c93b7befbffa3cfe8bceb4355f19dea0ee7dcb5f33710b1648bf6645c`. The lab image `m1136-ipp-envelope-env:local` was ARM64 image ID `sha256:f3fc71c06aaa93d51c5bd525066f31ba4bbecd8bed9141ab2ebf3c4169350dab`. A compatible Debian Bookworm image can be prepared with `cups`, `cups-ipp-utils`, `cups-filters`, `ghostscript`, `libcups2-dev`, `libcupsimage2-dev`, `gcc`, `libc6-dev`, and `python3`, then supplied as `M1136_LAYOUT_IMAGE`. The measured versions were CUPS `2.4.2-3+deb12u10`, cups-filters `1.28.17-3+deb12u2`, and Ghostscript `10.0.0~dfsg-11+deb12u9`. The trace is stored locally in `toolchain/windows-driver-lab/local-ipp-layout.20261130/replay.txt`.

## IPP jobs with more than one document

The private Bookworm queue advertises `multiple-document-jobs-supported=true`. Two `Send-Document` operations under one `Create-Job` give the file backend a single invocation with consecutive complete ZJS documents. That stream fails the lab65 USB backend's document validation. The replay records each document's page hashes and copy fields against separate one-document controls. [Replay receipt](../../../toolchain/windows-driver-lab/local-ipp-multidoc.znuTaJ/ipp-multidoc.txt) · [CUPS scheduler backend pipe](https://github.com/OpenPrinting/cups/blob/v2.4.2/scheduler/job.c#L1197-L1215)

| IPP input | Page order in the captured filter outputs | Lab65 stream validation |
| --- | --- | --- |
| A with two pages | A1 A2 | Accepts |
| A and B, one copy | A1 A2 / B1 | Rejects |
| A and B, two collated copies | A1 A2 A1 A2 / B1 B1 | Rejects |
| A and B, two uncollated copies | A1 A1 A2 A2 / B1 B1 | Rejects |
| Broken first document, then B | B1 | Accepts the surviving document |
| A, then broken last document | A1 A2 | Accepts the surviving document |

In each broken-document case, the backend receives a structurally valid subset and the file-backed job subsequently stops with filter errors. Independent USB admission must establish completeness before sending that subset. The test backend queried the same scheduler after reading EOF and before exiting. The active IPP job still reported two documents in both failure cases with `PreserveJobFiles No`. For fully rendered jobs, collated copies also need whole-job order A1 A2 B1 A1 A2 B1. The observed per-document output would need reordering as well as document framing. This replay measures the open boundary with a file backend. [IPP copy order](https://www.rfc-editor.org/rfc/rfc8011.html#section-5.2.4) · [CUPS job document count](https://github.com/OpenPrinting/cups/blob/v2.4.2/scheduler/ipp.c#L4457-L4463)

```sh
M1136_LAYOUT_REVISION=ac7dd74 sh analysis/reimplementation/linux-print-layout/replay.sh --multi-document
```

### Private backend integration

The isolated Bookworm replay at project revision `2fe2641` exercised 16 jobs through an actual CUPS scheduler and the private Python backend. IPP went over loopback and the backend read the live ticket over the scheduler's Unix socket. The replay changed only the USB discovery and transport boundary. It recorded the real transfer-attempt marker, checked the shared lease during each fake USB write, and confirmed that both pending states cleared after successful cleanup.

| Pattern | Final decoded page order | USB transactions |
| --- | --- | --- |
| Two filtered documents, one copy | A1 A2 B1 B2 | 1 |
| Two filtered documents, two collated copies | A1 A2 B1 B2 A1 A2 B1 B2 | 1 |
| Two filtered documents, two uncollated copies | A1 A1 A2 A2 B1 B1 B2 B2 | 1 |
| Two filtered documents, two copies, handling omitted | Uncollated on the stock queue, collated after explicitly changing its default | 1 |
| Bad first or last PDF | No pages sent | 0 |
| Single valid raw ZJS, one copy | Exact submitted bytes | 1 |
| Single raw ZJS with two copies, two raw inputs, or either order of raw and filtered inputs | No pages sent | 0 |

CUPS stopped two raw documents and raw followed by PDF before launching the backend. The backend canceled malformed PDF pairs and PDF followed by raw without opening the fake USB device. One-document PDF `Print-Job`, `Create-Job` with one `Send-Document`, and both single-document copy modes also passed. The replay decoded each final page with JBIG-KIT 2.2 and matched those bitmaps to independently rendered one-copy controls. The final collated and uncollated wire SHA-256 values were `27a274736c5f30dccb45461618476ea8ac78731cf440f6992241bbf4b5ba25a8` and `7432110a6cdbbb6df2a0916ac2071304008089d20ac9bfe8978a2f108a4a7a86`. [Replay receipt](../../../toolchain/windows-driver-lab/local-ipp-multidoc-integration.20261130/verification.txt)

```sh
M1136_LAYOUT_REVISION=2fe2641 sh analysis/reimplementation/linux-print-layout/replay.sh --multi-document-backend
```

This run used the pinned ARM64 native lab image and no physical USB device. The backend fixture accepts `M1136_MULTIDOC_SETTLE_SECONDS` for slower isolated environments.

The lab67 Debian package was replayed on Pi ARMv6 using CUPS `2.4.2-3+deb12u9`, cups-filters `1.28.17-3+deb12u2` and Ghostscript `10.0.0~dfsg-11+deb12u8`. The first replay reached the filtered-then-raw case without the test scheduler's `gziptoany` link. It rejected the job before any USB activity. With the system filter linked into the private fixture, the real backend rejected that input at admission. The follow-up also checked both queue-default cases. Across the two runs, all 16 outcomes were covered and all ten successful ZJS lengths and SHA-256 digests matched ARM64. Both replay units hid the physical USB device. [First Pi pass](../../../toolchain/windows-driver-lab/pi-lab67-cups-multidoc.JBCrHH/pi-ipp-multidoc.txt) · [Pi follow-up](../../../toolchain/windows-driver-lab/pi-lab67-cups-multidoc.JBCrHH/pi-ipp-multidoc-boundary.txt) · [Cross-platform comparison](../../../toolchain/windows-driver-lab/pi-lab67-cups-multidoc.JBCrHH/pi-arm64-multidoc-comparison.txt)

### Mixed filtered formats and empty page selections

Real loopback CUPS with the lab67 private backend passed eight mixed-format checks. Single PDF, PNG and plain-text controls established four distinct decoded bitmaps. PDF followed by PNG and PNG followed by PDF each yielded three pages in document order. Two collated copies of a PDF, PNG and plain-text job yielded eight pages, and two uncollated copies of a plain-text and PNG job yielded four. Each success used one simulated USB transaction. A PDF followed by a broken PNG made no USB attempt. [Mixed-format receipt](../../../toolchain/windows-driver-lab/local-ipp-mixed-formats.ogaHVN/mixed-formats-official.txt)

```sh
M1136_LAYOUT_REVISION=300d9f1 sh analysis/reimplementation/linux-print-layout/replay.sh --multi-document-formats
```

A separate page-range replay selected only page 2. It used one PDF with a single page and a second PDF with two pages. The two-page-only control emitted exactly one page for both 1-up and 2-up. Combining the inputs in either order canceled the job with zero USB writes. The one-page input legitimately selects no pages, but the backend sees the same missing render result as if a document had failed. The expected behavior for these separate-document jobs is to emit page 2 of the two-page PDF. The lab69 replay below covers the fix. [Empty-selection receipt](../../../toolchain/windows-driver-lab/local-ipp-empty-selection.hxUVU9/empty-selection.txt) · [Replay source](../../../toolchain/windows-driver-lab/local-ipp-empty-selection.hxUVU9/verify_multidoc_backend.py) · [IPP page ranges](https://www.rfc-editor.org/rfc/rfc8011.html#section-5.2.7)

## Renderer exit after a complete raster page

A normal two-page PDF has two decoded pages in the control. The baseline replay applies a CPU limit to Ghostscript for the second submission. The renderer exits nonzero after sending exactly 4,098,000 bytes, including one complete raster page. The lab67 filter still allowed a 503-byte ZJS submission for that page, and CUPS subsequently stopped the job. The lab68 private Ghostscript launcher adds a completion receipt after the real renderer exits successfully. The native filter requires that receipt at the end of the Ghostscript route before publishing ZJS. On the same early-exit test it produces no USB transaction. [Baseline](../../../toolchain/windows-driver-lab/pi-lab68-raster-completion.yeAg3J/arm64-partial-baseline.txt) · [Fixed replay](../../../toolchain/windows-driver-lab/pi-lab68-raster-completion.yeAg3J/arm64-partial-candidate.txt)

Direct CUPS Raster, including gzip-compressed direct input, bypasses Ghostscript and keeps its regular completeness checks. PWG Raster and Apple Raster output passed through Ghostscript. The test also sent TERM to the isolated wrapper while both Ghostscript processes were active, observed both processes stop, and verified that no completion receipt was emitted. Separate ARM64 replays covered all 16 multi-document cases and all eight PDF/PNG/text mixed cases with the fix. [Multi-document regression](../../../toolchain/windows-driver-lab/pi-lab68-raster-completion.yeAg3J/arm64-final-multidoc.txt) · [Mixed-format regression](../../../toolchain/windows-driver-lab/pi-lab68-raster-completion.yeAg3J/arm64-final-mixed.txt) · [Gzip forwarding](GZIP-IPP.md)

The receipt verifies exit status at the Ghostscript stage. Earlier filters still have independent exit semantics. An offline comparison found that a recoverable malformed PDF and a valid no-page selection can both yield zero bytes from the stock PDF filter followed by a successful sync-only raster result. This comparison established the need for a trusted PDF-stage result for skipped documents. [Upstream status comparison](../../../toolchain/windows-driver-lab/local-ipp-empty-selection.hxUVU9/upstream-exit-comparison.txt)

The extracted lab68 package also ran in a Pi ARMv6 CUPS namespace. Both gzip PDF entry points matched the uncompressed raster and exact 503-byte ZJS. The failure fixture ran the real renderer, then returned 1 after its complete 4,098,000-byte raster. The packaged wrapper withheld the completion receipt and the backend made no simulated USB transaction. [Pi packaged replay](../../../toolchain/windows-driver-lab/pi-lab68-raster-completion.yeAg3J/pi-packaged-ipp.txt)

```sh
M1136_LAYOUT_REVISION=300d9f1 M1136_LAYOUT_EXPECT_PARTIAL=1 \
  sh analysis/reimplementation/linux-print-layout/replay.sh --single-document-partial
M1136_LAYOUT_REVISION=6b74ea3 sh analysis/reimplementation/linux-print-layout/replay.sh --single-document-partial
```

## Verified empty PDF selections

In lab69 the private PDF filter can attest that an explicit range selects no pages from an uncompressed, seekable PDF containing at least one source page. It requires strict QPDF parsing and a print-permitted document. For 1-up it also checks that the stock PDF filter exits successfully with no output. A token-backed record travels through the private Ghostscript wrapper and raster filter. The CUPS backend counts this as one completed document with no impressions. If every document has a verified empty selection, the job completes before opening USB.

The ARM64 Bookworm scheduler passed 18 real IPP submissions with simulated USB. Both 1-up and 2-up passed unmatched documents in the first, middle and last positions, two-copy ordering, an entirely empty job and two malformed PDF combinations. The successful jobs with output matched the expected decoded pages independently. An all-empty job and each failed job made zero USB attempts. The two gzip-labelled controls verified that an empty selection via the scheduler's filter pipe cancels the job. The fixture used the IPP compression attribute, and ipptool decoded its fixture file before transmission. Separate raw IPP tests verified that the system gzip filter can report success while discarding a later member or trailing malformed data. [ARM64 replay](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/arm64-empty-selection.txt) · [Producer controls](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/pdf-producer-controls.txt) · [Gzip member boundaries](GZIP-IPP.md#gzip-member-boundaries)

The extracted lab69 package passed the same 18 cases on Pi ARMv6. The real CUPS scheduler and packaged filters ran with simulated USB and independent bitmap checks. [Pi packaged replay](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/pi-packaged-empty.txt) · [Cross-architecture comparison](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/arm64-pi-empty-comparison.txt)

The newer PDF filter can attest an empty selection from its private gzip filter pipe after checking the runtime token and exact decoded extent. It does not extend that status to an ordinary unframed PDF pipe. The actual gzip IPP replay is recorded separately from the lab69 controls. [Verified compressed PDF selections](GZIP-IPP.md#verified-empty-selections-in-compressed-pdf-jobs)

```sh
M1136_LAYOUT_REVISION=566e245 sh analysis/reimplementation/linux-print-layout/replay.sh --multi-document-empty
```
