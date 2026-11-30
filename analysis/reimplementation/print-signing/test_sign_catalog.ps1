# SPDX-License-Identifier: GPL-2.0-or-later
Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

$root = Join-Path ([IO.Path]::GetTempPath()) ('m1136-catalog-test-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $root | Out-Null

function Start-Process {
    param($FilePath, $WorkingDirectory, $ArgumentList, $RedirectStandardOutput,
        $RedirectStandardError, [switch] $Wait, [switch] $PassThru)
    $catalog = Join-Path $WorkingDirectory 'm1136ews.cat'
    if ((Split-Path -Leaf $FilePath) -eq 'Inf2Cat.exe') {
        Set-Content -LiteralPath $catalog -Value 'unsigned catalog fixture' -Encoding Ascii
    } elseif ($ArgumentList[0] -eq 'sign' -and $scenario -ne 'unchanged') {
        Add-Content -LiteralPath $catalog -Value 'signature fixture' -Encoding Ascii
    } elseif ($ArgumentList[0] -eq 'verify' -and $scenario -eq 'verify-mutates' -and $ArgumentList -contains '/c') {
        Add-Content -LiteralPath $catalog -Value 'unexpected modification' -Encoding Ascii
    }
    [pscustomobject]@{ ExitCode = 0 }
}

try {
    foreach ($dir in @('driver', 'tools/inf2cat', 'tools/signtool')) {
        New-Item -ItemType Directory -Path (Join-Path $root $dir) -Force | Out-Null
    }
    $script = Join-Path $root 'sign_catalog.ps1'
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'sign_catalog.ps1') -Destination $script
    foreach ($marker in @('tools/inf2cat/Inf2Cat.exe', 'tools/signtool/signtool.exe', 'ews-build-receipt.json')) {
        Set-Content -LiteralPath (Join-Path $root $marker) -Value 'test fixture' -Encoding Ascii
    }
    $files = @{}
    foreach ($member in @('m1136ews.inf', 'm1136_ews_candidate.sys')) {
        $file = Join-Path $root "driver/$member"
        Set-Content -LiteralPath $file -Value $member -Encoding Ascii
        $files[$member] = @{ bytes = (Get-Item -LiteralPath $file).Length
            sha256 = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash }
    }
    @{ result = 'unsigned-ews-kernel-candidate'; architecture = 'x64'; minimum_windows = '10'
       catalog_present = $false; signed = $false; inf2cat_target = '10_VB_X64'; files = $files
       build_receipt_sha256 = (Get-FileHash -LiteralPath (Join-Path $root 'ews-build-receipt.json') -Algorithm SHA256).Hash
    } | ConvertTo-Json -Depth 4 |
        Set-Content -LiteralPath (Join-Path $root 'driver-manifest.json') -Encoding Ascii

    $thumbprint = '123456789ABCDEF0123456789ABCDEF012345678'
    foreach ($case in @(
        @('valid', ''), @('unchanged', '*did not write a catalog signature*'),
        @('verify-mutates', '*catalog changed during verification*')
    )) {
        $scenario, $expected = $case
        $out = Join-Path $root $scenario
        $failure = ''
        try { & $script -OutputDirectory $out -CertificateThumbprint $thumbprint | Out-Null }
        catch { $failure = $_.Exception.Message }
        $receipt = Join-Path $out 'verified-catalog.json'
        if ($failure -notlike $expected -or (Test-Path -LiteralPath $receipt) -ne ($expected -eq '')) {
            throw "Unexpected result for ${scenario}: $failure"
        }
        Write-Output "PASS $scenario"
    }
} finally {
    Remove-Item -LiteralPath $root -Recurse -Force
}
