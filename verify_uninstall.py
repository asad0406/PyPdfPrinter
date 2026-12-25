"""Check uninstall registration and preview real targets without removing anything."""
from pathlib import Path
import json
import subprocess
from unittest.mock import MagicMock, patch
import lifecycle


def main():
    executable = Path(__file__).resolve().parent.parent / "PDF Printer.exe"
    values = {}
    key = MagicMock()
    key.__enter__.return_value = key
    with patch.object(lifecycle.winreg, "CreateKey", return_value=key), \
         patch.object(lifecycle.winreg, "SetValueEx", side_effect=lambda _, name, __, kind, value: values.update({name: value})):
        lifecycle.register(executable)
    assert values["DisplayName"] == "PDF Printer"
    assert values["UninstallString"] == subprocess.list2cmdline([str(executable), "--uninstall"])
    assert values["NoModify"] == values["NoRepair"] == 1
    sid, startup = lifecycle.user_context()
    before = executable.stat()
    script = Path(__file__).resolve().parent / "uninstall.ps1"
    result = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                             "-ExePath", str(executable), "-UserSid", sid, "-StartupLink", str(startup),
                             "-LogPath", str(lifecycle.BASE / "uninstall.log"), "-WhatIf"],
                            capture_output=True, text=True, timeout=30, creationflags=lifecycle.NO_WINDOW)
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout)
    assert plan["ExecutableAction"] == "Stop only; keep file"
    assert plan["SavedPDFs"] == "Preserved"
    assert not plan["RemoveDataFolders"]
    assert plan["Executable"] == str(executable)
    after = executable.stat()
    assert (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns)
    assert startup.exists()
    print("PASS: Windows Apps registration and uninstall preview; EXE, startup shortcut and saved data unchanged.")


if __name__ == "__main__":
    main()
