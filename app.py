"""PDF Printer desktop and tray application."""
from __future__ import annotations

from collections import deque
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import threading
import traceback
import customtkinter as ctk
import pystray
import lifecycle
from tkinter import filedialog, messagebox

from backend import BASE, JOBS, PDFS, NO_WINDOW, Receiver, SingleInstance, foreground, print_test_page
from ui import Dashboard, SaveWindow, SetupGate, icon_image

HERE = Path(__file__).resolve().parent
SETTINGS = BASE / "settings.json"


def read_settings():
    try:
        data = json.loads(SETTINGS.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def valid_filename(name):
    reserved = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}
    return bool(name and not name.endswith((".", " ")) and name.split(".")[0].upper() not in reserved
                and not any(c in name for c in '<>:"/\\|?*') and not any(ord(c) < 32 for c in name))


def run_elevated_setup(action="--install-printer", extra_args=()):
    class ShellInfo(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND),
                    ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                    ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                    ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    shell.ShellExecuteExW.argtypes = [ctypes.POINTER(ShellInfo)]
    shell.ShellExecuteExW.restype = wintypes.BOOL
    info = ShellInfo()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x40  # Keep the process handle so completion is known.
    info.lpVerb = "runas"
    # Elevate the application itself so Windows identifies the installer as PDF Printer.
    info.lpFile = sys.executable
    args = [action, *extra_args] if getattr(sys, "frozen", False) else [str(HERE / "app.py"), action, *extra_args]
    info.lpParameters = subprocess.list2cmdline(args)
    info.nShow = 0
    if not shell.ShellExecuteExW(ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    try:
        kernel.WaitForSingleObject(info.hProcess, 0xFFFFFFFF)
        code = wintypes.DWORD()
        if not kernel.GetExitCodeProcess(info.hProcess, ctypes.byref(code)) or code.value:
            raise RuntimeError("The requested setup operation did not finish. No administrator approval may have been granted.")
    finally:
        kernel.CloseHandle(info.hProcess)


class App:
    def __init__(self, root, instance=None, diagnostics=False, start_services=True):
        self.root, self.instance = root, instance
        self.diagnostics = diagnostics
        self.events = queue.Queue()
        self.receiver = Receiver(self.events)
        self.pending = deque()
        self.save_window = None
        self.current_source = None
        self.settings = read_settings()
        recent = self.settings.get("recent", [])
        self.recent = [Path(p) for p in recent[:30] if isinstance(p, str) and Path(p).is_file()] if isinstance(recent, list) else []
        self.setup_running = False
        self.printer_verified = False
        self.services_started = False
        self.start_services = start_services
        self.tray = None
        self.tray_failed = False
        self.ui = Dashboard(root, self)
        self.ui.render(self.recent)
        self.ui.test_button.configure(state="disabled")
        self.gate = SetupGate(root, self.install, self.quit)
        root.protocol("WM_DELETE_WINDOW", self.hide)
        self.apply_icon(root)
        if getattr(sys, "frozen", False) and not diagnostics:
            try:
                lifecycle.register(sys.executable)
            except OSError:
                pass
        if start_services:
            self.check_setup()
        root.after(200, self.poll)

    def apply_icon(self, window):
        try:
            icon = BASE / "printer.ico"
            if not icon.exists():
                icon_image().save(icon, sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])
            window.after(300, lambda: window.winfo_exists() and window.iconbitmap(str(icon)))
        except OSError:
            pass

    def persist(self):
        try:
            temporary = SETTINGS.with_suffix(".tmp")
            temporary.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
            temporary.replace(SETTINGS)
        except OSError:
            pass

    def add_recent(self, path):
        self.recent = [path] + [p for p in self.recent if p != path]
        self.recent = self.recent[:30]
        self.settings["recent"] = [str(p) for p in self.recent]
        self.persist()
        self.ui.render(self.recent)

    def start_tray(self):
        self.tray = pystray.Icon("PythonPdfPrinter", icon_image(), "PDF Printer - running",
            menu=pystray.Menu(
                pystray.MenuItem("Open PDF Printer", lambda icon, item: self.events.put(("show", None)), default=True),
                pystray.MenuItem("Open PDF folder", lambda icon, item: self.events.put(("folder", None))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Quit PDF Printer", lambda icon, item: self.events.put(("quit", None)))))
        def run():
            try:
                self.tray.run()
            except Exception as exc:
                self.events.put(("tray_error", str(exc)))
        threading.Thread(target=run, daemon=True).start()

    def show(self):
        if not self.diagnostics:
            foreground(self.save_window or self.root)

    def hide(self):
        if not self.printer_verified:
            self.quit()
            return
        if self.tray and self.tray.visible:
            self.root.withdraw()
        elif not self.tray_failed:
            self.ui.status.set("The tray icon is starting. Try again in a moment.")
        elif messagebox.askokcancel("Quit PDF Printer", "The tray is unavailable. Quit the printer?", parent=self.root):
            self.quit()

    def quit(self):
        if self.receiver.busy.is_set():
            messagebox.showinfo("Print in progress", "A print job is arriving. Wait until the save window appears before quitting.", parent=self.save_window or self.root)
            return False
        if self.save_window or self.pending:
            if not messagebox.askokcancel("Quit PDF Printer", "Some PDFs have not been saved to your chosen folder. Backup copies are safe in the PDF folder. Quit now?", parent=self.save_window or self.root):
                return False
        if self.tray:
            self.tray.stop()
        self.root.destroy()
        return True

    def uninstall(self):
        if self.setup_running:
            return
        if self.receiver.busy.is_set():
            messagebox.showinfo("Print in progress", "Wait for the current print job before uninstalling.", parent=self.save_window or self.root)
            return
        if not getattr(sys, "frozen", False):
            messagebox.showinfo("Uninstall", "Run PDF Printer.exe to uninstall the packaged app.", parent=self.root)
            return
        if not lifecycle.confirm_uninstall():
            return
        self.setup_running = True
        self.ui.status.set("Approve the Windows prompt to uninstall. Saved PDFs will be kept.")
        def remove():
            try:
                arguments = lifecycle.uninstall_arguments(sys.executable)
                run_elevated_setup("--prepare-uninstall", arguments)
            except Exception as exc:
                self.events.put(("uninstall_failed", str(exc)))
        threading.Thread(target=remove, daemon=True).start()

    def open_folder(self):
        try:
            os.startfile(PDFS)
        except OSError as exc:
            self.error(str(exc))

    def open_pdf(self, path):
        try:
            os.startfile(path)
        except OSError as exc:
            self.error(str(exc))

    def check_setup(self):
        def check():
            script = "$p = Get-Printer -Name 'Python Document Printer' -ErrorAction SilentlyContinue; if ($p -and $p.DriverName -eq 'Microsoft Print To PDF' -and $p.PortName -eq '\\\\.\\pipe\\PythonPdfPrinter') { exit 0 } else { exit 1 }"
            try:
                result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", script], timeout=30, creationflags=NO_WINDOW, capture_output=True)
                self.events.put(("configured", result.returncode == 0))
            except Exception:
                self.events.put(("configured", False))
        threading.Thread(target=check, daemon=True).start()

    def install(self):
        if self.setup_running:
            return
        self.setup_running = True
        if self.gate:
            self.gate.installing()
        self.ui.status.set("Approve the Windows administrator prompt to set up your printer.")
        def setup():
            try:
                run_elevated_setup()
                self.events.put(("setup_done", None))
            except Exception as exc:
                self.events.put(("setup_failed", str(exc)))
        threading.Thread(target=setup, daemon=True).start()

    def test_page(self):
        if not self.printer_verified:
            if self.gate and not self.diagnostics:
                foreground(self.root)
            return
        self.ui.test_button.configure(state="disabled")
        self.ui.status.set("Sending a test page through Windows…")
        def send():
            try:
                print_test_page()
            except Exception as exc:
                self.events.put(("error", str(exc)))
            finally:
                self.events.put(("test_done", None))
        threading.Thread(target=send, daemon=True).start()

    def next_save(self):
        if self.save_window or not self.pending:
            return
        source = self.pending.popleft()
        folder_value = self.settings.get("last_folder", str(Path.home() / "Documents"))
        folder = Path(folder_value) if isinstance(folder_value, str) else Path.home()
        if not folder.is_dir():
            folder = Path.home()
        self.current_source = source
        self.save_window = SaveWindow(self.root, source, folder, bool(self.settings.get("open_after_save", False)),
                                      self.save, self.save_later, self.browse)
        self.apply_icon(self.save_window)
        if not self.diagnostics:
            foreground(self.save_window)
            self.save_window.name_entry.focus_set()
            self.save_window.name_entry.select_range(0, len(source.stem))

    def browse(self):
        window = self.save_window
        location = window.location.get()
        selected = filedialog.askdirectory(parent=window, title="Choose destination folder",
                                           initialdir=location if Path(location).is_dir() else str(Path.home()))
        if selected:
            window.location.set(selected)
        window.lift()

    def finish_save(self):
        window = self.save_window
        self.save_window = None
        self.current_source = None
        window.destroy()
        self.root.after(150, self.next_save)

    def save_later(self):
        self.add_recent(self.current_source)
        self.ui.status.set("PDF kept in your output folder. Open it from Recent documents.")
        self.finish_save()

    def save(self):
        window, source = self.save_window, self.current_source
        name = window.filename.get().strip()
        if not valid_filename(name):
            messagebox.showerror("File name", "Enter a valid filename without special characters or path separators.", parent=window)
            window.name_entry.focus_set()
            return
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        folder = Path(window.location.get().strip()).expanduser()
        if not folder.is_dir():
            messagebox.showerror("Destination folder", "Choose an existing folder using Browse.", parent=window)
            return
        target = folder / name
        try:
            same = target.resolve() == source.resolve()
            if not same and target.exists() and not messagebox.askyesno("Replace PDF?", f"{name} already exists. Replace it?", parent=window):
                return
            if not same:
                shutil.copy2(source, target)
        except OSError as exc:
            messagebox.showerror("Could not save PDF", f"{exc}\n\nYour original PDF is safe. Choose another folder and try again.", parent=window)
            return
        open_after = window.open_after.get()
        self.settings.update(last_folder=str(folder), open_after_save=open_after)
        self.add_recent(target)
        self.ui.status.set(f"Saved: {target}")
        self.finish_save()
        if open_after:
            self.open_pdf(target)

    def error(self, text):
        if self.diagnostics:
            self.complete_diagnostic(error=text)
            return
        self.ui.status.set("A print job needs attention.")
        self.ui.dot.configure(text_color="#D85A50")
        self.show()
        messagebox.showerror("PDF Printer", text, parent=self.save_window or self.root)

    def poll(self):
        if self.instance and self.instance.stop_requested() and not self.receiver.busy.is_set():
            if self.tray:
                self.tray.stop()
            self.root.destroy()
            return
        if self.instance and self.instance.show_requested():
            self.show()
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "show":
                    self.show()
                elif kind == "folder":
                    self.open_folder()
                elif kind == "quit":
                    if self.quit():
                        return
                elif kind == "configured":
                    self.on_configured(value)
                    if self.diagnostics and not value:
                        return
                elif kind == "setup_done":
                    self.setup_running = False
                    if self.gate:
                        self.gate.checking()
                    self.check_setup()
                elif kind == "setup_failed":
                    self.setup_running = False
                    if self.gate:
                        self.gate.required("Setup did not finish. " + value)
                    else:
                        self.error(value)
                elif kind == "uninstall_failed":
                    self.setup_running = False
                    self.error(value)
                elif kind == "tray_error":
                    self.tray_failed = True
                    self.tray = None
                    if not self.diagnostics:
                        foreground(self.root)
                    self.ui.status.set("Tray unavailable. Keep this window open while printing.")
                elif kind == "receiving":
                    self.ui.status.set("Receiving your document…")
                elif kind == "test_done":
                    self.ui.test_button.configure(state="normal" if self.printer_verified else "disabled")
                elif kind == "error":
                    self.error(value)
                    if self.diagnostics:
                        return
                elif kind == "pdf":
                    self.pending.append(value)
                    self.ui.status.set("Your PDF is ready to save.")
                    self.next_save()
                    if self.diagnostics:
                        self.complete_diagnostic(pdf=value)
                        return
        except queue.Empty:
            pass
        self.root.after(200, self.poll)

    def on_configured(self, configured):
        self.printer_verified = configured
        self.ui.test_button.configure(state="normal" if configured else "disabled")
        self.ui.status.set("Ready to print. Select this printer in your application's Print dialog." if configured else "Install the printer to continue.")
        self.ui.dot.configure(text_color="#22A06B" if configured else "#E7A33D")
        if not configured:
            if self.diagnostics:
                self.complete_diagnostic(error="The printer is not configured.")
                return
            if not self.gate:
                self.gate = SetupGate(self.root, self.install, self.quit)
            self.gate.required()
            foreground(self.root)
            return
        if self.gate:
            self.gate.destroy()
            self.gate = None
        if self.start_services and not self.services_started:
            self.services_started = True
            self.start_tray()
            threading.Thread(target=self.receiver.run, daemon=True).start()
            if self.diagnostics:
                self.root.after(400, self.test_page)

    def complete_diagnostic(self, pdf=None, error=None):
        result = {"success": not bool(error), "error": error,
                  "tray_visible": bool(self.tray and self.tray.visible),
                  "save_form_created": self.save_window is not None}
        if pdf:
            with pdf.open("rb") as stream:
                result["pdf_header"] = stream.read(5).decode("ascii", errors="replace")
            result["pdf_bytes"] = pdf.stat().st_size
            result["pdf"] = str(pdf)
        (BASE / "exe-self-test.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        if self.tray:
            self.tray.stop()
        self.root.destroy()


def main():
    if "--prepare-uninstall" in sys.argv:
        lifecycle.prepare_uninstall(sys.argv[sys.argv.index("--prepare-uninstall") + 1:])
        return
    if "--uninstall" in sys.argv:
        if lifecycle.confirm_uninstall():
            try:
                run_elevated_setup("--prepare-uninstall", lifecycle.uninstall_arguments(sys.executable))
            except Exception as exc:
                root = ctk.CTk()
                root.withdraw()
                messagebox.showerror("Uninstall PDF Printer", str(exc), parent=root)
                root.destroy()
        return
    if "--install-printer" in sys.argv:
        result = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                 "-File", str(HERE / "install.ps1"), "-NoPause"], creationflags=NO_WINDOW)
        sys.exit(result.returncode)
    for directory in (BASE, JOBS, PDFS):
        directory.mkdir(parents=True, exist_ok=True)
    instance = SingleInstance()
    if instance.existing:
        instance.close()
        return
    root = ctk.CTk()
    diagnostics = "--self-test" in sys.argv
    if diagnostics or "--background" in sys.argv:
        root.withdraw()
    try:
        app = App(root, instance, diagnostics)
        if diagnostics:
            root.after(60000, lambda: app.complete_diagnostic(error="Print test timed out"))
        root.mainloop()
    except Exception as exc:
        (BASE / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        root.withdraw()
        messagebox.showerror("PDF Printer", str(exc), parent=root)
    finally:
        instance.close()


if __name__ == "__main__":
    main()
