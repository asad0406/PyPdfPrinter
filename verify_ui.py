"""Hidden integration checks. No test windows appear on the desktop."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import customtkinter as ctk
import app as application


def main():
    with tempfile.TemporaryDirectory(prefix="pdf-printer-test-") as directory:
        base = Path(directory)
        pdfs = base / "PDFs"
        pdfs.mkdir()
        output = base / "output"
        output.mkdir()
        source = pdfs / "original.pdf"
        source.write_bytes(b"%PDF-1.4\nUI fixture\n")
        with patch.object(application, "BASE", base), patch.object(application, "PDFS", pdfs), \
             patch.object(application, "SETTINGS", base / "settings.json"):
            root = ctk.CTk()
            root.withdraw()
            try:
                app = application.App(root, diagnostics=True, start_services=False)
                assert app.gate is not None
                assert app.ui.test_button.cget("state") == "disabled"
                with patch.object(application, "print_test_page") as send:
                    app.test_page()
                    send.assert_not_called()
                app.on_configured(True)
                assert app.gate is None and app.printer_verified
                assert app.ui.test_button.cget("state") == "normal"
                app.diagnostics = False
                with patch.object(application, "foreground") as activate:
                    app.on_configured(False)
                    activate.assert_called_once_with(root)
                assert app.gate is not None
                assert app.gate.install_button.cget("state") == "normal"
                app.events.put(("setup_failed", "Administrator approval was declined."))
                app.poll()
                assert "approval was declined" in app.gate.detail.cget("text")
                assert not app.printer_verified
                with patch.object(app, "check_setup") as check:
                    app.events.put(("setup_done", None))
                    app.poll()
                    check.assert_called_once()
                assert app.gate.install_button.cget("state") == "disabled"
                assert not app.printer_verified
                app.on_configured(True)
                assert app.gate is None
                app.diagnostics = True
                app.settings["last_folder"] = str(output)
                app.pending.append(source)
                app.next_save()
                dialog = app.save_window
                assert dialog is not None
                assert dialog.location.get() == str(output)
                dialog.filename.set("My drawing")
                dialog.save_button.invoke()
                target = output / "My drawing.pdf"
                assert target.read_bytes() == source.read_bytes()
                assert app.save_window is None
                assert app.settings["recent"][0] == str(target)
                assert app.settings["last_folder"] == str(output)
                assert source.exists()
                app.pending.extend([source, source])
                app.next_save()
                first = app.save_window
                app.next_save()
                assert app.save_window is first and len(app.pending) == 1
                first.filename.set("My drawing.pdf")
                with patch.object(application.messagebox, "askyesno", return_value=False):
                    app.save()
                    assert app.save_window is first
                first.later_button.invoke()
                app.next_save()
                assert app.save_window is not None and not app.pending
                app.ui.search.insert(0, "no matches")
                app.ui.render()
                app.ui.reset_search()
                app.tray = SimpleNamespace(visible=True)
                app.hide()
                assert root.state() == "withdrawn"
                with patch.object(application.sys, "frozen", True, create=True), \
                     patch.object(application.lifecycle, "confirm_uninstall", return_value=False), \
                     patch.object(application, "run_elevated_setup") as elevate:
                    app.uninstall()
                    elevate.assert_not_called()
                    assert not app.setup_running
                for name in ("", "CON.pdf", "NUL", "bad/path", "bad:name", "file.", "file "):
                    assert not application.valid_filename(name), name
                assert application.valid_filename("Drawing 01.pdf")
                print("PASS: mandatory setup, blocked printing, background prompt, declined-approval retry, post-install verification, save flow, search and tray hiding.")
            finally:
                root.destroy()


if __name__ == "__main__":
    main()
