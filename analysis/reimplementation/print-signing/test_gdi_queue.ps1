# SPDX-License-Identifier: GPL-2.0-or-later
# Stage the signed candidate, run the file-port GDI test, then remove the test resources.
[CmdletBinding()]
param([Parameter(Mandatory = $true)][string] $SignedDirectory, [switch] $EnableBidi, [switch] $RequireProcessorCaps)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

function Confirm-SignedInput([string] $Directory, [string] $Media, [string] $Arch) {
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
    $processorArch = if ($Arch -eq 'x64') { 'amd64' } else { 'x86' }
    $monitor = $null
    if ($null -ne $manifest.PSObject.Properties['language_monitor']) {
        if ($manifest.language_monitor -cne 'M1136 Independent Language Monitor') {
            throw 'Unexpected print language monitor.'
        }
        $monitor = [ordered]@{
            name = $manifest.language_monitor
            dll = $manifest.files."$processorArch/m1136_print_monitor.dll".sha256.ToLowerInvariant()
            status = $manifest.files."$processorArch/m1136-status.exe".sha256.ToLowerInvariant()
        }
    }
    return [ordered]@{path = Join-Path $driver 'm1136print.inf'; hash = $manifest.files.'m1136print.inf'.sha256;
        processorHash = $manifest.files."$processorArch/m1136_print_processor.dll".sha256.ToLowerInvariant();
        catalogHash = $receipt.catalog_sha256.ToLowerInvariant(); monitor = $monitor }
}

function Get-M1136MonitorRegistration {
    [M1136PrintProcessorProbe]::GetLanguageMonitorDll()
}

function Get-M1136MonitorPaths {
    [ordered]@{dll = Join-Path ([Environment]::SystemDirectory) 'm1136_print_monitor.dll'
               status = Join-Path ([Environment]::SystemDirectory) 'm1136-status.exe'}
}

function Confirm-M1136MonitorRegistration([string] $Registration, [string] $Path) {
    if ([string]::IsNullOrEmpty($Registration) -or
        ($Registration -ine [IO.Path]::GetFileName($Path) -and $Registration -ine $Path)) {
        throw 'The language monitor does not point to the candidate DLL.'
    }
}

function Confirm-M1136MonitorFile([string] $Path, [string] $Hash) {
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() -cne $Hash) {
        throw "The installed language monitor file differs from the signed input: $Path"
    }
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

function Confirm-PrintStoreCatalog([string] $StoreInf, [string] $ExpectedHash) {
    $catalog = Join-Path (Split-Path -Parent $StoreInf) 'm1136print.cat'
    $catalogHash = (Get-FileHash -LiteralPath $catalog -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($catalogHash -cne $ExpectedHash) { throw 'The staged print catalog differs from the signed input.' }
    return $catalogHash
}

function Get-M1136ProcessorRegistration {
    $environment = if ([Environment]::Is64BitOperatingSystem) { 'Windows x64' } else { 'Windows NT x86' }
    $key = "HKLM:\SYSTEM\CurrentControlSet\Control\Print\Environments\$environment\Print Processors\M1136Imf"
    $registered = [M1136PrintProcessorProbe]::IsRegistered()
    if ($registered -ne (Test-Path -LiteralPath $key)) { throw 'Spooler and registry disagree on the M1136 print processor.' }
    if ($registered) {
        $driver = Get-ItemPropertyValue -LiteralPath $key -Name Driver
        if ($driver -isnot [string] -or [string]::IsNullOrWhiteSpace($driver)) { throw 'Invalid M1136 print processor driver value.' }
        return $driver
    }
}

function Get-M1136ProcessorPath {
    Join-Path ([M1136PrintProcessorProbe]::GetDirectory()) 'm1136_print_processor.dll'
}

function Set-M1136ProcessorRegistration([string] $Path, [bool] $Enable) {
    if ($Enable) { [M1136PrintProcessorProbe]::Register($Path) }
    else { [M1136PrintProcessorProbe]::RemoveRegistration() }
}

function Confirm-M1136Processor([string] $Path, [string] $ExpectedHash, [string] $Registration) {
    if ($Registration -and $Registration -ne [IO.Path]::GetFileName($Path) -and $Registration -ne $Path) {
        throw 'The M1136 print processor points to a different DLL.'
    }
    $hash = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($hash -cne $ExpectedHash) { throw 'The installed M1136 print processor differs from the signed input.' }
    return $hash
}

function Get-PrintQueueEvidence([string] $Queue, [string] $Driver, [string] $Port, [string] $PublishedInf, $InputFiles, [bool] $BidiEnabled) {
    $packages = @(Get-PublishedPrintPackage $InputFiles.hash)
    if ($packages.Count -ne 1 -or $packages[0].Driver -ne $PublishedInf) {
        throw 'The driver store no longer reports the staged M1136 INF.'
    }
    $catalogHash = Confirm-PrintStoreCatalog $packages[0].OriginalFileName $InputFiles.catalogHash

    $queues = @(Get-CimInstance -ClassName Win32_Printer -Filter "Name = '$Queue'")
    if ($queues.Count -ne 1 -or $queues[0].Name -ne $Queue) { throw 'Expected one matching Spooler queue.' }
    $actual = $queues[0]
    if ($actual.DriverName -ne $Driver -or $actual.PortName -ne $Port -or
        $actual.PrintProcessor -ne 'M1136Imf' -or $actual.PrintJobDataType -ne 'IMF' -or
        -not $actual.Local -or $actual.Shared -or -not ($actual.Attributes -band 0x100)) {
        throw 'The Spooler queue is not bound to the requested local IMF file port and driver.'
    }
    $binding = [ordered]@{ queue = $Queue; driver = $Driver; port = $Port; processor = 'M1136Imf'; datatype = 'IMF';
        local = $true; shared = $false; keep_printed_jobs = $true; published_inf = $PublishedInf.ToLowerInvariant();
        catalog_sha256 = $catalogHash }
    if ($null -ne $InputFiles.monitor) {
        $monitor = [M1136PrintProcessorProbe]::GetQueueLanguageMonitor($Queue)
        $actualBidi = [bool]($actual.Attributes -band 0x800)
        if ($monitor -cne $InputFiles.monitor.name -or $actualBidi -ne $BidiEnabled) {
            throw 'The file-port queue did not retain its driver monitor association and requested bidi setting.'
        }
        $binding['language_monitor'] = $monitor
        $binding['bidi_enabled'] = $actualBidi
    }
    $binding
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

function Get-QueueProcessorCapabilities([string] $Queue) {
    [M1136PrintProcessorProbe]::GetQueueProcessorCapabilities($Queue)
}

function Invoke-PrintAcceptance([string] $Directory, [string] $Media, [bool] $BidiEnabled = $false,
    [bool] $CheckProcessorCaps = $false) {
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
    $inputFiles = Confirm-SignedInput $Directory $Media $arch
    if ($BidiEnabled -and $null -eq $inputFiles.monitor) {
        throw 'Bidirectional capture requires the signed language monitor candidate.'
    }
    $monitorPaths = if ($null -ne $inputFiles.monitor) { Get-M1136MonitorPaths }
    if ((Test-Path -LiteralPath $output) -or
        @(Get-Printer | Where-Object Name -eq $queue).Count -or
        @(Get-PrinterPort | Where-Object Name -eq $port).Count -or
        @(Get-PrinterDriver | Where-Object Name -eq $name).Count -or
        @(Get-PublishedPrintPackage $inputFiles.hash).Count -or (Get-M1136ProcessorRegistration)) {
        throw 'The acceptance paths or driver already exist in this guest.'
    }
    if ($null -ne $inputFiles.monitor -and ((Get-M1136MonitorRegistration) -or
        (Test-Path -LiteralPath $monitorPaths.dll) -or (Test-Path -LiteralPath $monitorPaths.status))) {
        throw 'The language monitor or its files already exist in this guest.'
    }
    New-Item -Path $output -ItemType Directory | Out-Null
    $row = [ordered]@{result = 'print-acceptance-incomplete'; queue = $queue; port = $port; rollback_complete = $false;
        processor_before_install = $false}
    if ($null -ne $inputFiles.monitor) {
        $row['monitor_before_install'] = $false
        $row['bidi_enabled'] = $BidiEnabled
    }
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
        $null = Confirm-PrintStoreCatalog $package.OriginalFileName $inputFiles.catalogHash

        $driverAdded = $true
        Add-PrinterDriver -Name $name -InfPath $package.OriginalFileName
        if ($null -ne $inputFiles.monitor) {
            Confirm-M1136MonitorRegistration (Get-M1136MonitorRegistration) $monitorPaths.dll
            Confirm-M1136MonitorFile $monitorPaths.dll $inputFiles.monitor.dll
            Confirm-M1136MonitorFile $monitorPaths.status $inputFiles.monitor.status
            $row['monitor_sha256'] = $inputFiles.monitor.dll
            $row['status_sha256'] = $inputFiles.monitor.status
        }
        $processorPath = Get-M1136ProcessorPath
        $registration = Get-M1136ProcessorRegistration
        if (-not $registration) {
            $null = Confirm-M1136Processor $processorPath $inputFiles.processorHash
            Set-M1136ProcessorRegistration $processorPath $true
            $registration = Get-M1136ProcessorRegistration
        }
        if (-not $registration) { throw 'Spooler did not register the M1136 print processor.' }
        $row['processor_architecture'] = $arch
        $row['processor_sha256'] = Confirm-M1136Processor $processorPath $inputFiles.processorHash $registration
        $portAdded = $true
        Add-PrinterPort -Name $port
        $queueAdded = $true
        Add-Printer -Name $queue -DriverName $name -PortName $port -PrintProcessor M1136Imf -Datatype IMF -KeepPrintedJobs
        if ($null -ne $inputFiles.monitor) {
            [M1136PrintProcessorProbe]::SetQueueBidi($queue, $BidiEnabled)
        }
        $row['binding_before'] = Get-PrintQueueEvidence $queue $name $port $package.Driver $inputFiles $BidiEnabled
        if ($CheckProcessorCaps) { $row['processor_caps_before'] = Get-QueueProcessorCapabilities $queue }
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
        $registration = Get-M1136ProcessorRegistration
        if (-not $registration) { throw 'The M1136 print processor registration disappeared during the job.' }
        $null = Confirm-M1136Processor $processorPath $inputFiles.processorHash $registration
        $row['binding_after'] = Get-PrintQueueEvidence $queue $name $port $package.Driver $inputFiles $BidiEnabled
        if ($CheckProcessorCaps) { $row['processor_caps_after'] = Get-QueueProcessorCapabilities $queue }
        $row['job_id'] = $id
        $row['job_status'] = [string]$job.JobStatus
        $row['capture_sha256'] = (Get-FileHash -LiteralPath $port -Algorithm SHA256).Hash
        $row['result'] = 'file-capture-ready-for-independent-verification'
    } finally {
        try {
            if ($queueAdded -and @(Get-Printer | Where-Object Name -eq $queue).Count) { Remove-Printer -Name $queue }
            if ($portAdded -and @(Get-PrinterPort | Where-Object Name -eq $port).Count) { Remove-PrinterPort -Name $port }
            if ($driverAdded -and @(Get-PrinterDriver | Where-Object Name -eq $name).Count) { Remove-PrinterDriver -Name $name }
            if ($driverAdded) {
                if ($null -ne $inputFiles.monitor) {
                    $monitorRegistration = Get-M1136MonitorRegistration
                    if ($monitorRegistration) {
                        Confirm-M1136MonitorRegistration $monitorRegistration $monitorPaths.dll
                        Confirm-M1136MonitorFile $monitorPaths.dll $inputFiles.monitor.dll
                        [M1136PrintProcessorProbe]::RemoveLanguageMonitor()
                    }
                }
                $registration = Get-M1136ProcessorRegistration
                if ($registration) {
                    $processorPath = Get-M1136ProcessorPath
                    $null = Confirm-M1136Processor $processorPath $inputFiles.processorHash $registration
                    Set-M1136ProcessorRegistration $processorPath $false
                }
            }
            if ($null -ne $package) {
                $deleteOutput = & pnputil.exe /delete-driver $package.Driver
                $deleteWait = $LASTEXITCODE
                $deleteOutput | Set-Content -LiteralPath (Join-Path $output 'pnputil-delete.log')
                if ($deleteWait -ne 0) {
                    throw "Driver store rollback was not confirmed ($deleteWait)."
                }
            }
            if (@(Get-PublishedPrintPackage $inputFiles.hash).Count) { throw 'A matching print package remains in the driver store.' }
            if (@(Get-Printer | Where-Object Name -eq $queue).Count -or
                @(Get-PrinterPort | Where-Object Name -eq $port).Count -or
                @(Get-PrinterDriver | Where-Object Name -eq $name).Count) { throw 'Test spooler resources remain.' }
            $row['processor_after_rollback'] = [bool](Get-M1136ProcessorRegistration)
            if ($row.processor_after_rollback) { throw 'The test print processor is still registered.' }
            if ($null -ne $inputFiles.monitor) {
                $row['monitor_after_rollback'] = [bool](Get-M1136MonitorRegistration)
                if ($row.monitor_after_rollback) { throw 'The test language monitor is still registered.' }
                foreach ($member in $monitorPaths.Keys) {
                    $candidateFile = $monitorPaths[$member]
                    if (Test-Path -LiteralPath $candidateFile) {
                        Confirm-M1136MonitorFile $candidateFile $inputFiles.monitor[$member]
                        Remove-Item -LiteralPath $candidateFile
                    }
                    if (Test-Path -LiteralPath $candidateFile) { throw "Language monitor file remains: $candidateFile" }
                }
                $row['monitor_files_after_rollback'] = $false
            }
            $row['rollback_complete'] = $true
        } finally {
            $row | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $output 'acceptance.json') -Encoding ASCII
        }
    }
    $row | ConvertTo-Json -Depth 4
}

if ($MyInvocation.InvocationName -ne '.') {
    if ([Environment]::Is64BitOperatingSystem -and -not [Environment]::Is64BitProcess) { throw 'Run from native Windows PowerShell.' }
    if (-not ('M1136PrintProcessorProbe' -as [type])) { Add-Type -Path (Join-Path $PSScriptRoot 'PrintProcessorProbe.cs') }
    Invoke-PrintAcceptance $SignedDirectory $PSScriptRoot ([bool]$EnableBidi) ([bool]$RequireProcessorCaps)
}
