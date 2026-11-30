# SPDX-License-Identifier: GPL-2.0-or-later
# Exercise the signed WIA candidate on one M1136 in an isolated Windows guest.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][ValidatePattern('\AUSB\\VID_03F0&PID_042A&MI_02\\[0-9A-Z&_-]+\z')][string] $InstanceId,
    [Parameter(Mandatory = $true)][string] $SignedDirectory,
    [Parameter(Mandatory = $true)][string] $OutputDirectory,
    [switch] $CaptureTestPage,
    [switch] $CaptureAsymmetricDpi,
    [switch] $CaptureRaw,
    [switch] $CaptureFilterTone,
    [switch] $CaptureCancelRecovery,
    [switch] $CaptureSkipRecovery,
    [ValidateSet(1, 8, 24)][int] $RawDepth = 24
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

function Read-SignedWia([string] $Directory, [string] $Media) {
    $manifestPath = Join-Path $Media 'driver-manifest.json'
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    $receipt = Get-Content -LiteralPath (Join-Path $Directory 'verified-catalog.json') -Raw | ConvertFrom-Json
    $members = @('m1136wia.inf', 'x86/m1136_wia2_com_partial.dll', 'x64/m1136_wia2_com_partial.dll')
    $withFilter = $null -ne $manifest.PSObject.Properties['filter_DLLs']
    if ($withFilter) {
        $members += @('x86/m1136_image_filter_partial.dll', 'x64/m1136_image_filter_partial.dll')
    }
    if ($manifest.result -ne 'unsigned-desktop-WIA-candidate-not-installed' -or
        $receipt.catalog -ne 'm1136wia.cat' -or
        $receipt.source_manifest_sha256 -ne (Get-FileHash -LiteralPath $manifestPath).Hash -or
        (Compare-Object $members @($receipt.verified_members) -CaseSensitive)) {
        throw 'Expected a signing receipt for the WIA candidate on this medium.'
    }
    $driver = Join-Path $Directory 'driver'
    if ((Get-FileHash -LiteralPath (Join-Path $driver $receipt.catalog)).Hash -ne $receipt.catalog_sha256) {
        throw 'Signed WIA catalog differs from the signing receipt.'
    }
    foreach ($member in $members) {
        if ((Get-FileHash -LiteralPath (Join-Path $driver $member)).Hash -ne $manifest.files.PSObject.Properties[$member].Value.sha256) {
            throw "Signed WIA member differs from the manifest: $member"
        }
    }
    return @{path = Join-Path $driver 'm1136wia.inf'; hash = $manifest.files.'m1136wia.inf'.sha256;
        catalogHash = $receipt.catalog_sha256; withFilter = $withFilter}
}

function Get-WiaPackages {
    Get-WindowsDriver -Online | Where-Object { [IO.Path]::GetFileName($_.OriginalFileName) -eq 'm1136wia.inf' }
}

function Get-M1136Bindings([string] $Target) {
    $rows = @(foreach ($device in (Get-PnpDevice -PresentOnly | Where-Object {
        $_.InstanceId -match '\AUSB\\VID_03F0&PID_042A&MI_0[012]\\'
    })) {
        $properties = @{}
        foreach ($property in (Get-PnpDeviceProperty -InstanceId $device.InstanceId)) {
            $properties[$property.KeyName] = $property.Data
        }
        if (-not $properties.Count) { throw "Missing PnP properties for $($device.InstanceId)." }
        [pscustomobject]@{
            Instance = $device.InstanceId
            Inf = [string]$properties['DEVPKEY_Device_DriverInfPath']
            Status = [string]$device.Status
            Problem = $properties['DEVPKEY_Device_ProblemCode']
            Parent = ([string]$properties['DEVPKEY_Device_Parent']).ToUpperInvariant()
            Service = ([string]$properties['DEVPKEY_Device_Service']).ToLowerInvariant()
        }
    })
    $scan = @($rows | Where-Object Instance -match '&MI_02\\')
    if ($scan.Count -ne 1 -or $scan[0].Instance -ne $Target) { throw 'Expected exactly one present M1136 scan interface.' }
    return @{ scan = $scan[0]; peers = @($rows | Where-Object Instance -ne $Target | Sort-Object Instance) }
}

function Test-SameM1136Scan($Actual, $Expected) {
    $Actual.Inf -eq $Expected.Inf -and $Actual.Status -eq $Expected.Status -and
        $Actual.Problem -eq $Expected.Problem -and $Actual.Parent -ceq $Expected.Parent -and
        $Actual.Service -ceq $Expected.Service
}

function Test-UnboundM1136Scan($Scan) {
    $Scan.Inf -eq '' -and $Scan.Status -in @('Error','Unknown','Degraded') -and $Scan.Problem -eq 28
}

function Wait-M1136Bindings([string] $Target, $ExpectedScan) {
    $clock = [Diagnostics.Stopwatch]::StartNew()
    while ($true) {
        try {
            $state = Get-M1136Bindings $Target
            if ($null -eq $ExpectedScan -or $clock.Elapsed.TotalSeconds -ge 10 -or
                (Test-SameM1136Scan $state.scan $ExpectedScan)) { return $state }
        }
        catch {
            if ($clock.Elapsed.TotalSeconds -ge 10) { throw }
        }
        Start-Sleep -Milliseconds 500
    }
}

function Get-WiaUsbscanEvidence($Binding, [string] $Parent, [string] $PublishedInf, [string] $PeerBaseline) {
    $scan = $Binding.scan
    if ($scan.Inf -ne $PublishedInf -or $scan.Status -ne 'OK' -or $null -eq $scan.Problem -or
        $scan.Problem -ne 0 -or $scan.Parent -cne $Parent -or $scan.Service -cne 'usbscan' -or
        (ConvertTo-Json -InputObject $Binding.peers -Compress) -cne $PeerBaseline) {
        throw 'Expected the WIA package to bind usbscan to the original scan interface with unchanged peers.'
    }
    [ordered]@{ instance_id = $scan.Instance.ToUpperInvariant(); parent_id = $scan.Parent; status = 'OK';
        problem = $scan.Problem; service = $scan.Service; published_inf = $scan.Inf.ToLowerInvariant() }
}

function Invoke-WiaPnP([string] $Log, [string[]] $Arguments) {
    $messages = & pnputil.exe @Arguments
    $code = $LASTEXITCODE
    $messages | Set-Content -LiteralPath $Log
    return $code
}

function Test-WiaRemnants {
    (Test-Path -LiteralPath 'Registry::HKEY_LOCAL_MACHINE\SOFTWARE\Classes\CLSID\{E58A949C-F7CB-4450-8420-B3FBF851060A}') -or
    (Test-Path -LiteralPath 'Registry::HKEY_LOCAL_MACHINE\SOFTWARE\Classes\CLSID\{0820FCB8-4B73-4D18-B73C-C62F6B5410EC}') -or
    (Test-Path -LiteralPath 'Registry::HKEY_LOCAL_MACHINE\SOFTWARE\Classes\CLSID\{00B742F5-6492-4CA3-89AB-533103ED2103}\shellex\ImageProcessingFilter\{0820FCB8-4B73-4D18-B73C-C62F6B5410EC}') -or
    (Test-Path -LiteralPath (Join-Path $env:SystemRoot 'System32\m1136_wia2_com_partial.dll')) -or
    (Test-Path -LiteralPath (Join-Path $env:SystemRoot 'System32\m1136_image_filter_partial.dll'))
}

function Invoke-WiaProbe([string] $Media, [string] $Target, [string] $Inf, [string] $CapturePath, [bool] $Asymmetric,
    [bool] $Raw = $false, [bool] $FilterTone = $false, [bool] $CancelRecovery = $false, [bool] $SkipRecovery = $false, [int] $Depth = 24) {
    $scriptPath = Join-Path $Media 'probe_wia.ps1'
    $arguments = @{ InstanceId = $Target; PublishedInf = $Inf }
    if ($CapturePath) { $arguments.CaptureTestPagePath = $CapturePath }
    if ($Asymmetric) { $arguments.CaptureAsymmetricDpi = $true }
    if ($Raw) { $arguments.CaptureRaw = $true; $arguments.RawDepth = $Depth }
    if ($FilterTone) { $arguments.CaptureFilterTone = $true }
    if ($CancelRecovery) { $arguments.CaptureCancelRecovery = $true }
    if ($SkipRecovery) { $arguments.CaptureSkipRecovery = $true }
    $native = & $scriptPath @arguments | ConvertFrom-Json
    $results = @($native)
    if ([Environment]::Is64BitOperatingSystem) {
        $powershell32 = Join-Path $env:SystemRoot 'SysWOW64\WindowsPowerShell\v1.0\powershell.exe'
        $response = & $powershell32 -NoProfile -NonInteractive -File $scriptPath -InstanceId $Target -PublishedInf $Inf
        if ($LASTEXITCODE -ne 0) { throw "The 32-bit WIA probe exited with $LASTEXITCODE." }
        $wow64 = $response | ConvertFrom-Json
        if ($native.client_bitness -ne 64 -or $wow64.client_bitness -ne 32 -or
            $native.native_dll_sha256 -ne $wow64.native_dll_sha256) { throw 'The WIA probe architectures or hashes differ.' }
        $nativeFilter = $native.PSObject.Properties['native_filter_dll_sha256']
        $wow64Filter = $wow64.PSObject.Properties['native_filter_dll_sha256']
        if (($null -eq $nativeFilter) -ne ($null -eq $wow64Filter) -or
            ($null -ne $nativeFilter -and $nativeFilter.Value -ne $wow64Filter.Value)) {
            throw 'The WIA probes reported different native image filters.'
        }
        $results += $wow64
    }
    foreach ($result in $results) {
        if ($result.result -ne 'wia-flatbed-enumerated' -or $result.instance_id -ne $Target -or
            $result.published_inf -ne $Inf) { throw 'Unexpected WIA application probe result.' }
    }
    $results
}

function Invoke-WiaAcceptance([string] $Target, [string] $Signed, [string] $Output, [string] $Media, [bool] $Capture = $false,
    [bool] $Asymmetric = $false, [bool] $Raw = $false, [bool] $FilterTone = $false, [bool] $CancelRecovery = $false,
    [bool] $SkipRecovery = $false, [int] $Depth = 24) {
    if (($Asymmetric -or $Raw) -and -not $Capture) { throw 'The selected profile requires -CaptureTestPage.' }
    if ($Asymmetric -and $Raw) { throw 'Choose one WIA capture profile.' }
    if ($Depth -ne 24 -and (-not $Raw -or $FilterTone -or $CancelRecovery -or $SkipRecovery)) {
        throw 'Single-channel RAW depth requires its own RAW capture profile.'
    }
    if ($FilterTone -and -not $Raw) { throw 'The filter tone profile requires -CaptureRaw.' }
    if ($CancelRecovery -and (-not $Raw -or $FilterTone)) { throw 'Cancel recovery requires its own RAW capture profile.' }
    if ($SkipRecovery -and (-not $Raw -or $FilterTone -or $CancelRecovery)) { throw 'Skip recovery requires its own RAW capture profile.' }
    if (Test-Path -LiteralPath $Output) { throw 'Choose a new WIA evidence directory.' }
    $inputFiles = Read-SignedWia $Signed $Media
    if (($FilterTone -or $CancelRecovery -or $SkipRecovery) -and -not $inputFiles.withFilter) { throw 'Select the WIA candidate with an image filter.' }
    $before = Get-M1136Bindings $Target
    $previous = $before.scan.Inf
    $healthy = $before.scan.Status -eq 'OK' -and $previous -match '\A[A-Z0-9_.-]+\.inf\z' -and
        ($null -eq $before.scan.Problem -or $before.scan.Problem -eq 0)
    $unbound = Test-UnboundM1136Scan $before.scan
    if ($before.scan.Parent -cnotmatch '\AUSB\\VID_03F0&PID_042A\\[0-9A-Z&_-]+\z') {
        throw 'Expected the M1136 scan interface to have its USB composite parent.'
    }
    if (-not ($healthy -or $unbound) -or @(Get-WiaPackages).Count -or (Test-WiaRemnants)) {
        throw 'Expected a healthy scan driver or an unbound scan interface with PnP problem 28, and an unused candidate.'
    }
    $peerBaseline = ConvertTo-Json -InputObject $before.peers -Compress
    $Output = (New-Item -Path $Output -ItemType Directory).FullName
    $row = [ordered]@{ result = 'wia-acceptance-incomplete'; instance_id = $Target; previous_inf = $previous;
        previous_status = $before.scan.Status; previous_problem = $before.scan.Problem;
        previous_parent = $before.scan.Parent; previous_service = $before.scan.Service;
        published_inf = $null; peers_before = $before.peers; rollback_complete = $false }
    $attempted = $false
    $published = $null
    try {
        if ($previous -match '\Aoem[0-9]+\.inf\z') {
            $backup = (New-Item -Path (Join-Path $Output 'previous-driver') -ItemType Directory).FullName
            $backupLog = Join-Path $Output 'pnputil-export.log'
            if ((Invoke-WiaPnP $backupLog @('/export-driver', $previous, $backup)) -ne 0 -or
                -not @(Get-ChildItem -LiteralPath $backup -Recurse -File -Filter '*.inf').Count) {
                throw 'The previous OEM driver could not be backed up.'
            }
        }
        $attempted = $true
        $code = Invoke-WiaPnP (Join-Path $Output 'pnputil-add.log') @('/add-driver', $inputFiles.path, '/install')
        $packages = @(Get-WiaPackages)
        if ($packages.Count -eq 1 -and $packages[0].Driver -match '\Aoem[0-9]+\.inf\z') {
            $storeInf = $packages[0].OriginalFileName
            $storeCatalog = Join-Path (Split-Path -Parent $storeInf) 'm1136wia.cat'
            if ((Get-FileHash -LiteralPath $storeInf).Hash -eq $inputFiles.hash -and
                (Get-FileHash -LiteralPath $storeCatalog).Hash -eq $inputFiles.catalogHash) {
                $published = $packages[0].Driver
                $row.published_inf = $published
            }
        }
        if ($code -ne 0 -or -not $published) {
            throw "WIA staging did not produce the requested package ($code)."
        }
        $row.usbscan = [ordered]@{ before = (Get-WiaUsbscanEvidence (Wait-M1136Bindings $Target) $before.scan.Parent $published $peerBaseline) }
        $capturePath = if ($Capture) {
            if ($Raw) { Join-Path $Output 'wia-scan.raw' } else { Join-Path $Output 'wia-scan.bmp' }
        } else { '' }
        $row.probes = @(Invoke-WiaProbe $Media $Target $published $capturePath $Asymmetric $Raw $FilterTone $CancelRecovery $SkipRecovery $Depth)
        $row.usbscan.after = Get-WiaUsbscanEvidence (Wait-M1136Bindings $Target) $before.scan.Parent $published $peerBaseline
        if ($Capture -and ($null -eq $row.probes[0].PSObject.Properties['image'])) {
            throw 'The native WIA probe did not record an image transfer.'
        }
        if ($Asymmetric -and ($null -eq $row.probes[0].PSObject.Properties['capture_profile'] -or
            $row.probes[0].capture_profile -cne 'one-inch-75x150')) {
            throw 'The native WIA probe did not record the asymmetric DPI profile.'
        }
        if ($Raw) {
            $profile = if ($Depth -ne 24) { "one-inch-raw-gray-$Depth" }
                elseif ($FilterTone) { 'one-inch-raw-bgr-filter-tone' }
                elseif ($CancelRecovery) { 'one-inch-raw-bgr-cancel-recovery' }
                elseif ($SkipRecovery) { 'one-inch-raw-bgr-skip-recovery' } else { 'one-inch-raw-bgr' }
            if ($null -eq $row.probes[0].PSObject.Properties['capture_profile'] -or $row.probes[0].capture_profile -cne $profile) {
                throw 'The native WIA probe did not record the requested RAW profile.'
            }
            if ($SkipRecovery -and $null -eq $row.probes[0].PSObject.Properties['skip_recovery']) {
                throw 'The native WIA probe did not record the skipped item and retry.'
            }
        }
        $row.result = 'wia-binding-and-flatbed-verified'
    } catch {
        $row.test_error = $_.Exception.Message
    } finally {
        try {
            $removedActive = $false
            if ($attempted -and $published) {
                $current = Wait-M1136Bindings $Target
                if ((ConvertTo-Json -InputObject $current.peers -Compress) -cne $peerBaseline -or
                    $current.scan.Parent -cne $before.scan.Parent -or
                    $current.scan.Inf -notin @($previous, $published, '')) {
                    throw 'An unexpected device binding appeared during WIA acceptance.'
                }
                $remove = @('/delete-driver', $published)
                if ($current.scan.Inf -eq $published) { $remove += '/uninstall' }
                $code = Invoke-WiaPnP (Join-Path $Output 'pnputil-delete.log') $remove
                if ($code -ne 0) { throw "PnP did not remove the candidate ($code)." }
                $removedActive = $current.scan.Inf -eq $published
            }
            $after = Wait-M1136Bindings $Target $before.scan
            if ($healthy -and $removedActive -and (Test-UnboundM1136Scan $after.scan) -and
                $after.scan.Parent -ceq $before.scan.Parent -and
                (ConvertTo-Json -InputObject $after.peers -Compress) -ceq $peerBaseline -and
                -not @(Get-WiaPackages).Count -and -not (Test-WiaRemnants)) {
                $row.rollback_rescan_exit_code = Invoke-WiaPnP (Join-Path $Output 'pnputil-rescan.log') @(
                    '/scan-devices', '/instanceid', $before.scan.Parent)
                $after = Wait-M1136Bindings $Target $before.scan
            }
            $row.restored_inf = $after.scan.Inf
            $row.restored_status = $after.scan.Status
            $row.restored_problem = $after.scan.Problem
            $row.restored_parent = $after.scan.Parent
            $row.restored_service = $after.scan.Service
            $row.peers_after = $after.peers
            if ($row.Contains('rollback_rescan_exit_code') -and $row.rollback_rescan_exit_code -ne 0) {
                throw "PnP did not rescan the M1136 parent ($($row.rollback_rescan_exit_code))."
            }
            if (-not (Test-SameM1136Scan $after.scan $before.scan) -or
                (ConvertTo-Json -InputObject $after.peers -Compress) -cne $peerBaseline -or
                @(Get-WiaPackages).Count -or (Test-WiaRemnants)) {
                throw 'The previous bindings or candidate cleanup could not be verified.'
            }
            $row.rollback_complete = $true
        } catch {
            $row.rollback_error = $_.Exception.Message
        }
        $row | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $Output 'wia-acceptance.json') -Encoding UTF8
    }
    if ($row.result -ne 'wia-binding-and-flatbed-verified' -or -not $row.rollback_complete) {
        throw 'WIA acceptance failed. See wia-acceptance.json and the PnP logs.'
    }
    $row | ConvertTo-Json -Depth 6
}

if ($MyInvocation.InvocationName -ne '.') {
    if ([Environment]::Is64BitOperatingSystem -and -not [Environment]::Is64BitProcess) { throw 'Run from native Windows PowerShell.' }
    Invoke-WiaAcceptance $InstanceId $SignedDirectory $OutputDirectory $PSScriptRoot $CaptureTestPage.IsPresent `
        $CaptureAsymmetricDpi.IsPresent $CaptureRaw.IsPresent $CaptureFilterTone.IsPresent $CaptureCancelRecovery.IsPresent `
        $CaptureSkipRecovery.IsPresent $RawDepth
}
