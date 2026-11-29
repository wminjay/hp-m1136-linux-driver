# SPDX-License-Identifier: GPL-2.0-or-later
# Stage the signed candidate, run the file-port GDI test, then remove the test resources.
[CmdletBinding()]
param([Parameter(Mandatory = $true)][string] $SignedDirectory)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

function Confirm-SignedInput([string] $Directory, [string] $Media) {
    $manifestPath = Join-Path $Media 'driver-manifest.json'
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    $receipt = Get-Content -LiteralPath (Join-Path $Directory 'verified-catalog.json') -Raw | ConvertFrom-Json
    if ($manifest.driver -ne 'M1136 Independent Print' -or $manifest.catalog -ne 'pending' -or
        $receipt.catalog -ne 'm1136print.cat' -or
        $receipt.source_manifest_sha256 -ne (Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash) {
        throw 'Expected a signing receipt for the print candidate on this medium.'
    }
    $driver = Join-Path $Directory 'driver'
    $catalog = Join-Path $driver $receipt.catalog
    if ((Get-FileHash -LiteralPath $catalog -Algorithm SHA256).Hash -ne $receipt.catalog_sha256) {
        throw 'Signed catalog differs from the signing receipt.'
    }
    $members = @($manifest.files.PSObject.Properties)
    if (Compare-Object -ReferenceObject @($members.Name) -DifferenceObject @($receipt.verified_members) -CaseSensitive) {
        throw 'Signed catalog membership differs from the manifest.'
    }
    foreach ($member in $members) {
        $path = Join-Path $driver $member.Name
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $member.Value.sha256) {
            throw "Signed driver member differs from the manifest: $($member.Name)"
        }
    }
    return [ordered]@{path = Join-Path $driver 'm1136print.inf'; hash = $manifest.files.'m1136print.inf'.sha256}
}

function Get-PublishedPrintPackage([string] $InfHash) {
    $packages = @(Get-WindowsDriver -Online | Where-Object {
        $_.Driver -match '\Aoem[0-9]+\.inf\z' -and
        [IO.Path]::GetFileName($_.OriginalFileName) -eq 'm1136print.inf'
    })
    foreach ($entry in $packages) {
        if ((Get-FileHash -LiteralPath $entry.OriginalFileName -Algorithm SHA256).Hash -eq $InfHash) { $entry }
    }
}

function Get-GdiJobId([string] $Trace) {
    $lines = @(Get-Content -LiteralPath $Trace)
    if ($lines.Count -ne 4 -or $lines[0] -cnotmatch '\AHORZRES 0x[0-9a-f]{8}\z' -or
        $lines[1] -cnotmatch '\AVERTRES 0x[0-9a-f]{8}\z' -or
        $lines[2] -cnotmatch '\AJOB_ID 0x[0-9a-f]{8}\z' -or
        $lines[3] -cne 'GDI_SUBMITTED 0x00000003') {
        throw 'Expected a complete three-page GDI submission receipt.'
    }
    $id = [Convert]::ToUInt32($lines[2].Substring(9), 16)
    if ($id -eq 0) { throw 'The GDI receipt contained job ID zero.' }
    return $id
}

function Wait-TestJob([string] $Queue, [uint32] $Id, [string] $Capture) {
    $clock = [Diagnostics.Stopwatch]::StartNew()
    do {
        $jobs = @(Get-PrintJob -PrinterName $Queue | Where-Object { $_.ID -eq $Id })
        if ($jobs.Count -eq 1) {
            $job = $jobs[0]
            $status = @($job.JobStatus) -split '\s*,\s*'
            $bits = [uint32]0
            $numeric = [uint32]::TryParse([string]$job.JobStatus, [ref]$bits)
            if ($job.DocumentName -ne 'M1136 Collate Validation') { throw 'The retained job name differs from the GDI probe.' }
            if ($status -contains 'Error' -or $status -contains 'Deleted' -or $status -contains 'Blocked' -or
                ($numeric -and ($bits -band 0x0306))) {
                throw "The GDI job failed: $($job.JobStatus)"
            }
            if ($status -contains 'Printed' -or $status -contains 'Completed' -or $status -contains 'Complete' -or
                ($numeric -and ($bits -band 0x1080))) {
                if ((Get-Item -LiteralPath $Capture).Length -le 0) { throw 'The capture file is empty.' }
                return $job
            }
        }
        Start-Sleep -Milliseconds 500
    } while ($clock.Elapsed.TotalSeconds -lt 90)
    throw 'The GDI job did not reach a captured terminal state.'
}

function Invoke-PrintAcceptance([string] $Directory, [string] $Media) {
    $queue = 'M1136 GDI Validation'
    $name = 'M1136 Independent Print'
    $output = 'C:\M1136-GDI-Lab'
    $port = Join-Path $output 'collated.zjs'
    $trace = Join-Path $output 'gdi.log'
    $arch = if ([Environment]::Is64BitOperatingSystem) { 'x64' } else { 'x86' }
    $probe = Join-Path $Media "gdi/$arch/print_spooler_gdi.exe"
    if ((Get-Service Spooler).Status -ne 'Running' -or -not (Test-Path -LiteralPath $probe -PathType Leaf)) {
        throw 'The Spooler and the native GDI test executable are required.'
    }
    $inputFiles = Confirm-SignedInput $Directory $Media
    if ((Test-Path -LiteralPath $output) -or
        @(Get-Printer | Where-Object Name -eq $queue).Count -or
        @(Get-PrinterPort | Where-Object Name -eq $port).Count -or
        @(Get-PrinterDriver | Where-Object Name -eq $name).Count -or
        @(Get-PublishedPrintPackage $inputFiles.hash).Count) {
        throw 'The acceptance paths or driver already exist in this guest.'
    }
    New-Item -Path $output -ItemType Directory | Out-Null
    $row = [ordered]@{result = 'print-acceptance-incomplete'; queue = $queue; port = $port; rollback_complete = $false}
    $queueAdded = $portAdded = $driverAdded = $false
    $package = $null
    try {
        $stageOutput = & pnputil.exe /add-driver $inputFiles.path
        $stageWait = $LASTEXITCODE
        $stageOutput | Set-Content -LiteralPath (Join-Path $output 'pnputil-add.log')
        $packages = @(Get-PublishedPrintPackage $inputFiles.hash)
        if ($packages.Count -eq 1) {
            $package = $packages[0]
            $row['published_inf'] = $package.Driver
        }
        if ($stageWait -ne 0 -or $null -eq $package) { throw "Driver store staging was not confirmed ($stageWait)." }

        $driverAdded = $true
        Add-PrinterDriver -Name $name -InfPath $package.OriginalFileName
        $portAdded = $true
        Add-PrinterPort -Name $port
        $queueAdded = $true
        Add-Printer -Name $queue -DriverName $name -PortName $port -PrintProcessor M1136Imf -Datatype IMF -KeepPrintedJobs
        $process = Start-Process -FilePath $probe -PassThru -RedirectStandardOutput $trace `
            -RedirectStandardError (Join-Path $output 'gdi.stderr')
        if (-not $process.WaitForExit(120000)) {
            $process.Kill()
            $process.WaitForExit()
            throw 'The GDI test application exceeded its timeout.'
        }
        if ($process.ExitCode -ne 0) { throw "The GDI test application returned $($process.ExitCode)." }
        $id = Get-GdiJobId $trace
        $job = Wait-TestJob $queue $id $port
        $row['job_id'] = $id
        $row['job_status'] = [string]$job.JobStatus
        $row['capture_sha256'] = (Get-FileHash -LiteralPath $port -Algorithm SHA256).Hash
        $row['result'] = 'file-capture-ready-for-independent-verification'
    } finally {
        try {
            if ($queueAdded -and @(Get-Printer | Where-Object Name -eq $queue).Count) { Remove-Printer -Name $queue }
            if ($portAdded -and @(Get-PrinterPort | Where-Object Name -eq $port).Count) { Remove-PrinterPort -Name $port }
            if ($driverAdded -and @(Get-PrinterDriver | Where-Object Name -eq $name).Count) { Remove-PrinterDriver -Name $name }
            if ($null -ne $package) {
                $deleteOutput = & pnputil.exe /delete-driver $package.Driver
                $deleteWait = $LASTEXITCODE
                $deleteOutput | Set-Content -LiteralPath (Join-Path $output 'pnputil-delete.log')
                if ($deleteWait -ne 0 -or @(Get-PublishedPrintPackage $inputFiles.hash).Count) {
                    throw "Driver store rollback was not confirmed ($deleteWait)."
                }
            }
            if (@(Get-Printer | Where-Object Name -eq $queue).Count -or
                @(Get-PrinterPort | Where-Object Name -eq $port).Count -or
                @(Get-PrinterDriver | Where-Object Name -eq $name).Count) { throw 'Test spooler resources remain.' }
            $row['rollback_complete'] = $true
        } finally {
            $row | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $output 'acceptance.json') -Encoding ASCII
        }
    }
    $row | ConvertTo-Json
}

if ($MyInvocation.InvocationName -ne '.') {
    Invoke-PrintAcceptance $SignedDirectory $PSScriptRoot
}
