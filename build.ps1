$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    python -c "from ui import icon_image; icon_image().save('printer.ico', sizes=[(16,16),(32,32),(48,48),(64,64)])"
    if ($LASTEXITCODE -ne 0) { throw 'Icon generation failed' }
    python -m PyInstaller --noconfirm --onefile --windowed --name 'PDF Printer' --icon printer.ico --distpath '..' --collect-data customtkinter --hidden-import pystray._win32 --exclude-module numpy --exclude-module psutil --add-data 'install.ps1;.' --add-data 'uninstall.ps1;.' app.py
    if ($LASTEXITCODE -ne 0) { throw 'Executable build failed' }
    Get-Item -LiteralPath '..\PDF Printer.exe' | Select-Object FullName,Length
} finally { Pop-Location }
