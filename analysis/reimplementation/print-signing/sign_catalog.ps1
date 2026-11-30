# SPDX-License-Identifier: GPL-2.0-or-later
# Generate a Windows driver catalog and optionally sign it with an existing certificate.
[CmdletBinding(DefaultParameterSetName = 'Sign')]
param(
    [Parameter(Mandatory = $true)]
    [string] $OutputDirectory,

    [Parameter(Mandatory = $true, ParameterSetName = 'Sign')]
    [ValidatePattern('\A[0-9A-Fa-f]{40}\z')]
    [string] $CertificateThumbprint,

    [Parameter(Mandatory = $true, ParameterSetName = 'CatalogOnly')]
    [switch] $CatalogOnly
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'
if ($PSCmdlet.ParameterSetName -eq 'CatalogOnly' -and -not $CatalogOnly) {
    throw 'Use -CatalogOnly to generate an unsigned catalog or supply a signing certificate thumbprint.'
}

$inputDriver = Join-Path $PSScriptRoot 'driver'
$inf2cat = Join-Path $PSScriptRoot 'tools/inf2cat/Inf2Cat.exe'
$signTool = Join-Path $PSScriptRoot 'tools/signtool/signtool.exe'
$manifestPath = Join-Path $PSScriptRoot 'driver-manifest.json'
$targets = '10_VB_X86,10_VB_X64'
$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
if ($null -ne $manifest.PSObject.Properties['driver'] -and
    $manifest.driver -eq 'M1136 Independent Print' -and $manifest.catalog -eq 'pending') {
    $catalog = 'm1136print.cat'
    $members = @(
        'm1136print.inf', 'm1136print.sdd',
        'amd64/m1136_print_config.dll', 'amd64/m1136_print_device.dll', 'amd64/m1136_print_processor.dll',
        'x86/m1136_print_config.dll', 'x86/m1136_print_device.dll', 'x86/m1136_print_processor.dll'
    )
    if ($null -ne $manifest.PSObject.Properties['language_monitor']) {
        if ($manifest.language_monitor -cne 'M1136 Independent Language Monitor') {
            throw 'Unexpected print language monitor.'
        }
        $members += @('amd64/m1136_print_monitor.dll', 'amd64/m1136-status.exe',
                      'x86/m1136_print_monitor.dll', 'x86/m1136-status.exe')
    }
    $manifestEntries = $members
    $architectures = @('amd64', 'x86')
} elseif ($null -ne $manifest.PSObject.Properties['result'] -and
    $manifest.result -eq 'unsigned-desktop-WIA-candidate-not-installed' -and
    $manifest.catalog_present -eq $false -and $manifest.signed -eq $false) {
    $catalog = 'm1136wia.cat'
    $members = @('m1136wia.inf', 'x86/m1136_wia2_com_partial.dll', 'x64/m1136_wia2_com_partial.dll')
    if ($null -ne $manifest.PSObject.Properties['filter_DLLs']) {
        $members += @('x86/m1136_image_filter_partial.dll', 'x64/m1136_image_filter_partial.dll')
    }
    $manifestEntries = $members + @('COPYING', 'README.md')
    $architectures = @('x86', 'x64')
} elseif ($null -ne $manifest.PSObject.Properties['result'] -and
    $manifest.result -eq 'unsigned-ews-kernel-candidate' -and
    $manifest.catalog_present -eq $false -and $manifest.signed -eq $false) {
    $catalog = 'm1136ews.cat'
    $members = @('m1136ews.inf', 'm1136_ews_candidate.sys')
    $manifestEntries = $members
    $architectures = @()
    $ewsTargets = @{ '7/x86' = '7_X86'; '7/x64' = '7_X64'; '10/x86' = '10_VB_X86'; '10/x64' = '10_VB_X64' }
    $targets = $ewsTargets["$($manifest.minimum_windows)/$($manifest.architecture)"]
    $buildReceipt = Join-Path $PSScriptRoot 'ews-build-receipt.json'
    if ($null -eq $targets -or $targets -cne $manifest.inf2cat_target -or
        (Get-FileHash -LiteralPath $buildReceipt -Algorithm SHA256).Hash -ne $manifest.build_receipt_sha256) {
        throw 'EWS catalog target or build receipt does not match the media manifest.'
    }
} else {
    throw 'Expected an unsigned M1136 print, WIA or EWS driver manifest.'
}
$manifestNames = @($manifest.files.PSObject.Properties.Name)
if (Compare-Object -ReferenceObject $manifestEntries -DifferenceObject $manifestNames -CaseSensitive) {
    throw 'Unexpected driver manifest entries.'
}

function Assert-DriverFiles([string] $Directory) {
    foreach ($member in $members) {
        $entry = $manifest.files.PSObject.Properties[$member]
        if ($null -eq $entry) { throw "Missing manifest entry for $member" }
        $file = Get-Item -LiteralPath (Join-Path $Directory $member)
        if ($file.PSIsContainer -or $file.Length -ne $entry.Value.bytes -or
            (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash -ne $entry.Value.sha256) {
            throw "Driver file does not match the build manifest: $member"
        }
    }
}

Assert-DriverFiles $inputDriver
$tools = if ($CatalogOnly) { @($inf2cat) } else { @($inf2cat, $signTool) }
foreach ($tool in $tools) {
    if (-not (Test-Path -LiteralPath $tool -PathType Leaf)) { throw "Missing tool: $tool" }
}

$output = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
if (Test-Path -LiteralPath $output) { throw 'The output directory already exists.' }
New-Item -Path $output -ItemType Directory | Out-Null
$driver = Join-Path $output 'driver'
$logs = Join-Path $output 'logs'
New-Item -Path $driver, $logs -ItemType Directory | Out-Null
foreach ($architecture in $architectures) {
    New-Item -Path (Join-Path $driver $architecture) -ItemType Directory | Out-Null
}
foreach ($member in $members) {
    Copy-Item -LiteralPath (Join-Path $inputDriver $member) -Destination (Join-Path $driver $member)
}
Assert-DriverFiles $driver

function Invoke-SigningTool([string] $Tool, [string] $Label, [string[]] $Arguments) {
    $stdout = Join-Path $logs "$Label.stdout.txt"
    $stderr = Join-Path $logs "$Label.stderr.txt"
    $process = Start-Process -FilePath $Tool -WorkingDirectory $driver -ArgumentList $Arguments `
        -RedirectStandardOutput $stdout -RedirectStandardError $stderr -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "$Label returned $($process.ExitCode). See $logs." }
}

$catalogPath = Join-Path $driver $catalog
Invoke-SigningTool $inf2cat 'inf2cat' @('/driver:.', "/os:$targets", '/verbose')
if (-not (Test-Path -LiteralPath $catalogPath -PathType Leaf) -or (Get-Item -LiteralPath $catalogPath).Length -eq 0) {
    throw 'Inf2Cat did not create the catalog named in the INF.'
}
Assert-DriverFiles $driver
$unsignedCatalogHash = (Get-FileHash -LiteralPath $catalogPath -Algorithm SHA256).Hash
if ($CatalogOnly) {
    $receipt = [ordered]@{
        catalog = $catalog
        catalog_sha256 = $unsignedCatalogHash
        source_manifest_sha256 = (Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash
        inf2cat_targets = $targets
        staged_members = $members
        signed = $false
    }
    $receipt | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $output 'unsigned-catalog.json') -Encoding ASCII
    $receipt | ConvertTo-Json
    return
}
Invoke-SigningTool $signTool 'sign' @('sign', '/v', '/fd', 'SHA256', '/s', 'My', '/sha1', $CertificateThumbprint, $catalog)
$signedCatalogHash = (Get-FileHash -LiteralPath $catalogPath -Algorithm SHA256).Hash
if ($signedCatalogHash -eq $unsignedCatalogHash -or (Get-Item -LiteralPath $catalogPath).Length -eq 0) {
    throw 'SignTool did not write a catalog signature.'
}
Invoke-SigningTool $signTool 'verify-catalog' @('verify', '/pa', '/v', $catalog)
foreach ($member in $members) {
    $label = 'verify-' + ($member -replace '/', '-')
    Invoke-SigningTool $signTool $label @('verify', '/pa', '/v', '/c', $catalog, $member.Replace('/', '\'))
}
Assert-DriverFiles $driver
if ((Get-FileHash -LiteralPath $catalogPath -Algorithm SHA256).Hash -ne $signedCatalogHash) {
    throw 'The signed catalog changed during verification.'
}

$receipt = [ordered]@{
    catalog = $catalog
    catalog_sha256 = $signedCatalogHash
    signer_thumbprint = $CertificateThumbprint.ToUpperInvariant()
    source_manifest_sha256 = (Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash
    inf2cat_targets = $targets
    verified_members = $members
}
$receipt | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $output 'verified-catalog.json') -Encoding ASCII
$receipt | ConvertTo-Json
