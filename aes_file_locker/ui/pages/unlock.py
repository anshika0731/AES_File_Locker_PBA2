"""Unlock page - decrypt .aeslock files back to the original file."""

import os
import time
import tkinter as tk
from tkinter import filedialog

from locker import crypto_engine as ce
from ui.theme import C, px
from ui.widgets import (ActionBar, Card, FileList, FlatButton, OutputPicker, PasswordField,
                        Toggle, add_placeholder, label, page_header)


class UnlockPage(tk.Frame):
    title = "Unlock files"
    show_log = True

    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        page_header(self, "Unlock files",
                    "Restore locked files with their original name. Wrong passwords and tampering are detected."
                    ).pack(fill="x", pady=(0, 16))

        body = tk.Frame(self, bg=C["bg"])
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3, uniform="c")
        body.columnconfigure(1, weight=2, uniform="c")
        body.rowconfigure(0, weight=1)

        left = tk.Frame(body, bg=C["bg"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        files = Card(left, "Locked files", f"Files ending in {ce.EXTENSION}")
        files.pack(fill="both", expand=True)
        for text, cmd in (("Clear", self.clear),
                          ("Remove", lambda: (self.files.remove_selected(), self._after_change())),
                          ("Add files", self.browse)):
            FlatButton(files.actions, text, cmd, kind="secondary" if text.startswith("Add") else "ghost",
                       font="small_b", padx=10, pady=5).pack(side="right", padx=(6, 0))
        self.files = FileList(files.body, "Click to choose locked files", f"{ce.EXTENSION} files",
                              on_browse=self.browse, on_drop=self.add)
        self.files.pack(fill="both", expand=True)
        self.summary = label(files.body, "No files selected", "small", "muted")
        self.summary.pack(fill="x", pady=(8, 0))

        self.action = ActionBar(left, "Unlock files", self.start, "Ready to unlock")
        self.action.pack(fill="x", pady=(14, 0))

        right = tk.Frame(body, bg=C["bg"])
        right.grid(row=0, column=1, sticky="nsew")

        pw_card = Card(right, "Password", "The password used when the files were locked")
        pw_card.pack(fill="x")
        self.pw = PasswordField(pw_card.body)
        self.pw.pack(fill="x")
        add_placeholder(self.pw, "Password")
        self.pw.entry.bind("<Return>", lambda e: self.start())
        info = tk.Frame(pw_card.body, bg=C["card"])
        info.pack(fill="x", pady=(14, 0))
        for colour, title, text in (
                ("accent_hi", "Instant password check", "A key-check value spots a wrong password before decrypting."),
                ("warn", "Tamper detection", "HMAC-SHA256 verifies every byte; altered files are rejected."),
                ("info", "Nothing half-written", "Output appears only after the file is fully verified.")):
            row = tk.Frame(info, bg=C["card"])
            row.pack(fill="x", pady=3)
            tk.Label(row, text="●", fg=C[colour], bg=C["card"], font=("TkDefaultFont", 8)).pack(side="left", anchor="n", pady=3)
            txt = tk.Frame(row, bg=C["card"])
            txt.pack(side="left", fill="x", padx=(8, 0))
            label(txt, title, "small_b").pack(anchor="w")
            label(txt, text, "small", "muted", wraplength=px(300)).pack(anchor="w")

        opt = Card(right, "Options")
        opt.pack(fill="x", pady=(14, 0))
        self.output = OutputPicker(opt.body, "Same folder as each locked file")
        self.output.pack(fill="x")
        self.delete_locked = tk.BooleanVar(value=False)
        Toggle(opt.body, f"Delete {ce.EXTENSION} files after unlocking", self.delete_locked,
               "Only after a successful, verified unlock").pack(anchor="w", pady=(14, 0))

    def _after_change(self):
        n = len(self.files.paths)
        self.summary.config(text=f"{n} locked file{'s' if n != 1 else ''} · {ce.human_size(self.files.total_size())}"
                            if n else "No files selected")

    def browse(self):
        paths = filedialog.askopenfilenames(
            title="Choose locked files",
            filetypes=[("AES Locker files", f"*{ce.EXTENSION}"), ("All files", "*.*")])
        if paths:
            self.add(paths)

    def add(self, paths):
        good = [p for p in paths if p.lower().endswith(ce.EXTENSION)]
        if len(good) < len(paths):
            self.app.log(f"Ignored {len(paths) - len(good)} file(s) that are not {ce.EXTENSION} files.", "warn")
        added = self.files.add(good)
        if added:
            self.app.log(f"Added {added} locked file(s).", "dim")
        self._after_change()

    def clear(self):
        self.files.clear()
        self._after_change()

    def start(self):
        if self.app.busy:
            return
        paths, pw = list(self.files.paths), self.pw.var.get()
        if not paths:
            self.app.log("Add at least one .aeslock file.", "warn")
            return
        if not pw:
            self.app.log("Enter the password.", "warn")
            self.pw.entry.focus_set()
            return
        self.run(paths, pw, self.output.folder, self.delete_locked.get())

    def run(self, paths, password, out_dir, delete):
        app, bar = self.app, self.action
        sizes = [max(os.path.getsize(p), 1) for p in paths]
        grand_total = sum(sizes)
        bar.begin(f"Checking password and unlocking {len(paths)} file(s)…")
        app.log(f"Unlocking {len(paths)} file(s)…")

        def work():
            done_before, counts, started, last_output = 0, {"ok": 0, "pw": 0, "tamper": 0, "bad": 0}, time.perf_counter(), None
            for i, path in enumerate(paths):
                name = os.path.basename(path)
                last_ui = [0.0]

                def progress(done, total, i=i, name=name, base=done_before):
                    now = time.perf_counter()
                    if now - last_ui[0] > 0.05 or done == total:
                        last_ui[0] = now
                        frac = (base + done) / grand_total
                        app.call_soon(bar.progress, frac, f"Unlocking {i + 1} of {len(paths)} · {name}",
                                      f"{frac * 100:.0f}%")
                try:
                    res = ce.unlock_file(path, password, out_dir, progress)
                    if delete:
                        os.remove(path)
                    counts["ok"] += 1
                    last_output = res.output
                    app.call_soon(self.files.set_status, i, "✓", "accent_hi")
                    app.call_soon(app.log, f"✓ {name} → {os.path.basename(res.output)}  "
                                           f"({ce.human_size(res.restored_size)} in {res.seconds:.2f} s, "
                                           f"integrity verified)", "ok")
                except ce.WrongPasswordError:
                    counts["pw"] += 1
                    app.call_soon(self.files.set_status, i, "✗", "danger_hi")
                    app.call_soon(app.log, f"✗ {name}: wrong password — nothing was decrypted.", "err")
                except ce.TamperedError:
                    counts["tamper"] += 1
                    app.call_soon(self.files.set_status, i, "!", "warn")
                    app.call_soon(app.log, f"⚠ {name}: TAMPERED — HMAC check failed, file was modified "
                                           f"or corrupted. Output discarded.", "warn")
                except (ce.LockerError, OSError) as e:
                    counts["bad"] += 1
                    app.call_soon(self.files.set_status, i, "✗", "danger_hi")
                    app.call_soon(app.log, f"✗ {name}: {e}", "err")
                done_before += sizes[i]
            return counts, time.perf_counter() - started, last_output

        def finished(result, error):
            if error:
                bar.finish("Something went wrong", False)
                app.log(f"Unexpected error: {error}", "err")
                return
            counts, seconds, last_output = result
            folder = os.path.dirname(last_output) if last_output else None
            problems = []
            if counts["pw"]:
                problems.append(f"{counts['pw']} wrong password")
            if counts["tamper"]:
                problems.append(f"{counts['tamper']} tampered")
            if counts["bad"]:
                problems.append(f"{counts['bad']} unreadable")
            if problems:
                bar.finish(f"Unlocked {counts['ok']} · " + ", ".join(problems), False, f"{seconds:.2f} s", folder)
            else:
                bar.finish(f"Unlocked {counts['ok']} file{'s' if counts['ok'] != 1 else ''} — integrity verified",
                           True, f"{seconds:.2f} s", folder)
            app.log(f"Done: {counts['ok']} unlocked" + (", " + ", ".join(problems) if problems else "") +
                    f", {seconds:.2f} s total.", "warn" if problems else "ok")

        app.run_in_background(work, finished)
