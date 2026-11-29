# SPDX-License-Identifier: GPL-2.0-or-later
[CmdletBinding()]
param([Parameter(Mandatory = $true)][string] $OutputDirectory)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

function Invoke-WiaComAbi([string] $Media, [string] $Output, [string] $Architecture) {
    if ($Architecture -cnotin @('x86', 'x64')) { throw 'Expected native Windows x86 or x64.' }
    if (Test-Path -LiteralPath $Output) { throw 'Choose a new WIA COM evidence directory.' }
    $manifestPath = Join-Path $Media 'probe-manifest.json'
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    $wia = Split-Path -Parent $Media
    $package = Join-Path $wia 'driver-manifest.json'
    $dll = 'm1136_wia2_com_partial.dll'
    $exe = 'test-wia-com.exe'
    $drivers = Get-Content -LiteralPath $package -Raw | ConvertFrom-Json
    $driver = $drivers.files."$Architecture/$dll"
    $probe = $manifest.probes.$Architecture
    if ($manifest.schema -cne 'm1136-wia-com-probe-v1' -or $driver.sha256 -cne $probe.driver_sha256 -or
        $manifest.source_manifest_sha256 -ne (Get-FileHash -LiteralPath $package).Hash) {
        throw 'The probe manifest does not match the WIA package.'
    }

    $sourceDriver = Join-Path $wia "driver/$Architecture/$dll"
    $sourceExe = Join-Path $Media "$Architecture/$exe"
    $Output = (New-Item -Path $Output -ItemType Directory).FullName
    $work = (New-Item -Path (Join-Path $Output 'probe') -ItemType Directory).FullName
    $copyDriver = Join-Path $work $dll
    $copyExe = Join-Path $work $exe
    $log = Join-Path $Output 'wia-com.log'
    $row = [ordered]@{ result = 'wia-com-abi-incomplete'; architecture = $Architecture;
        manifest_sha256 = (Get-FileHash -LiteralPath $manifestPath).Hash.ToLowerInvariant();
        probe_sha256 = $null; driver_sha256 = $null; exit_code = $null; cleanup_complete = $false }
    try {
        Copy-Item -LiteralPath $sourceDriver -Destination $copyDriver
        Copy-Item -LiteralPath $sourceExe -Destination $copyExe
        $row.driver_sha256 = (Get-FileHash -LiteralPath $copyDriver).Hash.ToLowerInvariant()
        $row.probe_sha256 = (Get-FileHash -LiteralPath $copyExe).Hash.ToLowerInvariant()
        if ($row.driver_sha256 -cne $probe.driver_sha256 -or $row.probe_sha256 -cne $probe.probe_sha256) {
            throw 'The staged WIA COM binaries do not match the medium.'
        }
        $process = Start-Process -FilePath $copyExe -WorkingDirectory $work -PassThru -RedirectStandardOutput $log `
            -RedirectStandardError (Join-Path $Output 'wia-com.stderr.log')
        if (-not $process.WaitForExit(30000)) {
            $process.Kill()
            $process.WaitForExit()
            throw 'The WIA COM probe exceeded its timeout.'
        }
        $row.exit_code = $process.ExitCode
        $lines = @(Get-Content -LiteralPath $log)
        if ($row.exit_code -ne 0 -or $lines.Count -ne 1 -or $lines[0] -cne '{"result":"passed","profile":"partial-wia-com-abi"}') {
            throw "WIA COM ABI probe did not pass ($($row.exit_code))."
        }
        $row.result = 'wia-com-abi-verified'
    } finally {
        try {
            [IO.File]::Delete($copyExe)
            [IO.File]::Delete($copyDriver)
            [IO.Directory]::Delete($work)
            $row.cleanup_complete = $true
        } finally {
            $row | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Output 'wia-com-abi.json') -Encoding ASCII
        }
    }
    $row | ConvertTo-Json
}

if ($MyInvocation.InvocationName -ne '.') {
    if ([Environment]::Is64BitOperatingSystem -and -not [Environment]::Is64BitProcess) { throw 'Run from native Windows PowerShell.' }
    $architecture = switch ($env:PROCESSOR_ARCHITECTURE) { 'x86' { 'x86' } 'AMD64' { 'x64' } default { '' } }
    Invoke-WiaComAbi $PSScriptRoot $OutputDirectory $architecture
}
