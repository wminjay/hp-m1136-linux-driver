# SPDX-License-Identifier: GPL-2.0-or-later
# Read-only WIA application acceptance after driver installation.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('\AUSB\\VID_03F0&PID_042A&MI_02\\[0-9A-Z&_-]+\z')]
    [string] $InstanceId,

    [Parameter(Mandatory = $true)]
    [ValidatePattern('\Aoem[0-9]+\.inf\z')]
    [string] $PublishedInf
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

function Get-WiaProperty($Item, [int] $Id) {
    foreach ($property in $Item.Properties) {
        if ([int]$property.PropertyID -eq $Id) { return $property.Value }
    }
    return $null
}

function Get-FlatbedProperties($Manager, [string] $Target) {
    $matches = @(foreach ($info in $Manager.DeviceInfos) {
        # WIA_DIP_PNP_ID identifies the exact USB interface instance.
        if ([int]$info.Type -eq 1 -and (Get-WiaProperty $info 16) -eq $Target) { $info }
    })
    if ($matches.Count -ne 1) { throw 'WIA did not enumerate exactly one matching scanner.' }
    $device = $matches[0].Connect()
    $flatbeds = @(foreach ($item in $device.Items) {
        $category = Get-WiaProperty $item 4125
        if ($category -and ([guid]$category -eq [guid]'fb607b1f-43f3-488b-855b-fb703ec342a6')) { $item }
    })
    if ($flatbeds.Count -ne 1) { throw 'The M1136 WIA item tree did not expose exactly one flatbed.' }
    $bed = $flatbeds[0]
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
    } finally { $registry.Dispose() }

    $arch = if ($os64) { 'x64' } else { 'x86' }
    $systemDirectory = if ($os64 -and -not [Environment]::Is64BitProcess) { 'Sysnative' } else { 'System32' }
    $installed = Join-Path $env:SystemRoot "$systemDirectory\$dll"
    $manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'driver-manifest.json') -Raw | ConvertFrom-Json
    $member = $manifest.files.PSObject.Properties["$arch/$dll"]
    if ($null -eq $member) { throw 'Expected the unsigned candidate build manifest on the test media.' }
    $hash = (Get-FileHash -LiteralPath $installed -Algorithm SHA256).Hash
    if ($hash -ne $member.Value.sha256) { throw 'Installed WIA DLL differs from the candidate.' }
    return $hash
}

if ($MyInvocation.InvocationName -ne '.') {
    $installedHash = Confirm-DriverBinding $InstanceId $PublishedInf
    $manager = New-Object -ComObject 'WIA.DeviceManager'
    $properties = Get-FlatbedProperties $manager $InstanceId
    $properties['instance_id'] = $InstanceId
    $properties['published_inf'] = $PublishedInf
    $properties['native_dll_sha256'] = $installedHash
    $properties['client_bitness'] = [IntPtr]::Size * 8
    $properties['result'] = 'wia-flatbed-enumerated'
    $properties | ConvertTo-Json
}
