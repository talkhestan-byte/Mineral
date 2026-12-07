"""Lightweight viewer for the exact three-copy Mineral print layout.

This utility only opens the bundled print-layout HTML in the Windows default
browser. It does not connect to the weighbridge, read/write a database, or issue
tickets.
"""
from pathlib import Path
import os
import shutil
import sys
import tempfile
import tkinter as tk
from tkinter import messagebox


def bundled_layout() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "preview_print_layout.html"


def main() -> None:
    source = bundled_layout()
    if not source.is_file():
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Mineral Print Preview", "قالب پیش‌نمایش پیدا نشد.")
        return

    target_dir = Path(tempfile.gettempdir()) / "MineralPrintPreview"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "preview_print_layout.html"
    shutil.copy2(source, target)
    logo_source = source.with_name("نشان سیاه سازمان ملی استاندارد.png")
    if logo_source.is_file():
        shutil.copy2(logo_source, target_dir / logo_source.name)

    try:
        os.startfile(str(target))
    except OSError as exc:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Mineral Print Preview", f"باز کردن پیش‌نمایش ناموفق بود:\n{exc}")


if __name__ == "__main__":
    main()
