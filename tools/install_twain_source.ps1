# SPDX-License-Identifier: GPL-2.0-or-later
# Install or remove one independent TWAIN data source in an isolated Windows guest.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][ValidateSet('Install','Remove')][string] $Action,
    [Parameter(Mandatory = $true)][ValidateSet('x86','x64')][string] $Architecture
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

function Install-SourceFile([string] $Media, [string] $WindowsRoot, [string] $Arch, [string] $Operation) {
    $manifest = Get-Content -LiteralPath (Join-Path $Media 'PACKAGE.json') -Raw | ConvertFrom-Json
    $name = 'm1136_twain_capture_partial.ds'
    $relative = "$Arch/$name"
    $entry = $manifest.files.PSObject.Properties[$relative]
    if ($manifest.schema -ne 'm1136-bound-twain-dsm-lab-v1' -or $null -eq $entry) {
        throw 'Expected the M1136 TWAIN candidate manifest.'
    }
    $expected = $entry.Value.sha256
    $bits = if ($Arch -eq 'x64') { 64 } else { 32 }
    $parent = Join-Path $WindowsRoot "twain_$bits"
    $target = Join-Path $parent 'm1136-independent'
    $installed = Join-Path $target $name
    if (Test-Path -LiteralPath $parent) {
        $parentInfo = Get-Item -LiteralPath $parent -Force
        if (-not $parentInfo.PSIsContainer -or ($parentInfo.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Unexpected DSM source directory.'
        }
    }
    $exists = Test-Path -LiteralPath $target
    if ($exists) {
        $targetInfo = Get-Item -LiteralPath $target -Force
        if (-not $targetInfo.PSIsContainer -or ($targetInfo.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Unexpected existing M1136 source directory.'
        }
        $children = @(Get-ChildItem -LiteralPath $target -Force)
        if ($children.Count -ne 1 -or $children[0].Name -cne $name -or $children[0].PSIsContainer -or
            ($children[0].Attributes -band [IO.FileAttributes]::ReparsePoint) -or
            (Get-FileHash -LiteralPath $installed -Algorithm SHA256).Hash -ne $expected) {
            throw 'Existing TWAIN source does not match the candidate.'
        }
    }
    if ($Operation -eq 'Remove') {
        if ($exists) {
            $retired = Join-Path $WindowsRoot ('.m1136-retired-' + [guid]::NewGuid().ToString('N'))
            [IO.Directory]::Move($target, $retired)
            [IO.File]::Delete((Join-Path $retired $name))
            [IO.Directory]::Delete($retired)
        }
        if (Test-Path -LiteralPath $target) { throw 'The TWAIN source directory remains.' }
        return [ordered]@{result='source-absent'; architecture=$Arch; path=$installed}
    }

    $source = Join-Path $Media $relative
    if ((Get-Item -LiteralPath $source).Length -ne $entry.Value.bytes -or
        (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash -ne $expected) {
        throw 'TWAIN source differs from the package manifest.'
    }
    if (-not $exists) {
        [IO.Directory]::CreateDirectory($parent) | Out-Null
        $stage = Join-Path $WindowsRoot ('.m1136-stage-' + [guid]::NewGuid().ToString('N'))
        [IO.Directory]::CreateDirectory($stage) | Out-Null
        $staged = Join-Path $stage $name
        try {
            [IO.File]::Copy($source, $staged)
            if ((Get-FileHash -LiteralPath $staged -Algorithm SHA256).Hash -ne $expected) {
                throw 'Staged TWAIN source differs from the package manifest.'
            }
            [IO.Directory]::Move($stage, $target)
        } finally {
            if ([IO.Directory]::Exists($stage)) {
                if ([IO.File]::Exists($staged)) { [IO.File]::Delete($staged) }
                [IO.Directory]::Delete($stage)
            }
        }
    }
    return [ordered]@{result='source-present'; architecture=$Arch; path=$installed; sha256=$expected}
}

if ($MyInvocation.InvocationName -ne '.') {
    $nativeArch = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
    if ($nativeArch -notin @('AMD64','x86') -or ($Architecture -eq 'x64' -and $nativeArch -ne 'AMD64')) {
        throw 'Expected an x86 or x64 Windows guest suitable for the selected source.'
    }
    Install-SourceFile $PSScriptRoot $env:windir $Architecture $Action | ConvertTo-Json
}
