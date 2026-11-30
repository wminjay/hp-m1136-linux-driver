# SPDX-License-Identifier: GPL-2.0-or-later
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][ValidatePattern('\A[A-Z]:\\\z')][string] $Destination,
    [Parameter(Mandatory = $true)][guid] $Token,
    [Parameter(Mandatory = $true)][ValidatePattern('\A[A-Za-z0-9][A-Za-z0-9_-]{0,47}\z')][string] $RunId,
    [Parameter(Mandatory = $true)][hashtable] $Files
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

function Export-LabEvidence([string] $Root, [guid] $ExpectedToken, [string] $Run, [hashtable] $Sources) {
    $marker = Join-Path $Root 'M1136-EXPORT-ID.txt'
    if ((Get-Content -LiteralPath $marker -Raw).Trim() -cne $ExpectedToken.ToString('D')) {
        throw 'The evidence disk marker does not match the assigned token.'
    }
    $target = Join-Path $Root $Run
    if ((Test-Path -LiteralPath $target) -or $Sources.Count -lt 1 -or $Sources.Count -gt 64) {
        throw 'Choose a new run directory and between 1 and 64 evidence files.'
    }
    $entries = @()
    $missing = @()
    $total = 0L
    foreach ($name in ($Sources.Keys | Sort-Object)) {
        if (($name -cnotmatch '\A[a-z0-9][a-z0-9_-]{0,47}\.(json|log|txt|zjs)\z' -and
             $name -cnotin @('test-signing.cer', 'wia-scan.bmp', 'wia-scan.raw', 'twain-scan.bmp')) -or $name -eq 'manifest.json') {
            throw "Invalid evidence filename: $name"
        }
        $path = $Sources[$name]
        if (-not (Test-Path -LiteralPath $path)) { $missing += $name; continue }
        $file = Get-Item -LiteralPath $path -Force
        if ($file.PSIsContainer -or ($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Expected a regular evidence file: $name"
        }
        if ($name -cin @('wia-scan.bmp', 'twain-scan.bmp') -and ($file.Length -lt 54 -or $file.Length -gt 16MB)) {
            throw 'Unexpected scan bitmap size.'
        }
        if ($name -ceq 'wia-scan.raw' -and $file.Length -notin @((80 + 12 * 75), (80 + 76 * 75), (80 + 228 * 75))) { throw 'Unexpected WIA RAW size.' }
        if ($name -ceq 'test-signing.cer' -and ($file.Length -gt 16KB -or
            [Security.Cryptography.X509Certificates.X509Certificate2]::GetCertContentType($file.FullName) -ne
            [Security.Cryptography.X509Certificates.X509ContentType]::Cert)) {
            throw 'Expected a public X.509 certificate for test-signing.cer.'
        }
        $total += $file.Length
        if ($total -gt 96MB) { throw 'Evidence exceeds the 96 MiB export limit.' }
        $entries += [pscustomobject]@{name = $name; path = $file.FullName; bytes = $file.Length;
            sha256 = (Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()}
    }
    if (-not $entries.Count) { throw 'None of the requested evidence files exists.' }

    $stage = Join-Path $Root ('.stage-' + [guid]::NewGuid().ToString('N'))
    $null = New-Item -Path $stage -ItemType Directory
    try {
        $exported = @(foreach ($entry in $entries) {
            $copy = Join-Path $stage $entry.name
            [IO.File]::Copy($entry.path, $copy, $false)
            if ((Get-Item -LiteralPath $copy).Length -ne $entry.bytes -or
                (Get-FileHash -LiteralPath $copy).Hash -ne $entry.sha256 -or
                (Get-FileHash -LiteralPath $entry.path).Hash -ne $entry.sha256) {
                throw "Evidence changed during export: $($entry.name)"
            }
            [ordered]@{name = $entry.name; bytes = $entry.bytes; sha256 = $entry.sha256}
        })
        $manifest = [ordered]@{schema = 'm1136-windows-evidence-v1'; token = $ExpectedToken.ToString('D');
            run_id = $Run; files = $exported; missing = $missing}
        $manifest | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $stage 'manifest.json') -Encoding ASCII
        [IO.Directory]::Move($stage, $target)
        $manifest | ConvertTo-Json -Depth 5
    } finally {
        if (Test-Path -LiteralPath $stage) {
            foreach ($entry in $entries) { [IO.File]::Delete((Join-Path $stage $entry.name)) }
            [IO.File]::Delete((Join-Path $stage 'manifest.json'))
            [IO.Directory]::Delete($stage)
        }
    }
}

if ($MyInvocation.InvocationName -ne '.') {
    $volume = Get-Volume -DriveLetter $Destination.Substring(0, 1)
    if ($volume.FileSystem -ne 'FAT32' -or $volume.FileSystemLabel -ne 'M1136LOG') {
        throw 'Expected the dedicated M1136LOG FAT32 evidence disk.'
    }
    Export-LabEvidence $Destination $Token $RunId $Files
}
