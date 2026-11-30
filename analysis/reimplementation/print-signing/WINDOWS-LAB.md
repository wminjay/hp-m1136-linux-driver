# M1136 Windows acceptance medium

Mount `m1136-windows-acceptance.iso` in the dedicated Windows 10 LTSC test guest. The examples use `D:\` for the mounted drive. Use an elevated Windows PowerShell prompt for driver staging, signing, and cleanup. Take a guest snapshot before installing drivers. Keep each test's logs on the guest disk.

## Test signing certificate

Create a certificate in the guest before running the print and WIA tests. The certificate expires after 14 days. Its private key stays in the signing account’s personal store. The script trusts the public certificate in the guest’s machine stores and writes a `.cer` file for cleanup. Use the same Windows account for signing and removal.

```powershell
$thumbprint = & D:\lab_signing_certificate.ps1 -Action New -Directory C:\M1136-Lab-Certificate
```

## Printing

Run `D:\print\probe.cmd` and save the output for the OS build, Spooler and WIA service states, and print INF check. With the lab code-signing certificate in the current user's `My` store and its public certificate trusted in the guest, generate and verify the print catalog, then run the GDI queue test against the same signed directory.

```powershell
& D:\print\sign_catalog.ps1 -OutputDirectory C:\M1136-SignedPrint -CertificateThumbprint $thumbprint
& D:\print\test_gdi_queue.ps1 -SignedDirectory C:\M1136-SignedPrint
```

The GDI script checks the staged catalog against the signed input before registering the driver. It reads the Spooler queue before submission and after completion to confirm the local file port, driver, `M1136Imf` print processor, `IMF` data type and retained-job setting. It saves the print stream and verifies cleanup of the queue, port, driver and package. Physical printer output is a separate test. [Windows printer properties](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-printer)

The script checks that `M1136Imf` starts unregistered and validates the native processor DLL against the signed package. If driver installation leaves the processor unregistered, the script registers the verified DLL through the Spooler. If driver removal leaves the registration in place, the script verifies the same DLL before removing the registration through the Spooler. The receipt records the DLL architecture, digest and registration state after rollback. [Print processor installation and removal APIs](https://learn.microsoft.com/en-us/windows/win32/printdocs/printer-driver-installation-reference)

With print package 0.1.1.1 and the updated test media, add `-RequireProcessorCaps` to either queue command. The script queries `PrintProcCaps_RAW` and `PrintProcCaps_IMF` through the bound queue before sending the job and after completion. Each query checks the size request and both capability structures. Export the usual print evidence and add `--print-processor-caps` to the host verifier to require both observations. [GetPrinterData](https://learn.microsoft.com/en-us/windows/win32/printdocs/getprinterdata) · [Print processor capability dispatch](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/winsplp/nf-winsplp-getprintprocessorcapabilities)

Print package 0.1.1.0 associates the driver with M1136 Independent Language Monitor. The script checks the installed monitor and its status executable against the signed files and reads the queue's monitor association before and after the job. The default run disables bidirectional printing on the validation queue so the file port captures the processor's ZJS. The script checks removal of the monitor registration and both installed files after the test. [Printer INF monitor entries](https://learn.microsoft.com/en-us/windows-hardware/drivers/print/printer-inf-file-entries) · [Bidirectional printing](https://learn.microsoft.com/en-us/windows-hardware/drivers/print/language-monitors)

Run the bidirectional variant in a fresh guest snapshot or after exporting and moving the previous run's output directory. Both variants use the same fixed queue and file port.

~~~powershell
& D:\print\test_gdi_queue.ps1 -SignedDirectory C:\M1136-SignedPrint -EnableBidi
~~~

Export the usual print evidence files and add --print-bidi to the host verifier. This requires the enabled setting in both queue observations, the signed monitor and status program, verified rollback, and the default local file port's PJL startup and completion around the independently decoded ZJS. The file port does not exercise status replies from a USB printer.

## WIA

If the medium includes `D:\wia\com-probe`, run the standalone ABI probe from native Windows PowerShell before signing or connecting the scanner. It uses the system WIA dependencies, loads the matching candidate from a temporary directory, and checks class factory locks, interface lifetimes and unload decisions. The script leaves a receipt and logs in the new output directory. Export `wia-com-abi.json` and `wia-com.log`, then verify with `--wia-com-manifest "$media/wia/com-probe/probe-manifest.json"`. This test can run without a signed driver installation. [COM unload contract](https://learn.microsoft.com/en-us/windows/win32/api/combaseapi/nf-combaseapi-dllcanunloadnow)

```powershell
& D:\wia\com-probe\test_wia_com_abi.ps1 -OutputDirectory C:\M1136-Wia-Com
```

To check whether WDK Inf2Cat can generate the WIA catalog before provisioning a signing certificate, use `-CatalogOnly` with a fresh directory. The output contains the unsigned catalog and `unsigned-catalog.json` alongside the tool logs. The receipt records the input manifest, target list, staged members and catalog hash. Use the signed workflow for installation. [Microsoft Inf2Cat](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/inf2cat)

```powershell
& D:\wia\sign_catalog.ps1 -OutputDirectory C:\M1136-UnsignedCatalog -CatalogOnly
```

```powershell
& D:\wia\tools\infverif\infverif.exe /h /v D:\wia\driver\m1136wia.inf
& D:\wia\sign_catalog.ps1 -OutputDirectory C:\M1136-SignedWia -CertificateThumbprint $thumbprint
```

With one M1136 connected, set `$instanceId` to its actual `USB\VID_03F0&PID_042A&MI_02\...` scan-interface ID. Run the binding test from native Windows PowerShell with a new evidence directory.

```powershell
& D:\wia\test_wia_binding.ps1 -InstanceId $instanceId -SignedDirectory C:\M1136-SignedWia -OutputDirectory C:\M1136-Wia-Test
```

The scan interface can start with a healthy driver or with no selected INF and Device Manager problem code 28. The test exports the previous OEM scan driver when present, verifies the signed candidate, and reads the WIA flatbed properties from native and, on x64, 32-bit clients. Before and after running those clients, it records the same USB composite parent, the candidate's published INF and the `usbscan` service. It then removes the verified candidate and checks restoration of the original INF, status, problem code, service and parent. It also checks the other M1136 interfaces for changes. If Windows chooses a higher-ranked driver, the test records the failure. Save the receipt and PnP logs, plus the guest's `setupapi.dev.log`. Pass `--wia-usbscan` alongside `--wia-manifest` to require the new proof during host verification. [Microsoft Device Manager problem code 28](https://learn.microsoft.com/windows-hardware/drivers/install/cm-prob-failed-install) · [PnP parent property](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/devpkey-device-parent) · [PnP service property](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/devpkey-device-service)

If Windows leaves an originally healthy scan interface unbound after removing the candidate, the test waits for automatic restoration, then rescans the same USB parent once when the device and its other interfaces still match. On a rescan, include `pnputil-rescan.log` under the export name `wia-pnp-rescan.log`. Restoration still requires the original INF, driver service and device state. [PnPUtil device rescan](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/pnputil-command-syntax#scan-devices)

For the image test, place the non-sensitive test sheet on the platen before running the binding test with `-CaptureTestPage` and a new evidence directory. The native client requests one BMP at the candidate's default 75 dpi color setting. The 32-bit client on x64 only enumerates the flatbed. The receipt binds `wia-scan.bmp` to the native probe and the same installation and rollback run. [Microsoft WIA transfer method](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/wiaaut/-wiaaut-iitem-transfer)

```powershell
& D:\wia\test_wia_binding.ps1 -InstanceId $instanceId -SignedDirectory C:\M1136-SignedWia -OutputDirectory C:\M1136-Wia-Image -CaptureTestPage
```

For the asymmetric DPI test, use a new evidence directory and place the test markings within the first inch of the platen. The native client requests a one-inch square at 75 dpi horizontally and 150 dpi vertically. The host checks for a 75 × 150 color bitmap with these separate densities.

```powershell
& D:\wia\test_wia_binding.ps1 -InstanceId $instanceId -SignedDirectory C:\M1136-SignedWia -OutputDirectory C:\M1136-Wia-Axis -CaptureTestPage -CaptureAsymmetricDpi
```

For the RAW test, keep test markings within the first inch of the platen. The native WIA 2 client checks the BMP and RAW format entries, switches to RAW, reads back RGB, then selects BGR. It downloads one 75 × 75 page into an IStream, checks the RAW header and row padding, then switches back to BMP and checks the properties again. [Microsoft WIA 2 stream transfer](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/wia/-wia-transferring-image-data-in-wia2)

```powershell
& D:\wia\test_wia_binding.ps1 -InstanceId $instanceId -SignedDirectory C:\M1136-SignedWia -OutputDirectory C:\M1136-Wia-Raw -CaptureTestPage -CaptureRaw
```

For 1-bit line art and 8-bit grayscale RAW, use the same test page with a high-contrast mark in the first inch. Run each depth in its own evidence directory. The WIA client reads back the selected depth and single-channel layout before downloading, checks padding and unused line-art bits, then restores the BMP properties.

```powershell
& D:\wia\test_wia_binding.ps1 -InstanceId $instanceId -SignedDirectory C:\M1136-SignedWia -OutputDirectory C:\M1136-Wia-Raw1 -CaptureTestPage -CaptureRaw -RawDepth 1
& D:\wia\test_wia_binding.ps1 -InstanceId $instanceId -SignedDirectory C:\M1136-SignedWia -OutputDirectory C:\M1136-Wia-Raw8 -CaptureTestPage -CaptureRaw -RawDepth 8
```

Export each run's WIA receipt, operation logs and `wia-scan.raw` as a separate evidence bundle. Pass the corresponding `--wia-raw-depth 1` or `--wia-raw-depth 8` with `--wia-manifest` to verify the signed binding, rollback, depth and pixels.

To verify that the 0.2.0.1 image filter participates in the download, run the RAW tone profile on the same sheet. It sets brightness to 0 and contrast to −1000, validates every BGR sample against the near-mid-gray range, and checks that encoded bytes reach the app at the stream's end. It also reads back the restored contrast and BMP format. The host's `--wia-filter-tone` flag requires both the matching installed-filter hash and this capture evidence. [Microsoft WIA filter transfer callbacks](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wia_lh/nf-wia_lh-iwiatransfercallback-transfercallback)

```powershell
& D:\wia\test_wia_binding.ps1 -InstanceId $instanceId -SignedDirectory C:\M1136-SignedWia -OutputDirectory C:\M1136-Wia-Filter -CaptureTestPage -CaptureRaw -CaptureFilterTone
```

To check cancellation and recovery with the 0.2.0.2 filter, use the same sheet and keep a contrast mark inside the first inch. The client cancels the first download during buffered image encoding. It checks the cancellation result and the empty application stream, then downloads a complete RAW page from the same WIA flatbed object. Only the recovered page is saved. Export that page and its receipt, and pass `--wia-cancel-recovery` to the host verifier. [WIA stream transfer and callbacks](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/wia/-wia-transferring-image-data-in-wia2)

```powershell
& D:\wia\test_wia_binding.ps1 -InstanceId $instanceId -SignedDirectory C:\M1136-SignedWia -OutputDirectory C:\M1136-Wia-Recovery -CaptureTestPage -CaptureRaw -CaptureCancelRecovery
```

With the 0.2.0.8 minidriver, the skip profile returns `WIA_STATUS_SKIP_ITEM` on the first stream request. It checks that the download completes with no destination stream, no encoding progress, and zero reported bytes. It then saves the one-inch RAW page from a second download on the same flatbed object. Export the result from this run and pass `--wia-skip-recovery` with `--wia-manifest` to the host verifier. [WIA skip and cancellation results](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamindr_lh/nf-wiamindr_lh-iwiaminidrvtransfercallback-getnextstream)

```powershell
& D:\wia\test_wia_binding.ps1 -InstanceId $instanceId -SignedDirectory C:\M1136-SignedWia -OutputDirectory C:\M1136-Wia-Skip -CaptureTestPage -CaptureRaw -CaptureSkipRecovery
```

## TWAIN

The x86 and x64 probe directories each have an official TWAIN DSM 2.5.1 DLL beside the native probe. From the guest's elevated native Windows PowerShell console, run the probe with a new evidence directory.

```powershell
& D:\twain\test_twain_dsm.ps1 -OutputDirectory C:\M1136-Twain-Test
```

The script runs both architectures on an x64 guest and x86 on an x86 guest. It records the probe output, the binaries' hashes, and confirmation that the test data source was removed. The probe enumerates and opens the source, checks `CAP_XFERCOUNT=-1`, and closes both the source and DSM. The `twain` directory contains the candidate source ZIP and the DSM license. Real WIA and TWAIN image transfer requires a connected scanner and a non-sensitive test page.

To verify image transfer, place the test sheet on the platen and pass the M1136 scan interface's instance ID as `$instanceId`. The script requires one present M1136 scan interface with a healthy USBScan binding. It checks the bound INF and parent before and after acquisition. One native-architecture client acquires an RGB bitmap through DSM. The x86 client on x64 still runs the enumeration check. [Windows USB device class drivers](https://learn.microsoft.com/en-us/windows-hardware/drivers/usbcon/supported-usb-classes)

```powershell
& D:\twain\test_twain_dsm.ps1 -OutputDirectory C:\M1136-Twain-Image -CaptureTestPage -InstanceId $instanceId
```

## Export test evidence

With the guest off, attach the prepared `m1136-evidence.raw` as a separate writable disk. After boot, identify its `M1136LOG` FAT32 volume and assign its drive root to `$destination`. Set `$token` to the export token supplied by the host. Use a fresh run name and select the files produced in this run.

```powershell
$files = @{
    'print-capture.zjs' = 'C:\M1136-GDI-Lab\collated.zjs'
    'print-trace.log' = 'C:\M1136-GDI-Lab\gdi.log'
    'print-acceptance.json' = 'C:\M1136-GDI-Lab\acceptance.json'
    'print-signing.json' = 'C:\M1136-SignedPrint\verified-catalog.json'
    'print-pnp-add.log' = 'C:\M1136-GDI-Lab\pnputil-add.log'
    'print-pnp-delete.log' = 'C:\M1136-GDI-Lab\pnputil-delete.log'
    'wia-signing.json' = 'C:\M1136-SignedWia\verified-catalog.json'
    'test-signing.cer' = 'C:\M1136-Lab-Certificate\m1136-lab-signing.cer'
    'wia-acceptance.json' = 'C:\M1136-Wia-Test\wia-acceptance.json'
    'wia-pnp-add.log' = 'C:\M1136-Wia-Test\pnputil-add.log'
    'wia-pnp-delete.log' = 'C:\M1136-Wia-Test\pnputil-delete.log'
    'twain-acceptance.json' = 'C:\M1136-Twain-Test\twain-acceptance.json'
    'twain-x86.log' = 'C:\M1136-Twain-Test\twain-x86.log'
    'twain-x64.log' = 'C:\M1136-Twain-Test\twain-x64.log'
    'setupapi-dev.log' = "$env:SystemRoot\INF\setupapi.dev.log"
}
& D:\export_acceptance.ps1 -Destination $destination -Token $token -RunId 'lt-sc-01' -Files $files
```

The export manifest records missing inputs alongside hashes of copied files.

For a WIA image test, use the files from its evidence directory in the export mapping, including `wia-acceptance.json`, `pnputil-add.log` and `pnputil-delete.log`. Add `wia-scan.bmp` for either BMP profile or `wia-scan.raw` for RAW. Use a separate export for each profile.

For the TWAIN image test, use the TWAIN receipt and available logs from `C:\M1136-Twain-Image` and add `'twain-scan.bmp' = 'C:\M1136-Twain-Image\twain-scan.bmp'` to the export mapping.

After the test drivers have been removed, remove this run’s certificate before shutting down the guest. The public `.cer` stays in the run directory for evidence.

```powershell
& D:\lab_signing_certificate.ps1 -Action Remove -Directory C:\M1136-Lab-Certificate
```

Shut down the guest before opening the disk on the Mac. Mount it read-only and use the manifests from the exact acceptance medium used in the guest. The print check binds the exported certificate, signing receipt, queue rollback and job ID to the captured ZJS. It then decodes and compares the six pages. The WIA check verifies the binding, application probe results and rollback recorded by the guest. The TWAIN check uses `PACKAGE.json` and the adjacent DSM binaries to verify the exported probe and data source removal receipts.

```sh
python3 -m tools.verify_windows_evidence "$run_directory" --token "$token" \
  --gdi-decoder "$decoder" --print-manifest "$media/print/driver-manifest.json" --print-processor \
  --wia-manifest "$media/wia/driver-manifest.json" --twain-manifest "$media/twain/PACKAGE.json"
```

For an export containing a subset of the tests, use those tests' options. With no test-specific options, the verifier checks the file inventory and hashes. The GDI decoder is the independent JBIG executable described in the [GDI acceptance report](../print-spooler-gdi/REPORT.md).

For image acceptance, include `--wia-image` with `--wia-manifest`. The host verifies the signed binding and rollback, then independently checks the bitmap dimensions, 24-bit pixels and complete row data. Review the acquired page for legibility and test marks on the guest or from the read-only export.

Include `--twain-image` with `--twain-manifest` to require the native TWAIN bitmap and verify its pixels, digest and cleanup receipt.

See Microsoft’s guidance on the [test certificate stores](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/installing-test-certificates).

## EWS kernel catalog

Build one signing ISO per EWS target. Pass its cross-build directory as `--ews-build` to `build_media.py`, together with `--wdk`, `--sdk`, `--seven-zip`, and a fresh `--output` directory. Use the Windows 10 x64 ISO for the full x64 lab. Keep each Windows 7 or x86 package separate so Inf2Cat sees the matching INF, SYS and target setting. [EWS target builds](../ews-kernel-legacy/BUILD.md) · [Microsoft Inf2Cat](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/inf2cat)

From a Windows guest with the required .NET Framework runtime, run catalog generation from the mounted signing ISO. Adjust the drive letter to match the test guest.

```powershell
& D:\sign_catalog.ps1 -OutputDirectory C:\M1136-EwsCatalog -CatalogOnly
```

With the lab signing certificate already provisioned, use a second fresh output directory for the signed catalog.

```powershell
& D:\sign_catalog.ps1 -OutputDirectory C:\M1136-SignedEws -CertificateThumbprint $thumbprint
```

Preserve the build receipt, catalog, tool logs and `verified-catalog.json` for device-installation testing. The package checks use SignTool's Authenticode policy. Windows kernel trust and successful driver loading require separate evidence from the target OS. [Microsoft SignTool verification policies](https://learn.microsoft.com/en-us/windows/win32/seccrypto/signtool) · [Microsoft test signing](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/test-signing-driver-packages)

Use the matching architecture's `wdf-store` probe from `tools/build_wdf_path_win32.py` to check a freshly signed package in the guest's driver store before binding any devices. The probe stages only a new package, reads back the signed members, and removes the publication it created. Save the console output and exit code with the signing receipt. [Driver store probe and native results](../wdf-native/REPORT.md#驱动存储暂存与回滚)

```powershell
& D:\wdf-store-x64.exe C:\M1136-SignedEws\driver\m1136ews.inf m1136ews.cat m1136_ews_candidate.sys
```
