# PDF Printer

A Windows PDF printer with a modern interface and system tray. Uses the built-in **Microsoft Print to PDF** driver. No PDF24, Ghostscript, or separate Python installation is needed when using the EXE.

## Use

1. Open **PDF Printer.exe** in the parent `test` folder.
2. On a new computer, a required setup screen appears. Click **Install printer** and approve Windows administrator access. This creates `Python Document Printer` and its local port; the default printer stays unchanged. The dashboard and print receiver start only after installation is verified. Declining approval leaves setup open so you can retry or exit. Even a background launch shows this setup screen if the printer is missing.
3. Print from your application to **Python Document Printer**.
4. A **Save your PDF** window appears automatically. Choose the filename and destination, then save. The last folder and **Open PDF after saving** option are remembered.

Closing the dashboard hides it to the system tray. Right-click its icon to reopen it, open the output folder, or quit. Opening the EXE again reopens the running instance. Use `PDF Printer.exe --background` to start directly in the tray. There is no automatic startup task.

The **Create test PDF** button sends a real test page through the Windows printer queue. Recent PDFs have an **Open** button, and search filters by filename or folder. Multiple completed jobs show save windows one at a time.

## Files and compatibility

- Backup PDFs are retained in `%LOCALAPPDATA%\PythonPdfPrinter\PDFs`, including when choosing **Save later**. Remove old backup copies when no longer needed.
- Incomplete or failed incoming print data remains in `%LOCALAPPDATA%\PythonPdfPrinter\jobs`.
- Preferences and recent file locations are in `%LOCALAPPDATA%\PythonPdfPrinter\settings.json`.
- Keep the app running in one Windows login session while printing. It is a tray app, not a Windows service.
- Microsoft Print to PDF must be available in Windows. Printer setup attempts to enable it if it is missing; Windows may require a restart.
- Some applications may omit virtual printers. Windows spooler testing does not establish DWG FastView compatibility.
- Windows may restrict foreground activation; the taskbar flashes if Windows refuses focus. The save window is raised briefly, not permanently pinned above other apps.
- The local named pipe rejects remote clients.

## Build and check

For source use, install `requirements.txt` with Python 3.13. Run `Start Printer.cmd` to launch the source version. Install PyInstaller and run `build.ps1` to build a single-file EXE in the parent folder.

`python verify_ui.py` runs hidden interaction checks. `PDF Printer.exe --self-test` performs a hidden real-print check of the packaged UI, system tray, receiver and Microsoft driver. It writes `%LOCALAPPDATA%\PythonPdfPrinter\exe-self-test.json` and a backup test PDF.

## Remove

Click **Uninstall** in the app, or use **Windows Settings > Apps > Installed apps > PDF Printer > Uninstall**. Confirm and approve the Windows administrator prompt. The uninstaller stops the tray app, removes `Python Document Printer`, its startup shortcut, and its Windows app registration. It also removes the dedicated port when Windows releases it; if the port is still held, the completion message explains that it can be removed after restarting Windows.

The **EXE stays in its current folder**. Saved PDFs, preferences, and developer source files are kept. Opening the EXE again registers the app and shows required printer setup if its printer was removed. Uninstalling is blocked while a print job is active.
