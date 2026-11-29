# M1136 Windows acceptance medium

Mount `m1136-windows-acceptance.iso` in the dedicated Windows 10 LTSC test guest. The examples use `D:\` for the mounted drive. Use an elevated Windows PowerShell prompt for driver staging, signing, and cleanup. Take a guest snapshot before installing drivers. Keep each test's logs on the guest disk.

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

For device binding, save the existing driver for the exact `USB\VID_03F0&PID_042A&MI_02\...` scan interface, stage the signed WIA INF, and record the published `oemNN.inf` assigned by Windows. After checking the binding, run `D:\wia\probe_wia.ps1 -InstanceId $instanceId -PublishedInf $publishedInf` using native Windows PowerShell and, on x64, also from 32-bit Windows PowerShell. Use the actual instance and published INF returned by the guest. The probe checks WIA enumeration and flatbed properties. Save the binding and SetupAPI evidence with the WIA results, then remove the test driver and verify the previous binding is restored.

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
