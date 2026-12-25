"""Local Windows print receiver. Uses only the Microsoft Print to PDF driver."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from datetime import datetime
import os
from pathlib import Path
import queue
import subprocess
import threading
import uuid

NAME = "Python Document Printer"
PIPE = r"\\.\pipe\PythonPdfPrinter"
BASE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PythonPdfPrinter"
JOBS = BASE / "jobs"
PDFS = BASE / "PDFs"
NO_WINDOW = 0x08000000


class Receiver:
    def __init__(self, events: queue.Queue):
        self.events = events
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        k = self.kernel
        k.CreateNamedPipeW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                      wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                                      wintypes.DWORD, ctypes.c_void_p]
        k.CreateNamedPipeW.restype = wintypes.HANDLE
        k.ConnectNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        k.ConnectNamedPipe.restype = wintypes.BOOL
        k.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                               ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        k.ReadFile.restype = wintypes.BOOL
        k.DisconnectNamedPipe.argtypes = [wintypes.HANDLE]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        self.busy = threading.Event()

    def run(self):
        JOBS.mkdir(parents=True, exist_ok=True)
        PDFS.mkdir(parents=True, exist_ok=True)
        while True:
            # First-instance protection; accept local clients only.
            handle = self.kernel.CreateNamedPipeW(PIPE, 1 | 0x80000, 8, 1, 65536, 65536, 0, None)
            if handle == ctypes.c_void_p(-1).value:
                self.events.put(("error", f"Cannot start printer receiver: {ctypes.WinError(ctypes.get_last_error())}"))
                return
            source = None
            try:
                self.events.put(("ready", None))
                ok = self.kernel.ConnectNamedPipe(handle, None)
                if not ok and ctypes.get_last_error() != 535:
                    raise ctypes.WinError(ctypes.get_last_error())
                self.busy.set()
                self.events.put(("receiving", None))
                stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
                source = JOBS / f"{stamp}_{uuid.uuid4().hex[:6]}.incoming"
                buffer = ctypes.create_string_buffer(65536)
                read = wintypes.DWORD()
                total = 0
                with source.open("wb") as stream:
                    while True:
                        ok = self.kernel.ReadFile(handle, buffer, len(buffer), ctypes.byref(read), None)
                        if not ok:
                            if ctypes.get_last_error() in (109, 232):
                                break
                            raise ctypes.WinError(ctypes.get_last_error())
                        if not read.value:
                            break
                        stream.write(buffer.raw[:read.value])
                        total += read.value
                if not total:
                    source.unlink(missing_ok=True)
                    continue
                with source.open("rb") as stream:
                    if stream.read(5) != b"%PDF-":
                        raise RuntimeError("The printer did not send a PDF. Use Printer setup to select the Microsoft driver.")
                target = PDFS / f"Document_{stamp}_{uuid.uuid4().hex[:4]}.pdf"
                source.replace(target)
                self.events.put(("pdf", target))
            except Exception as exc:
                detail = f"{exc}"
                if source and source.exists():
                    detail += f"\n\nPrint data is safe at:\n{source}"
                self.events.put(("error", detail))
            finally:
                self.busy.clear()
                self.kernel.DisconnectNamedPipe(handle)
                self.kernel.CloseHandle(handle)


def print_test_page():
    script = r'''
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$document = [System.Drawing.Printing.PrintDocument]::new()
$document.PrinterSettings.PrinterName = 'Python Document Printer'
$document.DocumentName = 'PDF Printer test page'
$document.PrintController = [System.Drawing.Printing.StandardPrintController]::new()
$document.add_PrintPage({
    param($sender, $page)
    $title = [System.Drawing.Font]::new('Segoe UI', 24)
    $body = [System.Drawing.Font]::new('Segoe UI', 12)
    try {
        $page.Graphics.DrawString('Your PDF printer is ready.', $title, [System.Drawing.Brushes]::Black, 72, 90)
        $page.Graphics.DrawString('Printed through Windows. Saved by Python.', $body, [System.Drawing.Brushes]::DimGray, 72, 150)
        $page.Graphics.DrawString('Microsoft Print to PDF - no PDF24 required.', $body, [System.Drawing.Brushes]::DimGray, 72, 185)
        $page.HasMorePages = $false
    } finally { $title.Dispose(); $body.Dispose() }
})
try { $document.Print() } finally { $document.Dispose() }
'''
    result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", script], capture_output=True,
                            text=True, errors="replace", timeout=60, creationflags=NO_WINDOW)
    if result.returncode:
        raise RuntimeError(result.stderr[-1800:] or "Test printing failed. Run Printer setup first.")


def foreground(window):
    window.deiconify()
    window.update_idletasks()
    window.lift()
    window.attributes("-topmost", True)
    window.focus_force()
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user.GetAncestor.restype = wintypes.HWND
    user.SetForegroundWindow.argtypes = [wintypes.HWND]
    user.SetForegroundWindow.restype = wintypes.BOOL
    user.FlashWindow.argtypes = [wintypes.HWND, wintypes.BOOL]
    handle = user.GetAncestor(window.winfo_id(), 2)
    if not user.SetForegroundWindow(handle):
        user.FlashWindow(handle, True)
    window.after(1400, lambda: window.winfo_exists() and window.attributes("-topmost", False))


class SingleInstance:
    """A second launch asks the existing tray app to reopen."""
    def __init__(self):
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        self.k.CreateMutexW.restype = wintypes.HANDLE
        self.k.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        self.k.CreateEventW.restype = wintypes.HANDLE
        self.k.SetEvent.argtypes = [wintypes.HANDLE]
        self.k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self.k.CloseHandle.argtypes = [wintypes.HANDLE]
        self.mutex = self.k.CreateMutexW(None, False, r"Local\PythonPdfPrinterApp")
        if not self.mutex:
            raise ctypes.WinError(ctypes.get_last_error())
        self.existing = ctypes.get_last_error() == 183
        self.event = self.k.CreateEventW(None, False, False, r"Local\PythonPdfPrinterShow")
        if not self.event:
            raise ctypes.WinError(ctypes.get_last_error())
        self.stop_event = self.k.CreateEventW(None, True, False, r"Local\PythonPdfPrinterStop")
        if not self.stop_event:
            raise ctypes.WinError(ctypes.get_last_error())
        if self.existing:
            self.k.SetEvent(self.event)

    def show_requested(self):
        return self.k.WaitForSingleObject(self.event, 0) == 0

    def stop_requested(self):
        return self.k.WaitForSingleObject(self.stop_event, 0) == 0

    def close(self):
        self.k.CloseHandle(self.stop_event)
        self.k.CloseHandle(self.event)
        self.k.CloseHandle(self.mutex)
