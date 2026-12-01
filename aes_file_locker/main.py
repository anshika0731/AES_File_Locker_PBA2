"""
AES File Locker - PBA 2: AES-256 file encryption locker for hospital patient files.

Run:   python main.py
Needs: pip install -r requirements.txt
"""

import os
import sys
import tkinter as tk
from tkinter import messagebox

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def enable_sharp_text_on_windows():
    """Without this, Windows blurs the window on high-DPI (125% / 150%) screens."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass


def missing_packages():
    missing = []
    for module, package in (("Crypto", "pycryptodome"), ("PIL", "pillow")):
        try:
            __import__(module)
        except ImportError:
            missing.append(package)
    return missing


def main():
    enable_sharp_text_on_windows()
    missing = missing_packages()
    if missing:
        msg = f"Missing packages: {', '.join(missing)}\n\nInstall them with:\n  pip install {' '.join(missing)}"
        print(msg)
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("AES File Locker", msg)
        return

    try:                                    # optional drag-and-drop support
        from tkinterdnd2 import TkinterDnD
        root, dnd = TkinterDnD.Tk(), True
    except Exception:
        root, dnd = tk.Tk(), False

    from ui.app import App
    App(root, dnd)
    root.mainloop()


if __name__ == "__main__":
    main()
