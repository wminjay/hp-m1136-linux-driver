# SPDX-License-Identifier: GPL-2.0-or-later
# WIA application acceptance after driver installation.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('\AUSB\\VID_03F0&PID_042A&MI_02\\[0-9A-Z&_-]+\z')]
    [string] $InstanceId,

    [Parameter(Mandatory = $true)]
    [ValidatePattern('\Aoem[0-9]+\.inf\z')]
    [string] $PublishedInf,

    [string] $CaptureTestPagePath,
    [switch] $CaptureAsymmetricDpi,
    [switch] $CaptureRaw,
    [switch] $CaptureFilterTone,
    [switch] $CaptureCancelRecovery,
    [switch] $CaptureSkipRecovery,
    [ValidateSet(1, 8, 24)][int] $RawDepth = 24
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

function Get-WiaProperty($Item, [int] $Id) {
    foreach ($property in $Item.Properties) {
        if ([int]$property.PropertyID -eq $Id) { return $property.Value }
    }
    return $null
}

function Set-WiaProperty($Item, [int] $Id, [int] $Value) {
    foreach ($property in $Item.Properties) {
        if ([int]$property.PropertyID -eq $Id) {
            $property.Value = $Value
            return
        }
    }
    throw "Missing WIA property: $Id"
}

function Get-FlatbedProperties($Manager, [string] $Target, [string] $CapturePath, [bool] $Asymmetric = $false,
    [bool] $Raw = $false, [bool] $FilterTone = $false, [bool] $CancelRecovery = $false, [bool] $SkipRecovery = $false, [int] $Depth = 24) {
    if (($Asymmetric -or $Raw) -and -not $CapturePath) { throw 'The selected profile requires a capture output path.' }
    if ($Asymmetric -and $Raw) { throw 'Choose one WIA capture profile.' }
    if ($Depth -ne 24 -and (-not $Raw -or $FilterTone -or $CancelRecovery -or $SkipRecovery)) {
        throw 'Single-channel RAW depth requires its own RAW capture profile.'
    }
    if ($FilterTone -and -not $Raw) { throw 'The filter tone profile requires RAW capture.' }
    if ($CancelRecovery -and (-not $Raw -or $FilterTone)) { throw 'Cancel recovery requires its own RAW capture profile.' }
    if ($SkipRecovery -and (-not $Raw -or $FilterTone -or $CancelRecovery)) { throw 'Skip recovery requires its own RAW capture profile.' }
    $matches = @(foreach ($info in $Manager.DeviceInfos) {
        # WIA_DIP_PNP_ID identifies the exact USB interface instance.
        if ([int]$info.Type -eq 1 -and (Get-WiaProperty $info 16) -eq $Target) { $info }
    })
    if ($matches.Count -ne 1) { throw 'WIA did not enumerate exactly one matching scanner.' }
    if ($Raw) {
        if (Test-Path -LiteralPath $CapturePath) { throw 'Choose a fresh WIA RAW output path.' }
        if (-not ('WiaRawProbe' -as [type])) { Add-Type -Path (Join-Path $PSScriptRoot 'WiaRawProbe.cs') }
        $datatype = if ($Depth -eq 24) { 7 } else { 2 }
        $channels = @(if ($Depth -eq 24) { 8; 8; 8 } else { $Depth })
        $rowBytes = 4 * [int][Math]::Ceiling(75 * $Depth / 32)
        $tone = $null
        $recovery = $null
        if ($Depth -ne 24) {
            [byte[]] $page = [WiaRawProbe]::CaptureGray([string]$matches[0].DeviceID, $Depth)
        } elseif ($FilterTone) {
            $tone = [WiaRawProbe]::CaptureTone([string]$matches[0].DeviceID)
            [byte[]] $page = $tone.Page
        } elseif ($CancelRecovery) {
            $recovery = [WiaRawProbe]::CaptureAfterCancellation([string]$matches[0].DeviceID)
            [byte[]] $page = $recovery.Page
        } elseif ($SkipRecovery) {
            $recovery = [WiaRawProbe]::CaptureAfterSkip([string]$matches[0].DeviceID)
            [byte[]] $page = $recovery.Page
        } else {
            [byte[]] $page = [WiaRawProbe]::Capture([string]$matches[0].DeviceID)
        }
        $output = [IO.File]::Open($CapturePath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
        try { $output.Write($page, 0, $page.Length) } finally { $output.Dispose() }
        $result = [ordered]@{
            device_id = $matches[0].DeviceID
            x_dpi = 75; y_dpi = 75; width = 75; height = 75; data_type = $datatype; depth = $Depth
            capture_profile = if ($Depth -eq 24) { 'one-inch-raw-bgr' } else { "one-inch-raw-gray-$Depth" }
            raw_negotiation = [ordered]@{ format_order = @('BMP', 'RAW'); raw_default_type = 6; raw_selected_type = $datatype
                raw_channel_bits = $channels; raw_row_bytes = $rowBytes; raw_item_size = 0; raw_extension = ''; bmp_restored = $true }
            image = [ordered]@{ format = 'RAW'; width = 75; height = 75; bytes = $page.Length
                sha256 = (Get-FileHash -LiteralPath $CapturePath).Hash.ToLowerInvariant() }
        }
        if ($FilterTone) {
            $result['capture_profile'] = 'one-inch-raw-bgr-filter-tone'
            $result['filter_tone'] = [ordered]@{ brightness = 0; contrast = -1000; contrast_restored = $true
                encoding_statuses = $tone.EncodingStatuses; max_encoding_bytes = $tone.MaxEncodingBytes
                end_of_streams = $tone.EndOfStreams; end_of_stream_bytes = $tone.EndOfStreamBytes }
        }
        if ($CancelRecovery) {
            $result['capture_profile'] = 'one-inch-raw-bgr-cancel-recovery'
            $result['cancel_recovery'] = [ordered]@{
                cancel_hresult = $recovery.Cancellation.Result; cancel_percent = $recovery.Cancellation.Percent
                cancelled_bytes = $recovery.Cancellation.Bytes; cancelled_end_transfers = $recovery.Cancellation.EndOfTransfers
                retry_encoding_statuses = $recovery.EncodingStatuses; retry_max_encoding_bytes = $recovery.MaxEncodingBytes
                retry_end_streams = $recovery.EndOfStreams; retry_end_stream_bytes = $recovery.EndOfStreamBytes
                retry_end_transfers = $recovery.EndOfTransfers }
        }
        if ($SkipRecovery) {
            $result['capture_profile'] = 'one-inch-raw-bgr-skip-recovery'
            $result['skip_recovery'] = [ordered]@{
                skip_hresult = $recovery.Skipped.Result; skipped_stream_requests = $recovery.Skipped.StreamRequests
                skipped_reported_bytes = $recovery.Skipped.ReportedBytes; skipped_encoding_statuses = $recovery.Skipped.EncodingStatuses
                skipped_end_transfers = $recovery.Skipped.EndOfTransfers
                retry_encoding_statuses = $recovery.EncodingStatuses; retry_max_encoding_bytes = $recovery.MaxEncodingBytes
                retry_end_streams = $recovery.EndOfStreams; retry_end_stream_bytes = $recovery.EndOfStreamBytes
                retry_end_transfers = $recovery.EndOfTransfers }
        }
        return $result
    }
    $device = $matches[0].Connect()
    $flatbeds = @(foreach ($item in $device.Items) {
        $category = Get-WiaProperty $item 4125
        if ($category -and ([guid]$category -eq [guid]'fb607b1f-43f3-488b-855b-fb703ec342a6')) { $item }
    })
    if ($flatbeds.Count -ne 1) { throw 'The M1136 WIA item tree did not expose exactly one flatbed.' }
    $bed = $flatbeds[0]
    if ($Asymmetric) {
        # Use the same one-inch region at the different sample densities.
        Set-WiaProperty $bed 6147 75
        Set-WiaProperty $bed 6148 150
        Set-WiaProperty $bed 6149 0
        Set-WiaProperty $bed 6150 0
        Set-WiaProperty $bed 6151 75
        Set-WiaProperty $bed 6152 150
    }
    $result = [ordered]@{
        device_id = $matches[0].DeviceID
        x_dpi = Get-WiaProperty $bed 6147
        y_dpi = Get-WiaProperty $bed 6148
        width = Get-WiaProperty $bed 6151
        height = Get-WiaProperty $bed 6152
        data_type = Get-WiaProperty $bed 4103
        depth = Get-WiaProperty $bed 4104
    }
    foreach ($name in @('x_dpi', 'y_dpi', 'width', 'height', 'depth')) {
        if ($null -eq $result[$name] -or [int]$result[$name] -le 0) { throw "Missing or invalid WIA property: $name" }
    }
    if ($null -eq $result.data_type -or -not $result.device_id) { throw 'Missing WIA device ID or data type.' }
    if ($CapturePath) {
        $expectedY = if ($Asymmetric) { 150 } else { 75 }
        if ((Test-Path -LiteralPath $CapturePath) -or [int]$result.depth -ne 24 -or [int]$result.data_type -ne 3 -or
            [int]$result.x_dpi -ne 75 -or [int]$result.y_dpi -ne $expectedY -or
            ($Asymmetric -and ([int]$result.width -ne 75 -or [int]$result.height -ne 150 -or
                (Get-WiaProperty $bed 6149) -cne 0 -or (Get-WiaProperty $bed 6150) -cne 0))) {
            throw 'Expected a fresh output path and the requested color flatbed profile.'
        }
        $bmpFormat = '{B96B3CAB-0728-11D3-9D7B-0000F81EF32E}'
        $image = $bed.Transfer($bmpFormat)
        if ($null -eq $image -or [guid]$image.FormatID -ne [guid]$bmpFormat -or
            [int]$image.Width -ne [int]$result.width -or [int]$image.Height -ne [int]$result.height) {
            throw 'WIA did not return the requested BMP dimensions and format.'
        }
        $null = $image.SaveFile($CapturePath)
        $saved = Get-Item -LiteralPath $CapturePath
        if ($saved.Length -lt 54 -or $saved.Length -gt 16MB) { throw 'Unexpected WIA bitmap size.' }
        $result['image'] = [ordered]@{ format = 'BMP'; width = [int]$image.Width; height = [int]$image.Height;
            bytes = $saved.Length; sha256 = (Get-FileHash -LiteralPath $saved.FullName).Hash.ToLowerInvariant() }
        if ($Asymmetric) { $result['capture_profile'] = 'one-inch-75x150' }
    }
    return $result
}

function Confirm-DriverBinding([string] $Target, [string] $Inf) {
    $pnp = Get-PnpDevice -InstanceId $Target -PresentOnly
    if (@($pnp).Count -ne 1 -or $pnp.InstanceId -ne $Target -or $pnp.Status -ne 'OK') {
        throw 'The requested USB scan interface is absent or unhealthy.'
    }
    $boundInf = (Get-PnpDeviceProperty -InstanceId $Target -KeyName 'DEVPKEY_Device_DriverInfPath').Data
    if ($boundInf -ne $Inf) { throw "The scan interface is bound to $boundInf instead of $Inf." }
    $driverKey = (Get-PnpDeviceProperty -InstanceId $Target -KeyName 'DEVPKEY_Device_Driver').Data
    if ($driverKey -notmatch '\A\{6bdd1fc6-810f-11d0-bec7-08002be2092f\}\\[0-9]{4}\z') {
        throw 'PnP did not report a scanner driver registry key.'
    }

    $dll = 'm1136_wia2_com_partial.dll'
    $classId = '{E58A949C-F7CB-4450-8420-B3FBF851060A}'
    $filterDll = 'm1136_image_filter_partial.dll'
    $manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'driver-manifest.json') -Raw | ConvertFrom-Json
    $withFilter = $null -ne $manifest.PSObject.Properties['filter_DLLs']
    $os64 = [Environment]::Is64BitOperatingSystem
    $view = if ($os64) { 'Registry64' } else { 'Registry32' }
    $registry = [Microsoft.Win32.RegistryKey]::OpenBaseKey('LocalMachine', $view)
    try {
        $driver = $registry.OpenSubKey("SYSTEM\CurrentControlSet\Control\Class\$driverKey")
        if ($null -eq $driver) { throw 'Missing WIA device software key.' }
        try {
            if ($driver.GetValue('USDClass') -ne $classId) { throw 'Scanner USDClass differs from the candidate.' }
        } finally { $driver.Dispose() }
        $server = $registry.OpenSubKey("SOFTWARE\Classes\CLSID\$classId\InProcServer32")
        if ($null -eq $server) { throw 'Missing native WIA COM registration.' }
        try {
            $expectedServer = Join-Path $env:SystemRoot "System32\$dll"
            if ($server.GetValue('') -ne $expectedServer -or $server.GetValue('ThreadingModel') -ne 'Both') {
                throw 'Unexpected native WIA COM server registration.'
            }
        } finally { $server.Dispose() }
        if ($withFilter) {
            $filterId = $manifest.declarations.filter_CLSID
            $uiId = $manifest.declarations.UI_CLSID
            $extension = $registry.OpenSubKey("SOFTWARE\Classes\CLSID\$uiId\shellex\ImageProcessingFilter\$filterId")
            if ($null -eq $extension) { throw 'Missing WIA image filter extension registration.' }
            $extension.Dispose()
            $server = $registry.OpenSubKey("SOFTWARE\Classes\CLSID\$filterId\InProcServer32")
            if ($null -eq $server) { throw 'Missing native WIA image filter COM registration.' }
            try {
                $expectedServer = Join-Path $env:SystemRoot "System32\$filterDll"
                if ($server.GetValue('') -ne $expectedServer -or $server.GetValue('ThreadingModel') -ne 'Apartment') {
                    throw 'Unexpected native WIA image filter COM server registration.'
                }
            } finally { $server.Dispose() }
        }
    } finally { $registry.Dispose() }

    $arch = if ($os64) { 'x64' } else { 'x86' }
    $systemDirectory = if ($os64 -and -not [Environment]::Is64BitProcess) { 'Sysnative' } else { 'System32' }
    $installed = Join-Path $env:SystemRoot "$systemDirectory\$dll"
    $member = $manifest.files.PSObject.Properties["$arch/$dll"]
    if ($null -eq $member) { throw 'Expected the unsigned candidate build manifest on the test media.' }
    $hash = (Get-FileHash -LiteralPath $installed -Algorithm SHA256).Hash
    if ($hash -ne $member.Value.sha256) { throw 'Installed WIA DLL differs from the candidate.' }
    $binding = @{ native_dll_sha256 = $hash }
    if ($withFilter) {
        $member = $manifest.files.PSObject.Properties["$arch/$filterDll"]
        if ($null -eq $member) { throw 'Missing the native WIA image filter manifest entry.' }
        $hash = (Get-FileHash -LiteralPath (Join-Path $env:SystemRoot "$systemDirectory\$filterDll") -Algorithm SHA256).Hash
        if ($hash -ne $member.Value.sha256) { throw 'Installed WIA image filter differs from the candidate.' }
        $binding['native_filter_dll_sha256'] = $hash
    }
    return $binding
}

if ($MyInvocation.InvocationName -ne '.') {
    $binding = Confirm-DriverBinding $InstanceId $PublishedInf
    if (($CaptureFilterTone -or $CaptureCancelRecovery -or $CaptureSkipRecovery) -and -not $binding.ContainsKey('native_filter_dll_sha256')) {
        throw 'The selected profile requires the installed candidate image filter.'
    }
    $manager = New-Object -ComObject 'WIA.DeviceManager'
    $properties = Get-FlatbedProperties $manager $InstanceId $CaptureTestPagePath $CaptureAsymmetricDpi.IsPresent $CaptureRaw.IsPresent `
        $CaptureFilterTone.IsPresent $CaptureCancelRecovery.IsPresent $CaptureSkipRecovery.IsPresent $RawDepth
    $properties['instance_id'] = $InstanceId
    $properties['published_inf'] = $PublishedInf
    foreach ($key in $binding.Keys) { $properties[$key] = $binding[$key] }
    $properties['client_bitness'] = [IntPtr]::Size * 8
    $properties['result'] = 'wia-flatbed-enumerated'
    $properties | ConvertTo-Json -Depth 5
}
