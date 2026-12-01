"""Lock page - choose files, set a password and encrypt them into .aeslock files."""

import os
import time
import tkinter as tk
from tkinter import filedialog, messagebox

from locker import crypto_engine as ce
from locker import passwords
from ui.theme import C
from ui.widgets import (ActionBar, Card, FileList, FlatButton, OutputPicker, PasswordField,
                        ProgressBar, Segmented, Toggle, add_placeholder, label,
                        page_header)

LEVEL_INFO = {
    "Fast":     "scrypt N=2¹⁵ · 32 MB · fastest, fine for many small files",
    "Standard": "scrypt N=2¹⁷ · 128 MB · recommended balance",
    "Maximum":  "scrypt N=2¹⁸ · 256 MB · slowest to brute-force",
}


class LockPage(tk.Frame):
    title = "Lock files"
    show_log = True

    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        page_header(self, "Lock files",
                    "Encrypt patient records with AES-256. Only someone with the password can open them."
                    ).pack(fill="x", pady=(0, 16))

        body = tk.Frame(self, bg=C["bg"])
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3, uniform="c")
        body.columnconfigure(1, weight=2, uniform="c")
        body.rowconfigure(0, weight=1)

        # ---------------- left: files + action bar
        left = tk.Frame(body, bg=C["bg"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        files = Card(left, "Files to lock", "Any type: PDFs, scans, images, docs")
        files.pack(fill="both", expand=True)
        for text, cmd in (("Clear", self.clear), ("Remove", lambda: self._after_change(self.files.remove_selected())),
                          ("Add folder", self.browse_folder), ("Add files", self.browse)):
            FlatButton(files.actions, text, cmd, kind="secondary" if text.startswith("Add") else "ghost",
                       font="small_b", padx=10, pady=5).pack(side="right", padx=(6, 0))
        self.files = FileList(files.body, "Click to choose files", "any file type",
                              on_browse=self.browse, on_drop=self.drop)
        self.files.pack(fill="both", expand=True)
        self.summary = label(files.body, "No files selected", "small", "muted")
        self.summary.pack(fill="x", pady=(8, 0))

        self.action = ActionBar(left, "Lock files", self.start, "Ready to lock")
        self.action.pack(fill="x", pady=(14, 0))

        # ---------------- right: password + options
        right = tk.Frame(body, bg=C["bg"])
        right.grid(row=0, column=1, sticky="nsew")

        pw_card = Card(right, "Password", "Needed to unlock — it cannot be recovered")
        pw_card.pack(fill="x")
        FlatButton(pw_card.actions, "Generate", self.generate, kind="ghost",
                   font="small_b", padx=8, pady=4).pack(side="right")
        self.pw = PasswordField(pw_card.body)
        self.pw.pack(fill="x")
        self.pw2 = PasswordField(pw_card.body)
        self.pw2.pack(fill="x", pady=(8, 0))
        row = tk.Frame(pw_card.body, bg=C["card"])
        row.pack(fill="x", pady=(12, 0))
        self.meter_lbl = label(row, "—", "small_b", "muted")
        self.meter_lbl.pack(side="right")
        self.meter = ProgressBar(row, height=6, color="danger")
        self.meter.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.match_lbl = label(pw_card.body, "Type the password twice", "small", "muted")
        self.match_lbl.pack(fill="x", pady=(4, 0))
        for field in (self.pw, self.pw2):
            field.var.trace_add("write", lambda *a: self._check_password())
            field.entry.bind("<Return>", lambda e: self.start())
        add_placeholder(self.pw, "Password")
        add_placeholder(self.pw2, "Confirm password")

        opt = Card(right, "Options")
        opt.pack(fill="x", pady=(14, 0))
        label(opt.body, "Security level", "small_b", "muted").pack(anchor="w")
        self.level = tk.StringVar(value=ce.DEFAULT_LEVEL)
        self.level_lbl = label(opt.body, "", "small", "muted")
        Segmented(opt.body, ce.SECURITY_LEVELS.keys(), self.level,
                  command=lambda v: self.level_lbl.config(text=LEVEL_INFO[v])).pack(fill="x", pady=(4, 4))
        self.level_lbl.pack(anchor="w")
        self.output = OutputPicker(opt.body)
        self.output.pack(fill="x", pady=(14, 0))
        self.delete_originals = tk.BooleanVar(value=False)
        Toggle(opt.body, "Delete originals after locking", self.delete_originals,
               "Removes the unencrypted copies").pack(anchor="w", pady=(14, 0))

    # ------------------------------------------------------------- helpers
    def _check_password(self):
        pw, pw2 = self.pw.var.get(), self.pw2.var.get()
        score, text, colour = passwords.strength(pw)
        self.meter.set(score if pw else 0, colour)
        self.meter_lbl.config(text=text if pw else "—", fg=C[colour] if pw else C["muted"])
        if not pw2:
            self.match_lbl.config(text="Type the password twice", fg=C["muted"])
        elif pw == pw2:
            self.match_lbl.config(text="✓ Passwords match", fg=C["accent_hi"])
        else:
            self.match_lbl.config(text="✗ Passwords do not match", fg=C["danger_hi"])

    def _after_change(self, _=None):
        n = len(self.files.paths)
        self.summary.config(text=f"{n} file{'s' if n != 1 else ''} · {ce.human_size(self.files.total_size())} total"
                            if n else "No files selected")

    # ------------------------------------------------------------- actions
    def browse(self):
        paths = filedialog.askopenfilenames(title="Choose files to lock")
        if paths:
            self.add(paths)

    def browse_folder(self):
        folder = filedialog.askdirectory(title="Choose a folder to lock (all files inside)")
        if folder:
            found = [os.path.join(d, f) for d, _, names in os.walk(folder) for f in names]
            self.add(found)

    def drop(self, paths):
        expanded = []
        for p in paths:
            if os.path.isdir(p):
                expanded += [os.path.join(d, f) for d, _, names in os.walk(p) for f in names]
            else:
                expanded.append(p)
        self.add(expanded)

    def add(self, paths):
        locked = [p for p in paths if p.lower().endswith(ce.EXTENSION)]
        added = self.files.add(p for p in paths if not p.lower().endswith(ce.EXTENSION))
        if locked:
            self.app.log(f"Skipped {len(locked)} file(s) that are already locked — use Unlock files.", "warn")
        if added:
            self.app.log(f"Added {added} file(s) to lock.", "dim")
        self._after_change()

    def clear(self):
        self.files.clear()
        self._after_change()

    def generate(self):
        pw = passwords.generate()
        self.pw.var.set(pw)
        self.pw2.var.set(pw)
        if self.pw.entry.cget("show"):
            self.pw.toggle()
        self.app.root.clipboard_clear()
        self.app.root.clipboard_append(pw)
        self.app.log("Generated a strong password and copied it to the clipboard — store it safely.", "ok")

    def start(self):
        if self.app.busy:
            return
        paths = list(self.files.paths)
        pw, pw2 = self.pw.var.get(), self.pw2.var.get()
        if not paths:
            self.app.log("Add at least one file to lock.", "warn")
            return
        if not pw:
            self.app.log("Enter a password.", "warn")
            self.pw.entry.focus_set()
            return
        if pw != pw2:
            self.app.log("The two passwords do not match.", "err")
            self.pw2.entry.focus_set()
            return
        _, strength, _ = passwords.strength(pw)
        if strength in ("Very weak", "Weak") and not messagebox.askyesno(
                "Weak password", f"This password is rated '{strength}' and could be guessed.\n\n"
                                 "Lock the files anyway?", icon="warning"):
            return
        delete = self.delete_originals.get()
        if delete and not messagebox.askyesno(
                "Delete originals?", f"After each file is locked successfully, its original "
                                     f"unencrypted copy will be deleted ({len(paths)} file(s)).\n\n"
                                     "If you forget the password, the data is gone. Continue?",
                icon="warning"):
            return
        self.run(paths, pw, self.level.get(), self.output.folder, delete)

    def run(self, paths, password, level, out_dir, delete):
        app, bar = self.app, self.action
        sizes = [max(os.path.getsize(p), 1) for p in paths]
        grand_total = sum(sizes)
        bar.begin(f"Deriving key and locking {len(paths)} file(s)…")
        app.log(f"Locking {len(paths)} file(s) · AES-256-CBC + HMAC-SHA256 · scrypt '{level}'")

        def work():
            done_before, ok, failed, started = 0, 0, 0, time.perf_counter()
            last_output = None
            for i, path in enumerate(paths):
                name = os.path.basename(path)
                last_ui = [0.0]

                def progress(done, total, i=i, name=name, base=done_before):
                    now = time.perf_counter()
                    if now - last_ui[0] > 0.05 or done == total:
                        last_ui[0] = now
                        frac = (base + done) / grand_total
                        app.call_soon(bar.progress, frac, f"Locking {i + 1} of {len(paths)} · {name}",
                                      f"{frac * 100:.0f}%")
                try:
                    res = ce.lock_file(path, password, out_dir, level, progress)
                    if delete:
                        os.remove(path)
                    ok += 1
                    last_output = res.output
                    speed = res.original_size / max(res.seconds - res.kdf_seconds, 1e-6) / 1e6
                    app.call_soon(self.files.set_status, i, "✓", "accent_hi")
                    app.call_soon(app.log, f"✓ {name} → {os.path.basename(res.output)}  "
                                           f"({ce.human_size(res.original_size)} in {res.seconds:.2f} s"
                                           f"{f', {speed:.0f} MB/s' if res.original_size > 5e6 else ''})", "ok")
                    app.call_soon(app.log, f"    salt {res.salt_hex}  IV {res.iv_hex}", "dim")
                except (ce.LockerError, OSError) as e:
                    failed += 1
                    app.call_soon(self.files.set_status, i, "✗", "danger_hi")
                    app.call_soon(app.log, f"✗ {name}: {e}", "err")
                done_before += sizes[i]
            return ok, failed, time.perf_counter() - started, last_output

        def finished(result, error):
            if error:
                bar.finish("Something went wrong", False)
                app.log(f"Unexpected error: {error}", "err")
                return
            ok, failed, seconds, last_output = result
            folder = os.path.dirname(last_output) if last_output else None
            if failed:
                bar.finish(f"Locked {ok}, failed {failed}", False, f"{seconds:.2f} s", folder)
            else:
                bar.finish(f"Locked {ok} file{'s' if ok != 1 else ''} successfully", True,
                           f"{seconds:.2f} s", folder)
            app.log(f"Done: {ok} locked, {failed} failed, {seconds:.2f} s total.", "ok" if not failed else "warn")

        app.run_in_background(work, finished)
