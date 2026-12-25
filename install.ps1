param([switch]$NoPause)
$ErrorActionPreference = 'Stop'
$exitCode = 0
$printerName = 'Python Document Printer'
$driverName = 'Microsoft Print To PDF'
$pipePort = '\\.\pipe\PythonPdfPrinter'
try {
    $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Administrator access is required to create the printer.'
    }
    $driver = Get-PrinterDriver -Name $driverName -ErrorAction SilentlyContinue
    if (-not $driver) {
        Enable-WindowsOptionalFeature -Online -FeatureName Printing-PrintToPDFServices-Features -All -NoRestart | Out-Null
        $driver = Get-PrinterDriver -Name $driverName -ErrorAction Stop
    }
    $existing = Get-Printer -Name $printerName -ErrorAction SilentlyContinue
    if ($existing -and $existing.PortName -ne $pipePort) { throw 'A printer with this name uses a different port. No changes made.' }
    if (-not (Get-PrinterPort -Name $pipePort -ErrorAction SilentlyContinue)) { Add-PrinterPort -Name $pipePort }
    if ($existing) { Set-Printer -Name $printerName -DriverName $driverName }
    else { Add-Printer -Name $printerName -DriverName $driverName -PortName $pipePort }
    Get-Printer -Name $printerName | Format-List Name, DriverName, PortName, PrinterStatus
    Write-Host 'Printer ready. Keep PDF Printer running in the system tray.' -ForegroundColor Green
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    $exitCode = 1
}
if (-not $NoPause) { Read-Host 'Press Enter to close' }
exit $exitCode
