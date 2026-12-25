"""CustomTkinter views; no printing or filesystem changes in this module."""
from pathlib import Path
import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageDraw

BG = "#F5F7FB"
INK = "#172133"
MUTED = "#778297"
BLUE = "#365CF5"
LINE = "#E7EBF2"
ctk.set_appearance_mode("light")


def icon_image():
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((2, 2, 62, 62), radius=15, fill=BLUE)
    draw.rounded_rectangle((18, 11, 46, 53), radius=4, fill="white")
    for y in (24, 32, 40):
        draw.line((24, y, 40, y), fill=BLUE, width=3)
    return image


def button(parent, text, command=None, primary=False, **kwargs):
    return ctk.CTkButton(parent, text=text, command=command, height=38, corner_radius=8,
                         font=("Segoe UI", 12), fg_color=BLUE if primary else "white",
                         hover_color="#284AD9" if primary else "#EDF1F9",
                         text_color="white" if primary else INK,
                         border_width=0 if primary else 1, border_color=LINE, **kwargs)


class Dashboard:
    def __init__(self, root, app):
        self.root, self.app = root, app
        self.paths = []
        root.title("PDF Printer")
        root.geometry("980x630")
        root.minsize(850, 550)
        root.configure(fg_color=BG)
        root.grid_rowconfigure(0, weight=1)
        root.grid_columnconfigure(1, weight=1)
        sidebar = ctk.CTkFrame(root, width=190, fg_color="white", corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand.pack(fill="x", padx=20, pady=(28, 34))
        self.icon = ctk.CTkImage(icon_image(), size=(30, 30))
        ctk.CTkLabel(brand, text="", image=self.icon, width=30).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(brand, text="PDF Printer", font=("Segoe UI", 17, "bold"), text_color=INK).pack(side="left")
        ctk.CTkLabel(sidebar, text="WORKSPACE", text_color=MUTED, font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", padx=25, pady=(0, 10))
        ctk.CTkButton(sidebar, text="  Documents", height=40, corner_radius=8, anchor="w",
                     font=("Segoe UI", 12, "bold"), fg_color="#EDF1FF", hover_color="#E1E8FF",
                     text_color=BLUE, command=self.reset_search).pack(fill="x", padx=14)
        button(sidebar, "  Output folder", app.open_folder, anchor="w").pack(fill="x", padx=14, pady=7)
        bottom = ctk.CTkFrame(sidebar, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=14, pady=20)
        button(bottom, "Printer setup", app.install).pack(fill="x", pady=(0, 8))
        button(bottom, "Hide to tray", app.hide).pack(fill="x")
        button(bottom, "Uninstall", app.uninstall).pack(fill="x", pady=(8, 0))
        ctk.CTkLabel(bottom, text="LOCAL & PRIVATE", font=("Segoe UI", 9, "bold"), text_color=MUTED).pack(pady=(18, 0))
        content = ctk.CTkFrame(root, fg_color=BG, corner_radius=0)
        content.grid(row=0, column=1, sticky="nsew", padx=30, pady=26)
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(4, weight=1)
        ctk.CTkLabel(content, text="WORKSPACE   /   DOCUMENTS", font=("Segoe UI", 10, "bold"), text_color=MUTED, anchor="w").grid(row=0, column=0, sticky="ew")
        title = ctk.CTkFrame(content, fg_color="transparent")
        title.grid(row=1, column=0, sticky="ew", pady=(14, 22))
        left = ctk.CTkFrame(title, fg_color="transparent")
        left.pack(side="left")
        ctk.CTkLabel(left, text="Print to PDF", font=("Segoe UI", 27, "bold"), text_color=INK).pack(anchor="w")
        ctk.CTkLabel(left, text="A home for your printed documents.", font=("Segoe UI", 12), text_color=MUTED).pack(anchor="w", pady=(4, 0))
        self.test_button = button(title, "Create test PDF", app.test_page, primary=True, width=128)
        self.test_button.pack(side="right", padx=(12, 0))
        card = ctk.CTkFrame(content, fg_color="white", border_width=1, border_color=LINE, corner_radius=12)
        card.grid(row=2, column=0, sticky="ew", pady=(0, 23))
        self.dot = ctk.CTkLabel(card, text="●", text_color="#22A06B", font=("Segoe UI", 21), width=30)
        self.dot.pack(side="left", padx=(16, 9), pady=22)
        group = ctk.CTkFrame(card, fg_color="transparent")
        group.pack(side="left", fill="x", expand=True, padx=(0, 16), pady=16)
        ctk.CTkLabel(group, text="Python Document Printer", text_color=INK, font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
        self.status = tk.StringVar(value="Starting printer…")
        ctk.CTkLabel(group, textvariable=self.status, text_color=MUTED, font=("Segoe UI", 11), anchor="w", wraplength=440, justify="left").pack(fill="x", pady=(3, 0))
        tools = ctk.CTkFrame(content, fg_color="transparent")
        tools.grid(row=3, column=0, sticky="ew", pady=(0, 12))
        ctk.CTkLabel(tools, text="Recent documents", font=("Segoe UI", 15, "bold"), text_color=INK).pack(side="left")
        self.search = ctk.CTkEntry(tools, placeholder_text="Search documents…", width=190, height=34,
                                    fg_color="white", border_color=LINE, corner_radius=8, font=("Segoe UI", 11))
        self.search.pack(side="right")
        self.search.bind("<KeyRelease>", lambda event: self.render())
        self.list = ctk.CTkScrollableFrame(content, fg_color="white", corner_radius=12,
                                          border_width=1, border_color=LINE, scrollbar_button_color="#D9DFEA")
        self.list.grid(row=4, column=0, sticky="nsew")
        ctk.CTkLabel(content, text="Close this window to keep running in the tray. Your save window appears automatically.",
                     text_color=MUTED, font=("Segoe UI", 10), anchor="w", wraplength=610).grid(row=5, column=0, sticky="ew", pady=(16, 0))
        self.render()

    def reset_search(self):
        self.search.delete(0, "end")
        self.render()

    def render(self, paths=None):
        if paths is not None:
            self.paths = list(paths)
        for child in self.list.winfo_children():
            child.destroy()
        query = self.search.get().strip().lower()
        visible = [path for path in self.paths if query in str(path).lower()]
        if not visible:
            title = "No matching documents" if query else "Your PDFs will appear here"
            subtitle = "Try another search." if query else "Print a document or create a test PDF to get started."
            ctk.CTkLabel(self.list, text=title, font=("Segoe UI", 16, "bold"), text_color=INK).pack(pady=(56, 5))
            ctk.CTkLabel(self.list, text=subtitle, font=("Segoe UI", 12), text_color=MUTED).pack(pady=(0, 56))
        for path in visible:
            row = ctk.CTkFrame(self.list, fg_color="white", corner_radius=0)
            row.pack(fill="x", padx=12, pady=3)
            ctk.CTkLabel(row, text="PDF", width=42, height=46, corner_radius=8,
                         fg_color="#FFF0EF", text_color="#D85A50", font=("Segoe UI", 10, "bold")).pack(side="left", padx=(4, 14), pady=12)
            text = ctk.CTkFrame(row, fg_color="transparent")
            text.pack(side="left", fill="x", expand=True)
            name = path.name if len(path.name) < 44 else path.name[:27] + "…" + path.name[-13:]
            folder = str(path.parent)
            folder = folder if len(folder) < 61 else folder[:15] + "…" + folder[-43:]
            ctk.CTkLabel(text, text=name, font=("Segoe UI", 13, "bold"), text_color=INK, anchor="w").pack(fill="x")
            ctk.CTkLabel(text, text=folder, font=("Segoe UI", 11), text_color=MUTED, anchor="w").pack(fill="x")
            button(row, "Open", lambda p=path: self.app.open_pdf(p), width=62).pack(side="right", padx=6)


class SetupGate(ctk.CTkFrame):
    """Covers the dashboard until printer setup has been verified."""
    def __init__(self, root, install, quit_app):
        super().__init__(root, fg_color=BG, corner_radius=0)
        self.place(x=0, y=0, relwidth=1, relheight=1)
        card = ctk.CTkFrame(self, fg_color="white", corner_radius=16,
                            border_width=1, border_color=LINE, width=550)
        card.place(relx=0.5, rely=0.5, anchor="center")
        self.icon = ctk.CTkImage(icon_image(), size=(48, 48))
        ctk.CTkLabel(card, text="", image=self.icon).pack(pady=(28, 14))
        ctk.CTkLabel(card, text="Set up your PDF printer", font=("Segoe UI", 23, "bold"),
                     text_color=INK).pack(padx=32)
        self.description = ctk.CTkLabel(card, text="Checking your Windows printer configuration…",
                                        font=("Segoe UI", 12), text_color=MUTED, wraplength=430, justify="center")
        self.description.pack(padx=34, pady=(10, 16))
        self.detail = ctk.CTkLabel(card, text="", font=("Segoe UI", 11), text_color="#B35335",
                                  wraplength=430, justify="center")
        self.detail.pack(padx=34, pady=(0, 12))
        self.install_button = button(card, "Checking…", install, primary=True, width=230)
        self.install_button.configure(state="disabled")
        self.install_button.pack(padx=34, pady=(0, 10))
        button(card, "Exit", quit_app, width=230).pack(padx=34, pady=(0, 28))
        self.lift()

    def required(self, error=""):
        self.description.configure(text="Install the printer to start using PDF Printer.\nWindows will ask for administrator approval once.")
        self.detail.configure(text=error)
        self.install_button.configure(text="Install printer", state="normal")

    def installing(self):
        self.description.configure(text="Approve the Windows prompt to install your printer.\nSetup will continue automatically afterward.")
        self.detail.configure(text="")
        self.install_button.configure(text="Installing…", state="disabled")

    def checking(self):
        self.description.configure(text="Verifying the printer installation…")
        self.detail.configure(text="")
        self.install_button.configure(text="Verifying…", state="disabled")


class SaveWindow(ctk.CTkToplevel):
    def __init__(self, root, source: Path, folder: Path, open_after: bool, on_save, on_later, on_browse):
        super().__init__(root)
        self.withdraw()
        self.title("Save your PDF")
        self.configure(fg_color=BG)
        self.resizable(False, False)
        width, height = 620, 460
        scale = self._get_window_scaling()
        x = max(0, int((self.winfo_screenwidth() / scale - width) / 2))
        y = max(0, int((self.winfo_screenheight() / scale - height) / 2 - 30))
        self.geometry(f"{width}x{height}+{x}+{y}")
        content = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        content.pack(fill="both", expand=True, padx=28, pady=24)
        ctk.CTkLabel(content, text="READY TO SAVE", font=("Segoe UI", 10, "bold"), text_color=BLUE).pack(anchor="w")
        ctk.CTkLabel(content, text="Save your PDF", font=("Segoe UI", 25, "bold"), text_color=INK).pack(anchor="w", pady=(5, 3))
        ctk.CTkLabel(content, text="Choose a name and a destination for your document.", font=("Segoe UI", 12), text_color=MUTED).pack(anchor="w", pady=(0, 22))
        ctk.CTkLabel(content, text="File name", font=("Segoe UI", 12, "bold"), text_color=INK).pack(anchor="w")
        self.filename = tk.StringVar(value=source.name)
        self.name_entry = ctk.CTkEntry(content, textvariable=self.filename, height=42, corner_radius=8,
                                      fg_color="white", border_color=LINE, font=("Segoe UI", 13))
        self.name_entry.pack(fill="x", pady=(6, 16))
        ctk.CTkLabel(content, text="Destination folder", font=("Segoe UI", 12, "bold"), text_color=INK).pack(anchor="w")
        self.location = tk.StringVar(value=str(folder))
        row = ctk.CTkFrame(content, fg_color="transparent")
        row.pack(fill="x", pady=(6, 18))
        self.folder_entry = ctk.CTkEntry(row, textvariable=self.location, height=40, fg_color="white",
                                        border_color=LINE, corner_radius=8, font=("Segoe UI", 12))
        self.folder_entry.pack(side="left", fill="x", expand=True)
        button(row, "Browse…", on_browse, width=90).pack(side="right", padx=(8, 0))
        self.open_after = tk.BooleanVar(value=open_after)
        ctk.CTkCheckBox(content, text="Open PDF after saving", variable=self.open_after, font=("Segoe UI", 12),
                        text_color=MUTED, fg_color=BLUE, hover_color=BLUE, border_width=2,
                        checkbox_width=18, checkbox_height=18).pack(anchor="w")
        actions = ctk.CTkFrame(content, fg_color="transparent")
        actions.pack(side="bottom", fill="x", pady=(22, 0))
        self.later_button = button(actions, "Save later", on_later, width=100)
        self.later_button.pack(side="left")
        self.save_button = button(actions, "Save PDF", on_save, primary=True, width=130)
        self.save_button.pack(side="right")
        self.protocol("WM_DELETE_WINDOW", on_later)
        self.bind("<Return>", lambda event: on_save())
        self.bind("<Escape>", lambda event: on_later())
