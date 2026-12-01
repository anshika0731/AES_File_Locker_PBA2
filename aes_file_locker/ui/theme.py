"""theme.py - colours, fonts and ttk styles for the whole app (one place to restyle)."""

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

C = {
    "bg":          "#0B1120",   # window background
    "sidebar":     "#080D1A",
    "card":        "#111A2E",
    "card_hi":     "#17223B",   # hover / selected
    "border":      "#1E2A44",
    "input":       "#0C1426",
    "text":        "#E2E8F0",
    "muted":       "#8B9BB4",
    "faint":       "#55657F",
    "accent":      "#14B8A6",   # teal - primary actions, success
    "accent_hi":   "#2DD4BF",
    "accent_dark": "#042F2B",
    "danger":      "#EF4444",
    "danger_hi":   "#F87171",
    "warn":        "#F59E0B",
    "info":        "#3B82F6",
    "purple":      "#A78BFA",
}

UI_FONTS = ["Segoe UI", "SF Pro Text", "Helvetica Neue", "Inter", "Ubuntu",
            "Cantarell", "DejaVu Sans", "Helvetica", "Arial"]
MONO_FONTS = ["Cascadia Mono", "Consolas", "SF Mono", "Menlo", "JetBrains Mono",
              "DejaVu Sans Mono", "Courier New"]

F = {}   # filled in by init(): F["h1"], F["body"], ...
SCALE = 1.0   # display scaling: 1.0 at 100 %, 1.5 at 150 % (set by init)


def px(n: float) -> int:
    """Convert a size designed for 100 % scaling into real pixels."""
    return int(round(n * SCALE))


def _pick(candidates, available):
    for name in candidates:
        if name in available:
            return name
    return "TkDefaultFont"


def init(root: tk.Tk) -> None:
    """Create the named fonts and ttk styles. Call once after the root window exists."""
    global SCALE
    SCALE = max(1.0, root.winfo_fpixels("1i") / 96)
    families = set(tkfont.families(root))
    ui, mono = _pick(UI_FONTS, families), _pick(MONO_FONTS, families)

    F.update({
        "logo":    tkfont.Font(root, family=ui, size=15, weight="bold"),
        "h1":      tkfont.Font(root, family=ui, size=20, weight="bold"),
        "h2":      tkfont.Font(root, family=ui, size=12, weight="bold"),
        "body":    tkfont.Font(root, family=ui, size=10),
        "body_b":  tkfont.Font(root, family=ui, size=10, weight="bold"),
        "small":   tkfont.Font(root, family=ui, size=9),
        "small_b": tkfont.Font(root, family=ui, size=9, weight="bold"),
        "nav":     tkfont.Font(root, family=ui, size=11),
        "btn":     tkfont.Font(root, family=ui, size=10, weight="bold"),
        "big_btn": tkfont.Font(root, family=ui, size=12, weight="bold"),
        "mono":    tkfont.Font(root, family=mono, size=10),
        "mono_s":  tkfont.Font(root, family=mono, size=9),
        "stat":    tkfont.Font(root, family=ui, size=18, weight="bold"),
    })

    root.configure(bg=C["bg"])
    root.option_add("*Font", F["body"])

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Dark.Vertical.TScrollbar", gripcount=0, borderwidth=0,
                    background=C["border"], troughcolor=C["input"],
                    bordercolor=C["input"], arrowcolor=C["muted"],
                    lightcolor=C["border"], darkcolor=C["border"])
    style.map("Dark.Vertical.TScrollbar", background=[("active", C["faint"])])
