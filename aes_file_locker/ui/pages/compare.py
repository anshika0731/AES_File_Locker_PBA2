"""ECB vs CBC page - encrypts an image both ways and shows the results side by side."""

import os
import tkinter as tk
from tkinter import filedialog, messagebox

from PIL import Image, ImageTk

from locker import mode_compare as mc
from ui.theme import C, F
from ui.widgets import Card, FlatButton, label, page_header

PANELS = [
    ("original", "Original image", "Unencrypted pixel data", "text"),
    ("ecb", "AES-256 · ECB", "Each 16-byte block encrypted alone", "danger_hi"),
    ("cbc", "AES-256 · CBC", "Blocks chained together + random IV", "accent_hi"),
]


class ComparePage(tk.Frame):
    title = "ECB vs CBC"
    show_log = False

    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.cmp = None
        self.source_name = ""
        self.photos = {}
        self._resize_job = None

        page_header(self, "ECB vs CBC",
                    "Same image, same AES-256 key, two modes of operation. See what each one leaks."
                    ).pack(fill="x", pady=(0, 14))

        bar = tk.Frame(self, bg=C["bg"])
        bar.pack(fill="x", pady=(0, 14))
        FlatButton(bar, "Use sample image", self.use_sample, kind="secondary").pack(side="left")
        FlatButton(bar, "Choose image…", self.choose, kind="secondary").pack(side="left", padx=8)
        FlatButton(bar, "Save comparison PNG", self.save, kind="primary").pack(side="left")
        self.info = label(bar, "", "mono_s", "faint", bg="bg")
        self.info.pack(side="right")

        row = tk.Frame(self, bg=C["bg"])
        row.pack(fill="both", expand=True)
        self.holders, self.images, self.stats = {}, {}, {}
        for col, (key, title, sub, colour) in enumerate(PANELS):
            row.columnconfigure(col, weight=1, uniform="p")
            card = Card(row, padding=14)
            card.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 7, 0 if col == 2 else 7))
            label(card.body, title, "h2", colour).pack(anchor="w")
            label(card.body, sub, "small", "muted").pack(anchor="w", pady=(0, 10))
            holder = tk.Frame(card.body, bg=C["card"])
            holder.pack(fill="both", expand=True)
            holder.pack_propagate(False)
            img = tk.Label(holder, bg=C["card"])
            img.place(relx=0.5, rely=0.5, anchor="center")
            stat = tk.Frame(card.body, bg=C["card"])
            stat.pack(fill="x", pady=(12, 0))
            big = tk.Label(stat, text="—", font=F["stat"], fg=C[colour], bg=C["card"])
            big.pack(side="left")
            label(stat, "of 16-byte blocks\nare repeats", "small", "muted").pack(side="left", padx=(10, 0))
            self.holders[key], self.images[key], self.stats[key] = holder, img, big
        row.rowconfigure(0, weight=1)
        self.holders["original"].bind("<Configure>", lambda e: self._schedule_render())

        explain = Card(self, padding=16)
        explain.pack(fill="x", pady=(14, 0))
        explain.body.columnconfigure((0, 1), weight=1, uniform="e")
        for col, (colour, title, text) in enumerate((
                ("danger_hi", "Why ECB leaks the picture",
                 "ECB encrypts every 16-byte block separately with the same key. Identical plaintext blocks "
                 "become identical ciphertext blocks, so flat-coloured areas stay uniform and the outline "
                 "survives. The share of repeated blocks is the same as in the original image."),
                ("accent_hi", "Why CBC hides it",
                 "CBC XORs each block with the previous ciphertext block before encrypting it (the first "
                 "block uses a random IV). Identical input never produces identical output, so the result "
                 "looks like noise with no repeated blocks. This app locks every file with CBC."))):
            box = tk.Frame(explain.body, bg=C["card"])
            box.grid(row=0, column=col, sticky="nsew", padx=(0, 16) if col == 0 else (16, 0))
            label(box, title, "body_b", colour).pack(anchor="w")
            msg = label(box, text, "small", "muted")
            msg.pack(anchor="w", fill="x", pady=(4, 0))
            box.bind("<Configure>", lambda e, m=msg: m.config(wraplength=max(e.width - 4, 100)))

        self.after(150, lambda: self.use_sample(log=False))

    # ------------------------------------------------------------- actions
    def use_sample(self, log=True):
        self.source_name = "built-in sample"
        self._run(mc.make_sample_image(), log)

    def choose(self):
        path = filedialog.askopenfilename(
            title="Choose an image",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff"), ("All files", "*.*")])
        if not path:
            return
        try:
            img = Image.open(path)
            img.load()
        except Exception as e:
            messagebox.showerror("Can't open image", str(e))
            return
        self.source_name = os.path.basename(path)
        self._run(img)

    def _run(self, img, log=True):
        self.cmp = mc.compare_modes(img)
        c = self.cmp
        for key, stats in (("original", c.plain_stats), ("ecb", c.ecb_stats), ("cbc", c.cbc_stats)):
            self.stats[key].config(text=f"{stats.repeated_percent:.1f}%")
        w, h = c.original.size
        self.info.config(text=f"{self.source_name} · {w}×{h} px · fresh random key", fg=C["faint"])
        if log:
            self.app.log(f"ECB vs CBC on {self.source_name}: repeated blocks — ECB "
                         f"{c.ecb_stats.repeated_percent:.1f}%, CBC {c.cbc_stats.repeated_percent:.1f}%", "dim")
        self._render()

    def save(self):
        if not self.cmp:
            return
        path = filedialog.asksaveasfilename(title="Save comparison", defaultextension=".png",
                                            initialfile="ecb_vs_cbc.png", filetypes=[("PNG image", "*.png")])
        if path:
            mc.save_comparison(self.cmp, path)
            self.info.config(text=f"Saved → {os.path.basename(path)}", fg=C["accent_hi"])
            self.app.log(f"Saved comparison image to {path}", "ok")

    # ------------------------------------------------------------- drawing
    def _schedule_render(self):
        if self._resize_job:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(80, self._render)

    def _render(self):
        if not self.cmp:
            return
        holder = self.holders["original"]
        box_w, box_h = holder.winfo_width() - 12, holder.winfo_height() - 12
        if box_w < 20 or box_h < 20:
            return
        for key in ("original", "ecb", "cbc"):
            im = getattr(self.cmp, key)
            scale = min(box_w / im.width, box_h / im.height)
            size = (max(1, int(im.width * scale)), max(1, int(im.height * scale)))
            # NEAREST keeps the ECB block pattern crisp instead of blurring it
            self.photos[key] = ImageTk.PhotoImage(im.resize(size, Image.NEAREST))
            self.images[key].config(image=self.photos[key])
