[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true)][string]$ExePath,
    [Parameter(Mandatory = $true)][string]$UserSid,
    [Parameter(Mandatory = $true)][string]$StartupLink,
    [Parameter(Mandatory = $true)][string]$LogPath
)
$ErrorActionPreference = 'Stop'
$printerName = 'Python Document Printer'
$pipePort = '\\.\pipe\PythonPdfPrinter'
$warnings = [Collections.Generic.List[string]]::new()
try {
    $ExePath = [IO.Path]::GetFullPath($ExePath)
    if ([IO.Path]::GetFileName($ExePath) -ne 'PDF Printer.exe') { throw 'Unexpected application filename.' }
    if ($UserSid -notmatch '^S-\d(-\d+)+$') { throw 'Invalid Windows user identity.' }
    $StartupLink = [IO.Path]::GetFullPath($StartupLink)
    if ([IO.Path]::GetFileName($StartupLink) -ne 'PDF Printer.lnk') { throw 'Unexpected startup shortcut name.' }
    $appKey = "Registry::HKEY_USERS\$UserSid\Software\Microsoft\Windows\CurrentVersion\Uninstall\PythonPdfPrinter"
    $registration = Get-ItemProperty -LiteralPath $appKey -ErrorAction SilentlyContinue
    if ($registration -and $registration.DisplayIcon -ne $ExePath) { throw 'The registered app is at another location. No changes made.' }
    if (Test-Path -LiteralPath $StartupLink) {
        $shell = New-Object -ComObject WScript.Shell
        $shortcut = $shell.CreateShortcut($StartupLink)
        if ($shortcut.TargetPath -ne $ExePath) { throw 'The startup shortcut points to another app. No changes made.' }
    }
    $printer = Get-Printer -Name $printerName -ErrorAction SilentlyContinue
    if ($printer -and $printer.PortName -ne $pipePort) { throw 'The printer has an unexpected port. No changes made.' }
    $jobs = @(Get-PrintJob -PrinterName $printerName -ErrorAction SilentlyContinue)
    if ($jobs.Count -gt 0) { throw 'A print job is active. Wait until printing finishes and try uninstalling again.' }

    # Preview checks the real targets without stopping processes or changing anything.
    if ($WhatIfPreference) {
        [PSCustomObject]@{ Executable = $ExePath; Printer = $printerName; Port = $pipePort;
                          StartupShortcut = $StartupLink; Registration = $appKey;
                          SavedPDFs = 'Preserved'; ExecutableAction = 'Stop only; keep file'; RemoveDataFolders = $false } | ConvertTo-Json
        exit 0
    }
    if (-not $PSCmdlet.ShouldProcess($ExePath, 'Stop PDF Printer, remove its configuration, and keep the EXE and saved PDFs')) { exit 0 }

    try {
        $stopEvent = [Threading.EventWaitHandle]::OpenExisting('Local\PythonPdfPrinterStop')
        try { $stopEvent.Set() | Out-Null } finally { $stopEvent.Dispose() }
    } catch [Threading.WaitHandleCannotBeOpenedException] { }

    # The elevated launcher and app must exit before removing their printer configuration.
    $deadline = (Get-Date).AddSeconds(20)
    do {
        $running = @(Get-CimInstance Win32_Process -Filter "name = 'PDF Printer.exe'" | Where-Object ExecutablePath -EQ $ExePath)
        if ($running.Count -eq 0) { break }
        Start-Sleep -Milliseconds 200
    } while ((Get-Date) -lt $deadline)
    if ($running.Count -gt 0) { throw 'PDF Printer is still running. Quit it from the tray, then try again.' }

    if ($printer) { Remove-Printer -Name $printerName }
    if (-not (Get-Printer | Where-Object PortName -EQ $pipePort)) {
        for ($attempt = 0; $attempt -lt 3; $attempt++) {
            if (-not (Get-PrinterPort -Name $pipePort -ErrorAction SilentlyContinue)) { break }
            try { Remove-PrinterPort -Name $pipePort; break }
            catch {
                if ($attempt -eq 2) { $warnings.Add('Windows still holds the unused printer port. It can be removed after restarting Windows.') }
                else { Start-Sleep -Milliseconds 250 }
            }
        }
    }
    Add-Type -AssemblyName Microsoft.VisualBasic
    if (Test-Path -LiteralPath $StartupLink) {
        [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($StartupLink, 'OnlyErrorDialogs', 'SendToRecycleBin')
    }
    # This key has no child keys; never remove a broader registry branch.
    if (Test-Path -LiteralPath $appKey) { Remove-Item -LiteralPath $appKey -Force }
    $message = 'PDF Printer was stopped and its printer and startup entry were removed. Your EXE and saved PDFs were kept.'
    if ($warnings.Count) { $message += "`n`n" + ($warnings -join "`n") }
    try { $message | Set-Content -LiteralPath $LogPath } catch { }
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show($message, 'PDF Printer uninstalled') | Out-Null
    exit 0
} catch {
    $message = 'Uninstall did not finish: ' + $_.Exception.Message
    try { $message | Set-Content -LiteralPath $LogPath } catch { }
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show($message, 'PDF Printer uninstall') | Out-Null
    exit 1
}
