"""app.py - main window: sidebar navigation, page switching, background worker, activity log.

Threading model
---------------
Encryption runs in a background thread so the window never freezes. Tkinter
widgets must only be touched from the main thread, so the worker sends UI
updates through a queue (`call_soon`) which the main thread empties every 30 ms.
"""

import queue
import sys
import threading
import tkinter as tk
from tkinter import messagebox

from PIL import Image, ImageDraw, ImageTk

from ui import theme
from ui.pages.about import AboutPage
from ui.pages.compare import ComparePage
from ui.pages.inspect import InspectPage
from ui.pages.lock import LockPage
from ui.pages.unlock import UnlockPage
from ui.theme import C, F, px
from ui.widgets import LogPanel, label, set_compact_headers

NAV = [("lock", LockPage), ("unlock", UnlockPage), ("compare", ComparePage),
       ("inspect", InspectPage), ("about", AboutPage)]


# ------------------------------------------------------------------ icons
def draw_icon(cv: tk.Canvas, kind: str, col: str) -> None:
    """Tiny line icons for the sidebar, drawn on a 20x20 canvas."""
    cv.delete("all")
    if kind in ("lock", "unlock"):
        cv.create_rectangle(4, 9, 16, 18, fill=col, outline=col)
        if kind == "lock":
            cv.create_arc(6, 2, 14, 14, start=0, extent=180, style="arc", outline=col, width=2)
            cv.create_line(6, 8, 6, 10, fill=col, width=2)
            cv.create_line(14, 8, 14, 10, fill=col, width=2)
        else:
            cv.create_arc(10, 0, 18, 12, start=0, extent=180, style="arc", outline=col, width=2)
            cv.create_line(18, 6, 18, 8, fill=col, width=2)
            cv.create_line(10, 6, 10, 10, fill=col, width=2)
    elif kind == "compare":
        cv.create_rectangle(2, 5, 8, 15, outline=col, width=2)
        cv.create_rectangle(12, 5, 18, 15, fill=col, outline=col, width=2)
    elif kind == "inspect":
        cv.create_oval(3, 3, 13, 13, outline=col, width=2)
        cv.create_line(12, 12, 17, 17, fill=col, width=3)
    else:
        cv.create_oval(2, 2, 18, 18, outline=col, width=2)
        cv.create_line(10, 9, 10, 14, fill=col, width=2)
        cv.create_oval(9, 5, 11, 7, fill=col, outline=col)


def shield_image(size: int) -> Image.Image:
    """App logo: teal shield with a keyhole (used for the window icon and sidebar)."""
    k = size / 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.polygon([(32 * k, 3 * k), (57 * k, 12 * k), (55 * k, 36 * k), (32 * k, 61 * k),
               (9 * k, 36 * k), (7 * k, 12 * k)], fill=(20, 184, 166))
    d.ellipse([25 * k, 19 * k, 39 * k, 33 * k], fill=(8, 13, 26))
    d.polygon([(28 * k, 30 * k), (36 * k, 30 * k), (38 * k, 46 * k), (26 * k, 46 * k)], fill=(8, 13, 26))
    return img


# -------------------------------------------------------------------- app
class App:
    def __init__(self, root: tk.Tk, dnd: bool = False):
        self.root = root
        self.busy = False
        self.queue: "queue.Queue" = queue.Queue()
        theme.init(root)

        root.title("AES File Locker — AES-256 Patient File Vault")
        self._icon = ImageTk.PhotoImage(shield_image(64))
        root.iconphoto(True, self._icon)
        self._size_window()

        # ---- layout: sidebar | main (content + log)
        self.sidebar = tk.Frame(root, bg=C["sidebar"], width=px(230))
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        main = tk.Frame(root, bg=C["bg"])
        main.pack(side="left", fill="both", expand=True)
        self.compact = False                       # True on short (laptop) windows
        self.log_panel = LogPanel(main)
        self.content = tk.Frame(main, bg=C["bg"])
        self.content.pack(fill="both", expand=True, padx=28, pady=(24, 14))
        self.content.rowconfigure(0, weight=1)
        self.content.columnconfigure(0, weight=1)

        self.pages, self.nav = {}, {}
        for key, cls in NAV:
            page = cls(self.content, self)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[key] = page
        self._build_sidebar()
        self.current = None
        self.show("lock")

        for i, (key, _) in enumerate(NAV, start=1):
            root.bind(f"<Control-Key-{i}>", lambda e, k=key: self.show(k))
        root.bind("<Control-o>", lambda e: getattr(self.pages[self.current], "browse", lambda: None)())
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        root.bind("<Configure>", self._adapt_to_height)
        root.after(50, self._adapt_to_height)
        root.after(30, self._poll)

        self.log("Welcome to AES File Locker. Add files, set a password, and lock them with AES-256.", "ok")
        if not dnd:
            self.log("Tip: run 'pip install tkinterdnd2' to enable drag-and-drop from your file manager.", "dim")

    # ------------------------------------------------------------- window
    def _size_window(self):
        r = self.root
        sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
        w, h = min(px(1260), sw - 40), min(px(830), sh - 80)
        r.geometry(f"{w}x{h}+{(sw - w) // 2}+{max((sh - h) // 2 - 20, 0)}")
        r.minsize(min(px(1080), sw - 40), min(px(700), sh - 80))
        if sys.platform.startswith("win") and sh - 80 < px(760):
            r.state("zoomed")                       # small laptop screen: use all of it

    def _build_sidebar(self):
        sb = self.sidebar
        brand = tk.Frame(sb, bg=C["sidebar"])
        brand.pack(fill="x", padx=20, pady=(24, 28))
        self._logo = ImageTk.PhotoImage(shield_image(px(40)))
        tk.Label(brand, image=self._logo, bg=C["sidebar"]).pack(side="left")
        txt = tk.Frame(brand, bg=C["sidebar"])
        txt.pack(side="left", padx=(10, 0))
        label(txt, "AES Locker", "logo", bg="sidebar").pack(anchor="w")
        label(txt, "Patient file vault", "small", "muted", bg="sidebar").pack(anchor="w")

        label(sb, "MENU", "small_b", "faint", bg="sidebar").pack(anchor="w", padx=24, pady=(0, 6))
        for key, cls in NAV:
            row = tk.Frame(sb, bg=C["sidebar"], cursor="hand2")
            row.pack(fill="x", padx=12, pady=2)
            bar = tk.Frame(row, bg=C["sidebar"], width=3)
            bar.pack(side="left", fill="y")
            icon = tk.Canvas(row, width=20, height=20, bg=C["sidebar"], highlightthickness=0)
            icon.pack(side="left", padx=(12, 10), pady=10)
            text = tk.Label(row, text=cls.title, font=F["nav"], bg=C["sidebar"], fg=C["muted"])
            text.pack(side="left")
            parts = (row, icon, text)
            for w in parts:
                w.bind("<Button-1>", lambda e, k=key: self.show(k))
                w.bind("<Enter>", lambda e, k=key: self._hover(k, True))
                w.bind("<Leave>", lambda e, k=key: self._hover(k, False))
            self.nav[key] = (row, bar, icon, text)

        foot = tk.Frame(sb, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        foot.pack(side="bottom", fill="x", padx=16, pady=20)
        label(foot, "SECURITY PROFILE", "small_b", "faint").pack(anchor="w", padx=14, pady=(12, 6))
        for name in ("AES-256-CBC", "HMAC-SHA256", "scrypt KDF", "Random salt + IV"):
            row = tk.Frame(foot, bg=C["card"])
            row.pack(fill="x", padx=14, pady=1)
            tk.Label(row, text="✓", fg=C["accent_hi"], bg=C["card"], font=F["small_b"]).pack(side="left")
            label(row, name, "small").pack(side="left", padx=(6, 0))
        label(foot, "v1.2 · PBA 2 · PyCryptodome", "small", "faint").pack(anchor="w", padx=14, pady=(8, 12))

    def _style_nav(self, key):
        row, bar, icon, text = self.nav[key]
        active = key == self.current
        bg = C["card_hi"] if active else C["sidebar"]
        for w in (row, icon, text):
            w.config(bg=bg)
        bar.config(bg=C["accent"] if active else bg)
        text.config(fg=C["text"] if active else C["muted"],
                    font=F["body_b"] if active else F["nav"])
        draw_icon(icon, key, C["accent_hi"] if active else C["muted"])

    def _hover(self, key, inside):
        if key == self.current:
            return
        row, bar, icon, text = self.nav[key]
        bg = C["card"] if inside else C["sidebar"]
        for w in (row, bar, icon, text):
            w.config(bg=bg)
        text.config(fg=C["text"] if inside else C["muted"])

    def show(self, key):
        self.current = key
        page = self.pages[key]
        page.tkraise()
        if page.show_log:
            self.log_panel.pack(side="bottom", fill="x", padx=28, pady=(0, 10 if self.compact else 20),
                                before=self.content)
        else:
            self.log_panel.pack_forget()
        for k in self.nav:
            self._style_nav(k)

    def _adapt_to_height(self, event=None):
        """Shrink the log, margins and subtitles on short screens (e.g. 1366x768 laptops)."""
        if event is not None and event.widget is not self.root:
            return
        compact = self.root.winfo_height() < px(780)
        if compact != self.compact:
            self.compact = compact
            self.log_panel.text.config(height=2 if compact else 5)
            self.content.pack_configure(pady=(12, 8) if compact else (24, 14))
            set_compact_headers(compact)
            self.show(self.current)

    # ------------------------------------------------------------ worker
    def log(self, message: str, level: str = "info"):
        self.log_panel.write(message, level)

    def call_soon(self, fn, *args):
        """Thread-safe: ask the main thread to run fn(*args)."""
        self.queue.put((fn, args))

    def _poll(self):
        try:
            while True:
                fn, args = self.queue.get_nowait()
                fn(*args)
        except queue.Empty:
            pass
        self.root.after(30, self._poll)

    def run_in_background(self, work, done):
        """Run work() in a thread, then done(result, error) on the main thread."""
        if self.busy:
            self.log("Please wait — another operation is still running.", "warn")
            return
        self.busy = True

        def runner():
            try:
                result, error = work(), None
            except Exception as e:          # report, don't crash the app
                result, error = None, e
            self.call_soon(self._finished, done, result, error)

        threading.Thread(target=runner, daemon=True).start()

    def _finished(self, done, result, error):
        self.busy = False
        done(result, error)

    def _on_close(self):
        if self.busy and not messagebox.askyesno(
                "Operation in progress", "Files are still being processed. Quit anyway?\n\n"
                                         "The file currently being written will be discarded."):
            return
        self.root.destroy()
