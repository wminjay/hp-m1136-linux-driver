# SPDX-License-Identifier: GPL-2.0-or-later
# Create and verify a Windows driver catalog with an existing signing certificate.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string] $OutputDirectory,

    [Parameter(Mandatory = $true)]
    [ValidatePattern('\A[0-9A-Fa-f]{40}\z')]
    [string] $CertificateThumbprint
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

$inputDriver = Join-Path $PSScriptRoot 'driver'
$inf2cat = Join-Path $PSScriptRoot 'tools/inf2cat/Inf2Cat.exe'
$signTool = Join-Path $PSScriptRoot 'tools/signtool/signtool.exe'
$manifestPath = Join-Path $PSScriptRoot 'driver-manifest.json'
$members = @(
    'm1136print.inf', 'm1136print.sdd',
    'amd64/m1136_print_config.dll', 'amd64/m1136_print_device.dll', 'amd64/m1136_print_processor.dll',
    'x86/m1136_print_config.dll', 'x86/m1136_print_device.dll', 'x86/m1136_print_processor.dll'
)
$targets = '10_VB_X86,10_VB_X64'
$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
if ($manifest.driver -ne 'M1136 Independent Print' -or $manifest.catalog -ne 'pending' -or
    @($manifest.files.PSObject.Properties).Count -ne $members.Count) {
    throw 'Expected an unsigned standalone M1136 print build manifest.'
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
foreach ($tool in @($inf2cat, $signTool)) {
    if (-not (Test-Path -LiteralPath $tool -PathType Leaf)) { throw "Missing tool: $tool" }
}

$output = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
if (Test-Path -LiteralPath $output) { throw 'The output directory already exists.' }
New-Item -Path $output -ItemType Directory | Out-Null
$driver = Join-Path $output 'driver'
$logs = Join-Path $output 'logs'
New-Item -Path $driver, $logs, (Join-Path $driver 'amd64'), (Join-Path $driver 'x86') -ItemType Directory | Out-Null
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

$catalog = 'm1136print.cat'
$catalogPath = Join-Path $driver $catalog
Invoke-SigningTool $inf2cat 'inf2cat' @('/driver:.', "/os:$targets", '/verbose')
if (-not (Test-Path -LiteralPath $catalogPath -PathType Leaf) -or (Get-Item -LiteralPath $catalogPath).Length -eq 0) {
    throw 'Inf2Cat did not create the catalog named in the INF.'
}
Invoke-SigningTool $signTool 'sign' @('sign', '/v', '/fd', 'SHA256', '/s', 'My', '/sha1', $CertificateThumbprint, $catalog)
Invoke-SigningTool $signTool 'verify-catalog' @('verify', '/pa', '/v', $catalog)
foreach ($member in $members) {
    $label = 'verify-' + ($member -replace '/', '-')
    Invoke-SigningTool $signTool $label @('verify', '/pa', '/v', '/c', $catalog, $member.Replace('/', '\'))
}
Assert-DriverFiles $driver

$receipt = [ordered]@{
    catalog = $catalog
    catalog_sha256 = (Get-FileHash -LiteralPath $catalogPath -Algorithm SHA256).Hash
    signer_thumbprint = $CertificateThumbprint.ToUpperInvariant()
    source_manifest_sha256 = (Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash
    inf2cat_targets = $targets
    verified_members = $members
}
$receipt | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $output 'verified-catalog.json') -Encoding ASCII
$receipt | ConvertTo-Json
