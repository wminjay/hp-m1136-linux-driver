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

The GDI script tests the Windows Spooler with a file port. It saves the generated print stream and attempts to remove the test resources before returning. Physical printer output is a separate test.

## WIA

```powershell
& D:\wia\tools\infverif\infverif.exe /h /v D:\wia\driver\m1136wia.inf
& D:\wia\sign_catalog.ps1 -OutputDirectory C:\M1136-SignedWia -CertificateThumbprint $thumbprint
```

With one M1136 connected, set `$instanceId` to its actual `USB\VID_03F0&PID_042A&MI_02\...` scan-interface ID. Run the binding test from native Windows PowerShell with a new evidence directory.

```powershell
& D:\wia\test_wia_binding.ps1 -InstanceId $instanceId -SignedDirectory C:\M1136-SignedWia -OutputDirectory C:\M1136-Wia-Test
```

The test exports the previous OEM scan driver if applicable, verifies the signed candidate, checks that Windows bound it to the selected interface, and reads the WIA flatbed properties from native and, on x64, 32-bit clients. It then removes the verified candidate and checks that the previous binding and other M1136 interfaces are restored. If Windows chooses a higher-ranked driver, the test records the failure. Save the receipt and PnP logs, plus the guest's `setupapi.dev.log`. Scans that produce images require a separate test.

## TWAIN

The x86 and x64 probe directories each have an official TWAIN DSM 2.5.1 DLL beside the native probe. The app-local DLL allows an enumeration test without installing a system-wide DSM. On x64, run both sequences from an elevated PowerShell prompt.

```powershell
foreach ($arch in @('x86', 'x64')) {
    $sourceDir = if ($arch -eq 'x64') { 'twain_64' } else { 'twain_32' }
    if (Test-Path (Join-Path $env:windir "$sourceDir\m1136-independent")) {
        throw "The guest already contains the M1136 $arch data source"
    }
    & D:\twain\install_twain_source.ps1 -Action Install -Architecture $arch
    try {
        & "D:\twain\$arch\m1136-twain-dsm-probe.exe"
        if ($LASTEXITCODE -ne 0) { throw "TWAIN $arch probe failed: $LASTEXITCODE" }
    } finally {
        & D:\twain\install_twain_source.ps1 -Action Remove -Architecture $arch
    }
}
```

On an x86 guest, use `@('x86')`. The probe enumerates the data source and checks `CAP_XFERCOUNT`. The `twain` directory contains the candidate source ZIP and the DSM license. Real WIA and TWAIN image transfer requires a connected scanner and a non-sensitive test page.

## Export test evidence

With the guest off, attach the prepared `m1136-evidence.raw` as a separate writable disk. After boot, identify its `M1136LOG` FAT32 volume and assign its drive root to `$destination`. Set `$token` to the export token supplied by the host. Use a fresh run name and select the files produced in this run.

```powershell
$files = @{
    'print-capture.zjs' = 'C:\M1136-GDI-Lab\collated.zjs'
    'print-trace.log' = 'C:\M1136-GDI-Lab\gdi.log'
    'print-acceptance.json' = 'C:\M1136-GDI-Lab\acceptance.json'
    'print-signing.json' = 'C:\M1136-SignedPrint\verified-catalog.json'
    'wia-signing.json' = 'C:\M1136-SignedWia\verified-catalog.json'
    'test-signing.cer' = 'C:\M1136-Lab-Certificate\m1136-lab-signing.cer'
    'wia-acceptance.json' = 'C:\M1136-Wia-Test\wia-acceptance.json'
    'wia-pnp-add.log' = 'C:\M1136-Wia-Test\pnputil-add.log'
    'wia-pnp-delete.log' = 'C:\M1136-Wia-Test\pnputil-delete.log'
    'setupapi-dev.log' = "$env:SystemRoot\INF\setupapi.dev.log"
}
& D:\export_acceptance.ps1 -Destination $destination -Token $token -RunId 'lt-sc-01' -Files $files
```

The export manifest records missing inputs alongside hashes of copied files.

After the test drivers have been removed, remove this run’s certificate before shutting down the guest. The public `.cer` stays in the run directory for evidence.

```powershell
& D:\lab_signing_certificate.ps1 -Action Remove -Directory C:\M1136-Lab-Certificate
```

Shut down the guest before opening the disk on the Mac. Mount it read-only and use the source manifests from the exact acceptance medium used in the guest. The print check binds the exported certificate, signing receipt, queue rollback and job ID to the captured ZJS. It then decodes and compares the six pages. The WIA check verifies the binding, application probe results and rollback recorded by the guest.

```sh
python3 -m tools.verify_windows_evidence "$run_directory" --token "$token" \
  --gdi-decoder "$decoder" --print-manifest "$media/print/driver-manifest.json" \
  --wia-manifest "$media/wia/driver-manifest.json"
```

For an export containing just the print or just the WIA test, use the options for that test. With no test-specific options, the verifier checks the file inventory and hashes. The GDI decoder is the independent JBIG executable described in the [GDI acceptance report](../print-spooler-gdi/REPORT.md).

See Microsoft’s guidance on the [test certificate stores](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/installing-test-certificates).
