"""How it works page - flow diagram of the locking process and the design decisions."""

import tkinter as tk

from ui import theme
from ui.theme import C, F, px
from ui.widgets import Card, label, page_header

KEY, DATA, OUT = "#F59E0B", "#14B8A6", "#A78BFA"

# (x1, y1, x2, y2, title, subtitle, colour) on a 920 x 270 design grid
BOXES = {
    "pw":     (20, 20, 170, 76, "Password", "typed by the user", KEY),
    "scrypt": (230, 20, 410, 76, "scrypt KDF", "random 16-byte salt · N=2¹⁷", KEY),
    "master": (470, 20, 640, 76, "64-byte key", "stretched password", KEY),
    "aeskey": (235, 112, 395, 156, "AES-256 key", "bytes 0–31", KEY),
    "mackey": (605, 112, 765, 156, "HMAC key", "bytes 32–63", KEY),
    "file":   (20, 196, 170, 252, "File + name", "patient_scan.pdf", DATA),
    "cbc":    (230, 196, 400, 252, "AES-256-CBC", "random 16-byte IV", DATA),
    "ct":     (450, 196, 560, 252, "Ciphertext", "PKCS#7 padded", DATA),
    "hmac":   (605, 196, 765, 252, "HMAC-SHA256", "header + ciphertext", DATA),
    "out":    (805, 196, 910, 252, ".aeslock", "locked file", OUT),
}
ARROWS = [("pw", "scrypt", "h"), ("scrypt", "master", "h"), ("master", "aeskey", "d"),
          ("master", "mackey", "d"), ("aeskey", "cbc", "v"), ("mackey", "hmac", "v"),
          ("file", "cbc", "h"), ("cbc", "ct", "h"), ("ct", "hmac", "h"), ("hmac", "out", "h")]

DECISIONS = [
    ("AES-256 in CBC mode", "256-bit key, 14 rounds. CBC chains blocks so repeated data never "
                            "looks repeated; every file gets a fresh random IV."),
    ("scrypt key derivation", "Turns a password into a key slowly and with lots of memory, so "
                              "guessing millions of passwords is impractical. A salt defeats lookup tables."),
    ("Encrypt-then-MAC", "HMAC-SHA256 covers the header and ciphertext. A single changed bit is "
                         "detected and the output is discarded."),
    ("Clear error messages", "A 16-byte key check tells a wrong password apart from a tampered "
                             "file, instantly and in constant time."),
    ("Private file names", "The original name is encrypted inside the file, so "
                           "'Ravi_Kumar_MRI.pdf' is never revealed by the locked copy."),
    ("Fast, safe streaming", "1 MiB chunks give ~300 MB/s with constant memory. Output is written to a "
                             "temporary file and only renamed once complete."),
]


class AboutPage(tk.Frame):
    title = "How it works"
    show_log = False

    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        page_header(self, "How it works",
                    "From password and file to a locked .aeslock file — every step uses a standard, "
                    "well-studied primitive.").pack(fill="x", pady=(0, 14))

        diagram = Card(self, "Locking pipeline", padding=14)
        diagram.pack(fill="x")
        self.canvas = tk.Canvas(diagram.body, height=px(300), bg=C["card"], highlightthickness=0)
        self.canvas.pack(fill="x")
        self.canvas.bind("<Configure>", lambda e: self._draw())

        grid = tk.Frame(self, bg=C["bg"])
        grid.pack(fill="both", expand=True, pady=(14, 0))
        for i, (title, text) in enumerate(DECISIONS):
            r, c = divmod(i, 3)
            grid.columnconfigure(c, weight=1, uniform="d")
            card = Card(grid, padding=14)
            card.grid(row=r, column=c, sticky="nsew", padx=(0 if c == 0 else 7, 0 if c == 2 else 7),
                      pady=(0 if r == 0 else 7, 0 if r == 1 else 7))
            label(card.body, title, "body_b", "accent_hi").pack(anchor="w")
            msg = label(card.body, text, "small", "muted")
            msg.pack(anchor="w", fill="x", pady=(4, 0))
            card.body.bind("<Configure>", lambda e, m=msg: m.config(wraplength=max(e.width - 4, 80)))

    def _draw(self):
        cv = self.canvas
        cv.delete("all")
        width = cv.winfo_width()
        s = min(theme.SCALE, width / 930)        # grow with display scaling, shrink to fit
        ox = (width - 920 * s) / 2

        def X(x):
            return ox + x * s

        def Y(y):
            return y * s

        def rrect(x1, y1, x2, y2, r, **kw):
            pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
                   x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
            return cv.create_polygon(pts, smooth=True, **kw)

        for a, b, kind in ARROWS:
            ax1, ay1, ax2, ay2 = BOXES[a][:4]
            bx1, by1, bx2, by2 = BOXES[b][:4]
            if kind == "h":
                pts = (X(ax2), Y((ay1 + ay2) / 2), X(bx1) - 2, Y((by1 + by2) / 2))
            else:   # vertical, or diagonal from the master key down to the sub-keys
                pts = (X((ax1 + ax2) / 2), Y(ay2), X((bx1 + bx2) / 2), Y(by1) - 2)
            cv.create_line(*pts, fill=C["faint"], width=2, arrow="last", arrowshape=(9, 11, 4))

        for x1, y1, x2, y2, title, sub, col in BOXES.values():
            rrect(X(x1), Y(y1), X(x2), Y(y2), 12 * s, fill=C["card_hi"], outline=col, width=2)
            cx, cy = X((x1 + x2) / 2), Y((y1 + y2) / 2)
            if y2 - y1 > 50:
                cv.create_text(cx, cy - 9 * s, text=title, fill=C["text"], font=F["body_b"])
                cv.create_text(cx, cy + 11 * s, text=sub, fill=C["muted"], font=F["small"])
            else:
                cv.create_text(cx, cy - 7 * s, text=title, fill=col, font=F["small_b"])
                cv.create_text(cx, cy + 9 * s, text=sub, fill=C["muted"], font=F["small"])

        # file layout strip under the output box
        cv.create_text(X(20), Y(292), anchor="sw", fill=C["faint"], font=F["small"],
                       text="File layout:  magic · scrypt params · salt · IV · key check  |  ciphertext  |  HMAC tag")
