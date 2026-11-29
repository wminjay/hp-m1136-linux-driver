# SPDX-License-Identifier: GPL-2.0-or-later
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('New', 'Remove')]
    [string] $Action,

    [Parameter(Mandatory = $true)]
    [string] $Directory
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

$principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run from elevated Windows PowerShell in the dedicated test guest.'
}

$directoryPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Directory)
$publicPath = Join-Path $directoryPath 'm1136-lab-signing.cer'
$stores = @('Cert:\LocalMachine\Root', 'Cert:\LocalMachine\TrustedPublisher')

function Remove-LabCertificate([System.Security.Cryptography.X509Certificates.X509Certificate2] $Certificate) {
    $thumb = $Certificate.Thumbprint
    $personalPath = "Cert:\CurrentUser\My\$thumb"
    foreach ($store in $stores + @('Cert:\CurrentUser\My')) {
        $path = Join-Path $store $thumb
        if (Test-Path -LiteralPath $path) {
            $existing = Get-Item -LiteralPath $path
            if ($existing.GetRawCertDataString() -cne $Certificate.GetRawCertDataString() -or
                ($path -ne $personalPath -and $existing.HasPrivateKey)) {
                throw "Unexpected certificate in $path"
            }
        }
    }
    foreach ($store in $stores) {
        $path = Join-Path $store $thumb
        if (Test-Path -LiteralPath $path) { Remove-Item -Path $path }
    }
    if (Test-Path -LiteralPath $personalPath) {
        if ((Get-Item -LiteralPath $personalPath).HasPrivateKey) {
            Remove-Item -Path $personalPath -DeleteKey
        } else {
            Remove-Item -Path $personalPath
        }
    }
}

if ($Action -eq 'Remove') {
    $public = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new($publicPath)
    if ($public.HasPrivateKey -or $public.Subject -cne $public.Issuer -or
        $public.Subject -cnotmatch '\ACN=M1136 Lab Signing [0-9a-f]{32}\z') {
        throw 'Expected the public certificate created by this script.'
    }
    Remove-LabCertificate $public
    return
}

if (Test-Path -LiteralPath $directoryPath) { throw 'The certificate output directory already exists.' }
New-Item -Path $directoryPath -ItemType Directory | Out-Null
$subject = 'CN=M1136 Lab Signing ' + [guid]::NewGuid().ToString('N')
$certificate = New-SelfSignedCertificate -Subject $subject -Type CodeSigningCert -CertStoreLocation 'Cert:\CurrentUser\My' `
    -KeyAlgorithm RSA -KeyLength 2048 -HashAlgorithm SHA256 -KeyExportPolicy NonExportable -NotAfter (Get-Date).AddDays(14)
try {
    [IO.File]::WriteAllBytes($publicPath, $certificate.RawData)
    foreach ($store in $stores) {
        $trusted = Import-Certificate -FilePath $publicPath -CertStoreLocation $store
        if ($trusted.Thumbprint -ne $certificate.Thumbprint -or $trusted.HasPrivateKey) {
            throw "Public certificate import could not be verified in $store"
        }
    }
} catch {
    Remove-LabCertificate $certificate
    throw
}
$certificate.Thumbprint
