"""widgets.py - small reusable, custom-drawn widgets that give the app its modern look.

Plain tk widgets are restyled here (flat colours, hover effects, rounded bars)
so the app looks the same on Windows, macOS and Linux.
"""

from __future__ import annotations

import os
import time
import tkinter as tk
from tkinter import ttk
from typing import Callable, Iterable, Optional

from locker.crypto_engine import human_size
from ui import theme
from ui.theme import C, F, px


# ------------------------------------------------------------------ helpers
def label(parent, text="", font="body", fg="text", bg="card", **kw) -> tk.Label:
    return tk.Label(parent, text=text, font=F[font], fg=C.get(fg, fg), bg=C.get(bg, bg),
                    anchor="w", justify="left", **kw)


def enable_drop(widget: tk.Widget, on_drop: Callable[[list[str]], None]) -> bool:
    """Accept files dragged from Explorer/Finder (needs the optional tkinterdnd2 package)."""
    try:
        widget.drop_target_register("DND_Files")
        widget.dnd_bind("<<Drop>>", lambda e: on_drop(list(widget.tk.splitlist(e.data))))
        return True
    except Exception:          # tkinterdnd2 not installed -> click-to-browse still works
        return False


# ------------------------------------------------------------------ button
class FlatButton(tk.Label):
    """A flat, coloured button with hover effect (tk.Button ignores colours on macOS)."""

    KINDS = {   # kind: (background, hover background, text colour)
        "primary":   ("accent", "accent_hi", "#03201C"),
        "secondary": ("card_hi", "border", "text"),
        "ghost":     (None, "card_hi", "muted"),
        "danger":    ("danger", "danger_hi", "#FFFFFF"),
    }

    def __init__(self, parent, text: str, command: Optional[Callable] = None,
                 kind: str = "secondary", font: str = "btn", padx: int = 14, pady: int = 7):
        bg, hover, fg = self.KINDS[kind]
        self.base_bg = C[bg] if bg else parent.cget("bg")
        self.hover_bg = C[hover]
        self.fg = C.get(fg, fg)
        self.command = command
        self.enabled = True
        super().__init__(parent, text=text, bg=self.base_bg, fg=self.fg, font=F[font],
                         padx=padx, pady=pady, cursor="hand2")
        self.bind("<Enter>", lambda e: self.enabled and self.config(bg=self.hover_bg))
        self.bind("<Leave>", lambda e: self.config(bg=self.base_bg if self.enabled else C["border"]))
        self.bind("<ButtonRelease-1>", self._click)

    def _click(self, _event):
        if self.enabled and self.command:
            self.command()

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        self.config(bg=self.base_bg if enabled else C["border"],
                    fg=self.fg if enabled else C["faint"],
                    cursor="hand2" if enabled else "arrow")


# -------------------------------------------------------------------- card
class Card(tk.Frame):
    """Rounded-looking panel with an optional title row. Put content in `.body`."""

    def __init__(self, parent, title: str = "", subtitle: str = "", padding: int = 18):
        super().__init__(parent, bg=C["card"], highlightthickness=1,
                         highlightbackground=C["border"], highlightcolor=C["border"])
        if title:
            head = tk.Frame(self, bg=C["card"])
            head.pack(fill="x", padx=padding, pady=(padding - 4, 8))
            self.actions = tk.Frame(head, bg=C["card"])      # right-aligned buttons
            self.actions.pack(side="right", anchor="n")
            text = tk.Frame(head, bg=C["card"])
            text.pack(side="left", fill="x", expand=True)
            label(text, title, "h2").pack(anchor="w")
            if subtitle:
                label(text, subtitle, "small", "muted").pack(anchor="w")
        self.body = tk.Frame(self, bg=C["card"])
        self.body.pack(fill="both", expand=True, padx=padding, pady=(0 if title else padding, padding))


# ------------------------------------------------------------ progress bar
class ProgressBar(tk.Canvas):
    """Rounded progress / strength bar drawn on a canvas."""

    def __init__(self, parent, height: int = 8, color: str = "accent", bg: str = "card"):
        super().__init__(parent, height=height, width=40, bg=C[bg], highlightthickness=0, bd=0)
        self.value, self.color, self.h = 0.0, C[color], height
        self.bind("<Configure>", lambda e: self._draw())

    def set(self, value: float, color: Optional[str] = None) -> None:
        self.value = max(0.0, min(1.0, value))
        if color:
            self.color = C.get(color, color)
        self._draw()

    def _draw(self):
        self.delete("all")
        w, r = self.winfo_width(), self.h / 2
        if w < self.h:
            return
        self.create_line(r, r, w - r, r, width=self.h, capstyle="round", fill=C["border"])
        if self.value > 0:
            x = r + (w - 2 * r) * self.value
            self.create_line(r, r, max(x, r + 0.1), r, width=self.h, capstyle="round", fill=self.color)


# ------------------------------------------------------------------ toggle
class Toggle(tk.Frame):
    """iOS-style switch with a label."""

    def __init__(self, parent, text: str, variable: tk.BooleanVar, hint: str = ""):
        super().__init__(parent, bg=C["card"], cursor="hand2")
        self.var = variable
        self.canvas = tk.Canvas(self, width=px(40), height=px(22), bg=C["card"], highlightthickness=0)
        self.canvas.pack(side="left", padx=(0, 10))
        txt = tk.Frame(self, bg=C["card"])
        txt.pack(side="left", fill="x")
        widgets = [self, self.canvas, txt, label(txt, text, "body")]
        widgets[-1].pack(anchor="w")
        if hint:
            widgets.append(label(txt, hint, "small", "muted"))
            widgets[-1].pack(anchor="w")
        for w in widgets:
            w.bind("<Button-1>", lambda e: self.var.set(not self.var.get()))
        self.var.trace_add("write", lambda *a: self._draw())
        self._draw()

    def _draw(self):
        c, on, k = self.canvas, self.var.get(), theme.SCALE
        c.delete("all")
        track = C["accent"] if on else C["border"]
        c.create_oval(1 * k, 1 * k, 21 * k, 21 * k, fill=track, outline=track)
        c.create_oval(19 * k, 1 * k, 39 * k, 21 * k, fill=track, outline=track)
        c.create_rectangle(11 * k, 1 * k, 29 * k, 21 * k, fill=track, outline=track)
        x = 20 if on else 2
        c.create_oval((x + 1) * k, 3 * k, (x + 17) * k, 19 * k, fill="#FFFFFF", outline="")


# --------------------------------------------------------------- segmented
class Segmented(tk.Frame):
    """A row of mutually exclusive options (like radio buttons, but prettier)."""

    def __init__(self, parent, options: Iterable[str], variable: tk.StringVar,
                 command: Optional[Callable[[str], None]] = None):
        super().__init__(parent, bg=C["input"], highlightthickness=1,
                         highlightbackground=C["border"])
        self.var, self.command, self.items = variable, command, {}
        for opt in options:
            lbl = tk.Label(self, text=opt, font=F["body_b"], padx=14, pady=6, cursor="hand2")
            lbl.pack(side="left", fill="x", expand=True, padx=3, pady=3)
            lbl.bind("<Button-1>", lambda e, o=opt: self.var.set(o))
            self.items[opt] = lbl
        self.var.trace_add("write", lambda *a: self._refresh())
        self._refresh()

    def _refresh(self):
        for opt, lbl in self.items.items():
            sel = opt == self.var.get()
            lbl.config(bg=C["accent_dark"] if sel else C["input"],
                       fg=C["accent_hi"] if sel else C["muted"])
        if self.command:
            self.command(self.var.get())


# ----------------------------------------------------------- text entries
class TextField(tk.Frame):
    """Single-line input with a focus highlight. Use `.var` and `.entry`."""

    def __init__(self, parent, show: str = ""):
        super().__init__(parent, bg=C["input"], highlightthickness=1,
                         highlightbackground=C["border"], highlightcolor=C["accent"])
        self.var = tk.StringVar()
        self.entry = tk.Entry(self, textvariable=self.var, show=show, relief="flat", bd=0,
                              highlightthickness=0,
                              bg=C["input"], fg=C["text"], insertbackground=C["accent_hi"],
                              selectbackground=C["accent_dark"], selectforeground=C["text"],
                              font=F["mono"] if show else F["body"])
        self.entry.pack(side="left", fill="x", expand=True, padx=12, pady=9)
        self.entry.bind("<FocusIn>", lambda e: self.config(highlightbackground=C["accent"]))
        self.entry.bind("<FocusOut>", lambda e: self.config(highlightbackground=C["border"]))


def add_placeholder(field: TextField, text: str) -> None:
    """Grey hint text shown inside an empty field."""
    hint = tk.Label(field, text=text, bg=C["input"], fg=C["faint"], font=F["body"])

    def refresh(*_):
        if field.var.get():
            hint.place_forget()
        else:
            hint.place(x=13, rely=0.5, anchor="w")
    hint.bind("<Button-1>", lambda e: field.entry.focus_set())
    field.var.trace_add("write", refresh)
    refresh()


class PasswordField(TextField):
    """Masked password entry with a Show/Hide switch."""

    def __init__(self, parent):
        super().__init__(parent, show="•")
        self.eye = tk.Label(self, text="Show", font=F["small_b"], bg=C["input"],
                            fg=C["muted"], cursor="hand2", padx=10)
        self.eye.pack(side="right")
        self.eye.bind("<Button-1>", lambda e: self.toggle())

    def toggle(self):
        hidden = self.entry.cget("show") != ""
        self.entry.config(show="" if hidden else "•")
        self.eye.config(text="Hide" if hidden else "Show")


# --------------------------------------------------------------- file list
class FileList(tk.Frame):
    """List of chosen files. Shows a dashed drop zone when empty."""

    def __init__(self, parent, title: str, hint: str, on_browse: Callable,
                 on_drop: Callable[[list[str]], None]):
        super().__init__(parent, bg=C["card"])
        self.paths: list[str] = []
        self.title, self.hint, self.on_browse = title, hint, on_browse

        self.empty = tk.Canvas(self, bg=C["card"], highlightthickness=0, cursor="hand2", height=200)
        self.empty.bind("<Configure>", lambda e: self._draw_empty())
        self.empty.bind("<Button-1>", lambda e: on_browse())

        self.box = tk.Frame(self, bg=C["input"], highlightthickness=1, highlightbackground=C["border"])
        self.listbox = tk.Listbox(self.box, activestyle="none", relief="flat", bd=0,
                                  bg=C["input"], fg=C["text"], font=F["mono_s"],
                                  selectbackground=C["card_hi"], selectforeground=C["accent_hi"],
                                  highlightthickness=0, selectmode="extended")
        bar = ttk.Scrollbar(self.box, orient="vertical", command=self.listbox.yview,
                            style="Dark.Vertical.TScrollbar")
        self.listbox.config(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.listbox.pack(side="left", fill="both", expand=True, padx=8, pady=6)
        self.listbox.bind("<Delete>", lambda e: self.remove_selected())

        self.dnd = any([enable_drop(self.empty, on_drop), enable_drop(self.listbox, on_drop)])
        self._refresh()

    # -- data
    def add(self, paths: Iterable[str]) -> int:
        added = 0
        for p in paths:
            p = os.path.abspath(p)
            if os.path.isfile(p) and p not in self.paths:
                self.paths.append(p)
                added += 1
        self._refresh()
        return added

    def remove_selected(self):
        for i in reversed(self.listbox.curselection()):
            del self.paths[i]
        self._refresh()

    def clear(self):
        self.paths.clear()
        self._refresh()

    def total_size(self) -> int:
        return sum(os.path.getsize(p) for p in self.paths if os.path.exists(p))

    def set_status(self, index: int, symbol: str, color: str):
        """Mark a row with ✓ / ✗ / ! after it has been processed."""
        self.listbox.delete(index)
        self.listbox.insert(index, self._row(self.paths[index], symbol))
        self.listbox.itemconfig(index, fg=C[color])

    # -- drawing
    @staticmethod
    def _row(path: str, status: str = "•") -> str:
        name = os.path.basename(path)
        if len(name) > 42:
            name = name[:28] + "…" + name[-13:]
        size = human_size(os.path.getsize(path)) if os.path.exists(path) else "—"
        return f" {status}  {name:<43} {size:>9}"

    def _refresh(self):
        self.listbox.delete(0, "end")
        for p in self.paths:
            self.listbox.insert("end", self._row(p))
        if self.paths:
            self.empty.pack_forget()
            self.box.pack(fill="both", expand=True)
        else:
            self.box.pack_forget()
            self.empty.pack(fill="both", expand=True)

    def _draw_empty(self):
        c = self.empty
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        c.create_rectangle(2, 2, w - 3, h - 3, outline=C["faint"], dash=(6, 4), width=1)
        cx, cy = w / 2, h / 2 - 30
        # document icon with an up arrow
        c.create_polygon(cx - 20, cy - 26, cx + 8, cy - 26, cx + 20, cy - 14, cx + 20, cy + 26,
                         cx - 20, cy + 26, fill=C["card_hi"], outline=C["accent"], width=2)
        c.create_line(cx, cy + 14, cx, cy - 8, fill=C["accent_hi"], width=3)
        c.create_line(cx - 9, cy + 1, cx, cy - 9, cx + 9, cy + 1, fill=C["accent_hi"], width=3)
        title = self.title if not self.dnd else "Drop files here"
        c.create_text(cx, cy + 52, text=title, fill=C["text"], font=F["h2"])
        c.create_text(cx, cy + 76, text=self.hint if not self.dnd else "or click to browse — " + self.hint,
                      fill=C["muted"], font=F["small"])


# ----------------------------------------------------------------- log
class LogPanel(tk.Frame):
    """Timestamped activity log at the bottom of the window."""

    COLORS = {"info": "text", "ok": "accent_hi", "err": "danger_hi", "warn": "warn", "dim": "muted"}

    def __init__(self, parent):
        super().__init__(parent, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        head = tk.Frame(self, bg=C["card"])
        head.pack(fill="x", padx=14, pady=(8, 2))
        label(head, "ACTIVITY", "small_b", "muted").pack(side="left")
        FlatButton(head, "Clear", self.clear, kind="ghost", font="small_b", padx=8, pady=2).pack(side="right")
        self.text = tk.Text(self, height=5, bg=C["card"], fg=C["text"], font=F["mono_s"],
                            relief="flat", bd=0, wrap="word", highlightthickness=0,
                            state="disabled", cursor="arrow")
        self.text.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        self.text.tag_config("time", foreground=C["faint"])
        for tag, col in self.COLORS.items():
            self.text.tag_config(tag, foreground=C[col])

    def write(self, message: str, level: str = "info"):
        self.text.config(state="normal")
        self.text.insert("end", time.strftime("%H:%M:%S  "), "time")
        self.text.insert("end", message + "\n", level)
        self.text.see("end")
        self.text.config(state="disabled")

    def clear(self):
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        self.text.config(state="disabled")


# ------------------------------------------------------------ page parts
_subtitles: list = []      # page subtitles, hidden on short screens


def page_header(parent, title: str, subtitle: str) -> tk.Frame:
    head = tk.Frame(parent, bg=C["bg"])
    label(head, title, "h1", bg="bg").pack(anchor="w")
    sub = label(head, subtitle, "body", "muted", bg="bg")
    sub.pack(anchor="w", pady=(2, 0))
    _subtitles.append(sub)
    return head


def set_compact_headers(compact: bool) -> None:
    for sub in _subtitles:
        if compact:
            sub.pack_forget()
        else:
            sub.pack(anchor="w", pady=(2, 0))


class OutputPicker(tk.Frame):
    """'Save to' chooser: next to the original file (default) or a chosen folder."""

    def __init__(self, parent, default_text: str = "Same folder as each file"):
        from tkinter import filedialog
        super().__init__(parent, bg=C["card"])
        self.folder: Optional[str] = None
        self.default_text = default_text
        label(self, "Save to", "small_b", "muted").pack(anchor="w")
        row = tk.Frame(self, bg=C["card"])
        row.pack(fill="x", pady=(4, 0))
        self.path_lbl = label(row, default_text, "body")
        self.path_lbl.pack(side="left", fill="x", expand=True)
        self.reset_btn = FlatButton(row, "Reset", self.reset, kind="ghost", font="small_b", padx=8, pady=4)
        FlatButton(row, "Change…", lambda: self._choose(filedialog), kind="secondary",
                   font="small_b", padx=10, pady=4).pack(side="right")

    def _choose(self, filedialog):
        folder = filedialog.askdirectory(title="Choose output folder")
        if folder:
            self.folder = folder
            shown = folder if len(folder) < 34 else "…" + folder[-33:]
            self.path_lbl.config(text=shown)
            self.reset_btn.pack(side="right", padx=(4, 0))

    def reset(self):
        self.folder = None
        self.path_lbl.config(text=self.default_text)
        self.reset_btn.pack_forget()


class ActionBar(Card):
    """Status text + progress bar + big primary button + 'Open folder' after a run."""

    def __init__(self, parent, button_text: str, command: Callable, idle_text: str):
        super().__init__(parent, padding=14)
        self.button_text, self.idle_text = button_text, idle_text
        self.button = FlatButton(self.body, button_text, command, kind="primary",
                                 font="big_btn", padx=26, pady=11)
        self.button.pack(side="right")
        self.open_btn = FlatButton(self.body, "Open folder", None, kind="secondary", pady=11)
        self.left = left = tk.Frame(self.body, bg=C["card"])
        left.pack(side="left", fill="both", expand=True, padx=(0, 16))
        top = tk.Frame(left, bg=C["card"])
        top.pack(fill="x")
        self.status = label(top, idle_text, "body_b")
        self.status.pack(side="left")
        self.detail = label(top, "", "small", "muted")
        self.detail.pack(side="right")
        self.bar = ProgressBar(left, height=8)
        self.bar.pack(fill="x", pady=(10, 0))
        self.last_folder: Optional[str] = None

    def begin(self, text: str):
        self.button.set_enabled(False)
        self.open_btn.pack_forget()
        self.bar.set(0, "accent")
        self.status.config(text=text, fg=C["text"])
        self.detail.config(text="")

    def progress(self, fraction: float, text: str, detail: str = ""):
        self.bar.set(fraction)
        self.status.config(text=text)
        self.detail.config(text=detail)

    def finish(self, text: str, ok: bool, detail: str = "", folder: Optional[str] = None):
        self.button.set_enabled(True)
        self.bar.set(1.0, "accent" if ok else "danger")
        self.status.config(text=text, fg=C["accent_hi"] if ok else C["danger_hi"])
        self.detail.config(text=detail)
        if folder:
            self.last_folder = folder
            self.open_btn.command = lambda: open_folder(self.last_folder)
            self.open_btn.pack(side="right", padx=(0, 10), before=self.left)


def open_folder(path: str) -> None:
    """Open a folder in Explorer / Finder / the Linux file manager."""
    import subprocess
    import sys
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)                      # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except OSError:
        pass
