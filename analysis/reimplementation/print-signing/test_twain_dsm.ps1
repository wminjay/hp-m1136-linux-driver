# SPDX-License-Identifier: GPL-2.0-or-later
[CmdletBinding()]
param([Parameter(Mandatory = $true)][string] $OutputDirectory, [switch] $CaptureTestPage)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

function Test-TwainDsm([string] $Media, [string] $WindowsRoot, [string] $Output,
    [ValidateSet('x86','x64')][string] $GuestArchitecture, [bool] $Capture = $false) {
    $manifestPath = Join-Path $Media 'PACKAGE.json'
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    if ($manifest.schema -cne 'm1136-bound-twain-dsm-lab-v1' -or (Test-Path -LiteralPath $Output)) {
        throw 'Use the candidate package and a new evidence directory.'
    }
    $Output = (New-Item -Path $Output -ItemType Directory).FullName
    $installer = Join-Path $Media 'install_twain_source.ps1'
    $pass = 'PASS Independent M1136 capture, CAP_XFERCOUNT=-1, source and DSM closed'
    $architectures = if ($GuestArchitecture -ceq 'x64') { @('x86', 'x64') } else { @('x86') }
    $results = @()
    foreach ($arch in $Architectures) {
        $scan = $Capture -and $arch -ceq $GuestArchitecture
        $bitmap = Join-Path $Output 'twain-scan.bmp'
        $image = $null
        $bits = if ($arch -ceq 'x64') { 64 } else { 32 }
        $target = Join-Path $WindowsRoot "twain_$bits/m1136-independent"
        if (Test-Path -LiteralPath $target) { throw "The guest already contains the $arch M1136 data source." }
        $name = 'm1136-twain-dsm-probe.exe'
        $probe = Join-Path $Media "$arch/$name"
        $dsm = Join-Path $Media "$arch/TWAINDSM.dll"
        $probeHash = (Get-FileHash -LiteralPath $probe).Hash.ToLowerInvariant()
        $dsmHash = (Get-FileHash -LiteralPath $dsm).Hash.ToLowerInvariant()
        $probeEntry = $manifest.files.PSObject.Properties["$arch/$name"].Value
        $sourceEntry = $manifest.files.PSObject.Properties["$arch/m1136_twain_capture_partial.ds"].Value
        if ($probeHash -cne $probeEntry.sha256) { throw "The $arch probe differs from the package manifest." }

        $null = & $installer -Action Install -Architecture $arch
        try {
            $source = Join-Path $target 'm1136_twain_capture_partial.ds'
            $sourceHash = (Get-FileHash -LiteralPath $source).Hash.ToLowerInvariant()
            if ($sourceHash -cne $sourceEntry.sha256) { throw "The installed $arch source differs from the package." }
            $log = Join-Path $Output "twain-$arch.log"
            $previousCapture = $env:M1136_TWAIN_CAPTURE_PATH
            try {
                $imagePath = if ($scan) { $bitmap } else { $null }
                $env:M1136_TWAIN_CAPTURE_PATH = $imagePath
                $lines = @(& $probe)
                $code = $LASTEXITCODE
            } finally {
                $env:M1136_TWAIN_CAPTURE_PATH = $previousCapture
            }
            $lines | Set-Content -LiteralPath $log -Encoding ASCII
            $expected = if ($scan) { 'PASS Independent M1136 native BMP transfer, source and DSM closed' } else { $pass }
            if ($code -ne 0 -or $lines.Count -ne 1 -or $lines[0] -cne $expected) {
                throw "The $arch TWAIN probe failed with exit code $code. See $log."
            }
            if ($scan) {
                $saved = Get-Item -LiteralPath $bitmap
                if ($saved.Length -lt 54 -or $saved.Length -gt 16MB) { throw 'Unexpected TWAIN bitmap size.' }
                $image = [ordered]@{ format = 'BMP'; bytes = $saved.Length;
                    sha256 = (Get-FileHash -LiteralPath $bitmap).Hash.ToLowerInvariant() }
            }
        } finally {
            $null = & $installer -Action Remove -Architecture $arch
            if (Test-Path -LiteralPath $target) { throw "The $arch data source directory remains after removal." }
        }
        $result = [ordered]@{architecture = $arch; exit_code = $code; rollback_complete = $true;
            probe_sha256 = $probeHash; source_sha256 = $sourceHash; dsm_sha256 = $dsmHash}
        if ($image) { $result.image = $image }
        $results += $result
    }
    $receipt = [ordered]@{result = 'twain-enumeration-and-close-verified'; guest_architecture = $GuestArchitecture;
        package_manifest_sha256 = (Get-FileHash -LiteralPath $manifestPath).Hash.ToLowerInvariant(); probes = $results}
    $json = $receipt | ConvertTo-Json -Depth 4
    $json | Set-Content -LiteralPath (Join-Path $Output 'twain-acceptance.json') -Encoding ASCII
    $json
}

if ($MyInvocation.InvocationName -ne '.') {
    if ($env:OS -ne 'Windows_NT' -or $env:PROCESSOR_ARCHITECTURE -notin @('AMD64','x86') -or
        ([Environment]::Is64BitOperatingSystem -and -not [Environment]::Is64BitProcess)) {
        throw 'Run this test from native Windows PowerShell in the guest console.'
    }
    $guestArchitecture = if ([Environment]::Is64BitOperatingSystem) { 'x64' } else { 'x86' }
    Test-TwainDsm $PSScriptRoot $env:windir $OutputDirectory $guestArchitecture $CaptureTestPage.IsPresent
}
