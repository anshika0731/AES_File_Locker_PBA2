# AES File Locker — PBA 2

A desktop app that protects hospital patient files with **AES-256** encryption.
Pick any file (PDF, image, document), enter a password, and the app locks it into an
`.aeslock` file. The same password unlocks it. An **ECB vs CBC** screen encrypts an image
both ways and shows the results side by side.

**Language and tools:** Python 3, PyCryptodome, Tkinter (GUI), Pillow

---

## 1. Setup and run

1. Install **Python 3.10 or newer** from python.org. On Windows, tick *"Add Python to PATH"*.
2. Open a terminal in this folder and install the libraries:
   ```
   pip install -r requirements.txt
   ```
   Linux only: you may also need `sudo apt install python3-tk`.
3. Start the app:
   ```
   python main.py
   ```
4. Optional: run the automated tests:
   ```
   python -m unittest -v
   ```

`tkinterdnd2` only adds drag-and-drop. If it fails to install, the app still works and you choose files with the buttons instead.

---

## 2. Features

| Screen | What it does |
|---|---|
| **Lock files** | Add files or a whole folder, set a password (strength meter, match check, strong-password generator), choose a security level, lock. Can delete originals afterwards. |
| **Unlock files** | Restores each file with its original name. Tells apart a **wrong password** and a **tampered file**. |
| **ECB vs CBC** | Encrypts an image's pixels with the same AES-256 key in ECB and CBC mode, shows Original / ECB / CBC side by side, counts repeated 16-byte blocks, and saves the comparison as a PNG. |
| **Inspect file** | Shows every header field of an `.aeslock` file (salt, IV, scrypt settings, HMAC tag) and a colour-coded hex view. **Create tampered copy** flips one bit for the tamper-detection demo. |
| **How it works** | Flow diagram of the locking process and the design decisions behind it. |

Keyboard shortcuts: **Ctrl+1 … Ctrl+5** switch screens, **Ctrl+O** opens the file chooser, **Enter** in a password box starts the operation.

---

## 3. How the encryption works

```
password ──scrypt(salt, N=2^17)──► 64-byte key ─┬─ bytes 0–31  → AES-256 key
                                                └─ bytes 32–63 → HMAC-SHA256 key

[name length][file name][file data] ──AES-256-CBC (random IV, PKCS#7)──► ciphertext
HMAC-SHA256( header + ciphertext ) ──► 32-byte tag
```

* **AES-256-CBC.** CBC chains each block to the previous one, so identical data never encrypts to identical output. Every file gets a fresh random 16-byte IV.
* **scrypt key derivation.** Turns the password into a key slowly and with a lot of memory, so brute-forcing passwords is expensive. The random salt defeats pre-computed tables.
* **Encrypt-then-MAC.** The HMAC tag is checked **before** any output is kept. One flipped bit, and the file is rejected.
* **Key check value.** A 16-byte value derived from the key detects a wrong password instantly, without decrypting anything.
* **Private file names.** The original name is stored *inside* the encrypted data.
* **Streaming.** Files are processed in 1 MiB chunks: about 300 MB/s with constant memory use. Output goes to a temporary file and is renamed only when complete, so a crash never leaves a half-written file.

### `.aeslock` file format

| Offset | Size | Field |
|---|---|---|
| 0 | 7 | Magic `AESLOCK` |
| 7 | 1 | Format version (1) |
| 8 | 3 | scrypt log2(N), r, p |
| 11 | 1 | Reserved |
| 12 | 16 | Salt |
| 28 | 16 | IV |
| 44 | 16 | Key check |
| 60 | n × 16 | Ciphertext |
| end − 32 | 32 | HMAC-SHA256 tag |

### Security levels

| Level | scrypt N | RAM | Time per file |
|---|---|---|---|
| Fast | 2¹⁵ | 32 MB | ~0.06 s |
| Standard (default) | 2¹⁷ | 128 MB | ~0.25 s |
| Maximum | 2¹⁸ | 256 MB | ~0.5 s |

The level is stored in each file's header, so unlocking needs only the password.

---

## 4. Project structure

```
aes_file_locker/
├── main.py                 entry point: DPI fix, dependency check, start the GUI
├── locker/                 logic only, no GUI code
│   ├── crypto_engine.py    lock / unlock / read_header / make_tampered_copy
│   ├── mode_compare.py     ECB vs CBC image experiment + sample image
│   └── passwords.py        strength estimate + secure generator
├── ui/                     Tkinter interface
│   ├── theme.py            colours, fonts, ttk styles
│   ├── widgets.py          custom widgets (buttons, cards, toggle, file list, log…)
│   ├── app.py              main window, sidebar, background-thread worker
│   └── pages/              one file per screen
│       ├── lock.py   unlock.py   compare.py   inspect.py   about.py
├── tests/test_crypto_engine.py   12 automated tests
└── samples/                demo files (fictional data)
```

The **locker** package has no GUI code, so it can be tested on its own. The **ui** package only calls into it.
Encryption runs in a background thread, so the window never freezes. UI updates are passed back to the main thread through a queue (`App.call_soon`).

---

## 5. Suggested demo for the video

1. **Lock:** add the files from `samples/`, click **Generate** for a password, then click **Lock files**. Point out the ✓ marks, the timings and the random salt and IV in the log.
2. **Inspect:** open one `.aeslock` file, walk through the header fields and the colour-coded bytes, then click **Create tampered copy**.
3. **Unlock:** add the locked files and the tampered copy.
   * Correct password: the original files return with their names, and the tampered copy is rejected.
   * Wrong password: the app reports "wrong password — nothing was decrypted".
4. **ECB vs CBC:** the outline is still visible with ECB (98% repeated blocks) and gone with CBC (0%). Click **Save comparison PNG** for your slides.
5. **How it works:** use the diagram to explain the design.
