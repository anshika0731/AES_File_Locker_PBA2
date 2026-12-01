"""Inspect page - shows what is stored inside an .aeslock file (no password needed)."""

import os
import tkinter as tk
from tkinter import filedialog

from locker import crypto_engine as ce
from ui.theme import C, F
from ui.widgets import Card, FlatButton, enable_drop, label, page_header

# byte regions of the file -> colour used in the hex view
REGIONS = [
    ("magic",  "Magic + version", "#A78BFA"),
    ("kdf",    "scrypt params",   "#F59E0B"),
    ("salt",   "Salt",            "#3B82F6"),
    ("iv",     "IV",              "#EC4899"),
    ("check",  "Key check",       "#22D3EE"),
    ("cipher", "Ciphertext",      "#8B9BB4"),
    ("tag",    "HMAC tag",        "#14B8A6"),
]
COLOUR = {key: col for key, _, col in REGIONS}


def region_of(offset: int, file_size: int) -> str:
    if offset < 8:
        return "magic"
    if offset < 12:
        return "kdf"
    if offset < 28:
        return "salt"
    if offset < 44:
        return "iv"
    if offset < ce.HEADER_SIZE:
        return "check"
    if offset >= file_size - ce.TAG_SIZE:
        return "tag"
    return "cipher"


class InspectPage(tk.Frame):
    title = "Inspect file"
    show_log = True

    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.info = None

        page_header(self, "Inspect a locked file",
                    "See exactly what an .aeslock file stores — and what it keeps secret. No password needed."
                    ).pack(fill="x", pady=(0, 14))

        bar = tk.Frame(self, bg=C["bg"])
        bar.pack(fill="x", pady=(0, 14))
        FlatButton(bar, "Open .aeslock file…", self.browse, kind="primary").pack(side="left")
        self.tamper_btn = FlatButton(bar, "Create tampered copy", self.tamper, kind="secondary")
        self.tamper_btn.pack(side="left", padx=8)
        self.tamper_btn.set_enabled(False)
        self.file_lbl = label(bar, "No file opened", "body", "muted", bg="bg")
        self.file_lbl.pack(side="right")

        body = tk.Frame(self, bg=C["bg"])
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=5, uniform="i")
        body.columnconfigure(1, weight=6, uniform="i")
        body.rowconfigure(0, weight=1)

        self.fields_card = Card(body, "Header fields", "Stored in plain view — none of these are secret")
        self.fields_card.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self.fields = tk.Frame(self.fields_card.body, bg=C["card"])
        self.fields.pack(fill="both", expand=True)

        hex_card = Card(body, "Raw bytes", "Colour-coded file layout")
        hex_card.grid(row=0, column=1, sticky="nsew")
        legend = tk.Frame(hex_card.body, bg=C["card"])
        legend.pack(fill="x", pady=(0, 10))
        for i, (_, name, col) in enumerate(REGIONS):
            item = tk.Frame(legend, bg=C["card"])
            item.grid(row=i // 4, column=i % 4, sticky="w", padx=(0, 14), pady=2)
            tk.Frame(item, bg=col, width=10, height=10).pack(side="left")
            label(item, name, "small", "muted").pack(side="left", padx=(6, 0))
        self.hex = tk.Text(hex_card.body, bg=C["input"], fg=C["text"], font=F["mono_s"], relief="flat",
                           bd=0, highlightthickness=0, wrap="none", padx=12, pady=10, cursor="arrow")
        self.hex.pack(fill="both", expand=True)
        for key, col in COLOUR.items():
            self.hex.tag_config(key, foreground=col)
        self.hex.tag_config("off", foreground=C["faint"])
        self.hex.tag_config("gap", foreground=C["faint"], justify="center")

        for w in (self, self.fields_card, self.hex):
            enable_drop(w, lambda paths: paths and self.load(paths[0]))
        self._empty_state()

    # ------------------------------------------------------------- actions
    def browse(self):
        path = filedialog.askopenfilename(title="Open a locked file",
                                          filetypes=[("AES Locker files", f"*{ce.EXTENSION}"),
                                                     ("All files", "*.*")])
        if path:
            self.load(path)

    def load(self, path):
        try:
            self.info = ce.read_header(path)
        except (ce.LockerError, OSError) as e:
            self.app.log(f"✗ {os.path.basename(path)}: {e}", "err")
            return
        self.file_lbl.config(text=os.path.basename(path), fg=C["text"])
        self.tamper_btn.set_enabled(True)
        self._show_fields()
        self._show_hex()
        self.app.log(f"Inspected {os.path.basename(path)} — header is valid.", "dim")

    def tamper(self):
        if not self.info:
            return
        out = ce.make_tampered_copy(self.info.path)
        self.app.log(f"Created {os.path.basename(out)} with ONE bit flipped in the ciphertext. "
                     f"Try unlocking it on the Unlock page — the HMAC check will reject it.", "warn")

    # ------------------------------------------------------------- drawing
    def _empty_state(self):
        label(self.fields, "Open or drop an .aeslock file to see its salt, IV,\n"
                           "key-derivation settings and authentication tag.",
              "body", "muted").pack(anchor="w")
        self.hex.insert("end", "\n  Nothing to show yet.", "off")
        self.hex.config(state="disabled")

    def _field(self, row, name, value, colour=None, mono=True):
        label(self.fields, name, "small_b", "muted").grid(row=row, column=0, sticky="nw", pady=4, padx=(0, 16))
        tk.Label(self.fields, text=value, font=F["mono_s"] if mono else F["body"], bg=C["card"],
                 fg=colour or C["text"], anchor="w", justify="left").grid(row=row, column=1, sticky="w", pady=4)

    def _show_fields(self):
        for w in self.fields.winfo_children():
            w.destroy()
        i = self.info
        tag_hex = i.tag.hex()
        rows = [
            ("File size", f"{ce.human_size(i.file_size)} ({i.file_size:,} bytes)", None, False),
            ("Format", f"AESLOCK v{i.version}", COLOUR["magic"], True),
            ("Cipher", "AES-256-CBC, PKCS#7 padding", None, False),
            ("Key derivation", f"scrypt  N=2^{i.log2_n}  r={i.r}  p={i.p}", COLOUR["kdf"], True),
            ("", f"≈ {i.kdf_memory_mb} MB RAM per password guess", C["muted"], False),
            ("Salt  (16 B)", i.salt.hex(), COLOUR["salt"], True),
            ("IV  (16 B)", i.iv.hex(), COLOUR["iv"], True),
            ("Key check  (16 B)", i.key_check.hex(), COLOUR["check"], True),
            ("Ciphertext", f"{i.ciphertext_size:,} bytes  ({i.ciphertext_size // 16:,} blocks)", COLOUR["cipher"], True),
            ("HMAC-SHA256 tag", tag_hex[:32] + "\n" + tag_hex[32:], COLOUR["tag"], True),
        ]
        for r, (name, value, colour, mono) in enumerate(rows):
            self._field(r, name, value, colour, mono)
        note = tk.Frame(self.fields, bg=C["accent_dark"])
        note.grid(row=len(rows), column=0, columnspan=2, sticky="ew", pady=(14, 0))
        label(note, "Original file name and contents are inside the ciphertext.",
              "small_b", "accent_hi", bg="accent_dark").pack(anchor="w", padx=10, pady=8)

    def _show_hex(self):
        i = self.info
        with open(i.path, "rb") as f:
            head = f.read(ce.HEADER_SIZE + 64)            # header + first 4 ciphertext rows
            tail_start = max(len(head), i.file_size - ce.TAG_SIZE)
            f.seek(tail_start)
            tail = f.read()                               # the HMAC tag (if not shown yet)
        self.hex.config(state="normal")
        self.hex.delete("1.0", "end")
        self._hex_rows(head, 0, i.file_size)
        hidden = tail_start - len(head)
        if hidden > 0:
            self.hex.insert("end", f"\n          ⋮   {hidden:,} more ciphertext bytes   ⋮\n\n", "gap")
        if tail:
            self._hex_rows(tail, tail_start, i.file_size)
        self.hex.config(state="disabled")

    def _hex_rows(self, data: bytes, start: int, file_size: int):
        """Write rows of 16 bytes: offset, then hex bytes coloured by region."""
        for row_start in range(0, len(data), 16):
            chunk = data[row_start:row_start + 16]
            offset = start + row_start
            self.hex.insert("end", f"{offset:08X}  ", "off")
            for j, b in enumerate(chunk):
                self.hex.insert("end", f"{b:02X} ", region_of(offset + j, file_size))
                if j == 7:
                    self.hex.insert("end", " ")
            self.hex.insert("end", "\n")
