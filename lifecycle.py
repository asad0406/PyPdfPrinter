"""Windows Apps registration and detached uninstaller launcher."""
import argparse
import csv
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import winreg

from backend import BASE, NO_WINDOW

APP_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\PythonPdfPrinter"


def register(executable):
    executable = Path(executable).resolve()
    values = {"DisplayName": "PDF Printer", "DisplayVersion": "1.1.0",
              "Publisher": "Python PDF Printer", "DisplayIcon": str(executable),
              "InstallLocation": str(executable.parent),
              "UninstallString": subprocess.list2cmdline([str(executable), "--uninstall"])}
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, APP_KEY) as key:
        for name, value in values.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        for name in ("NoModify", "NoRepair"):
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 1)


def user_context():
    result = subprocess.run(["whoami.exe", "/user", "/fo", "csv", "/nh"], capture_output=True,
                            text=True, check=True, timeout=10, creationflags=NO_WINDOW)
    sid = next(csv.reader(result.stdout.strip().splitlines()))[1]
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    shell.SHGetFolderPathW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR]
    buffer = ctypes.create_unicode_buffer(32768)
    if shell.SHGetFolderPathW(None, 7, None, 0, buffer) != 0:
        raise OSError("Cannot locate the Windows startup folder.")
    return sid, Path(buffer.value) / "PDF Printer.lnk"


def uninstall_arguments(executable):
    sid, startup = user_context()
    return ["--target", str(Path(executable).resolve()), "--user-sid", sid,
            "--startup-link", str(startup), "--log", str(BASE / "uninstall.log")]


def prepare_uninstall(arguments):
    parser = argparse.ArgumentParser()
    for option in ("target", "user-sid", "startup-link", "log"):
        parser.add_argument("--" + option, required=True)
    options = parser.parse_args(arguments)
    target = Path(options.target).resolve()
    if target != Path(sys.executable).resolve() or target.name != "PDF Printer.exe":
        raise ValueError("The uninstaller target does not match this executable.")
    if not ctypes.windll.shell32.IsUserAnAdmin():
        raise PermissionError("Administrator approval is required to remove the printer.")
    # Copy the helper out of the one-file extraction directory before this EXE exits.
    directory = Path(tempfile.mkdtemp(prefix="PDFPrinterUninstall-"))
    helper = directory / "uninstall.ps1"
    shutil.copy2(Path(__file__).resolve().parent / "uninstall.ps1", helper)
    subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(helper),
                      "-ExePath", str(target), "-UserSid", options.user_sid,
                      "-StartupLink", options.startup_link, "-LogPath", options.log],
                     creationflags=NO_WINDOW, close_fds=True)


def confirm_uninstall():
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.MessageBoxW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]
    user.MessageBoxW.restype = ctypes.c_int
    return user.MessageBoxW(None,
        "Stop PDF Printer and remove its printer entry and automatic startup?\n\nYour EXE and all saved PDFs will be kept.",
        "Uninstall PDF Printer", 0x4 | 0x20 | 0x10000) == 6
