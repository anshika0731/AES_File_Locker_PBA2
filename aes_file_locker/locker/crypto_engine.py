"""
crypto_engine.py - the cryptographic core of AES File Locker.

How a file is locked
--------------------
1. password + random 16-byte salt  --scrypt-->  64 bytes of key material
       bytes  0..31  -> AES-256 encryption key
       bytes 32..63  -> HMAC-SHA256 authentication key
2. payload = [2-byte name length][original file name][file contents]
   (the file name is encrypted too, so "Ravi_Kumar_MRI.pdf" is not leaked)
3. payload --AES-256-CBC (random 16-byte IV, PKCS#7 padding)--> ciphertext
4. tag = HMAC-SHA256(header + ciphertext)      (encrypt-then-MAC)

.aeslock file layout (all sizes in bytes)
-----------------------------------------
    offset  size  field
    0       7     magic  b"AESLOCK"
    7       1     format version (1)
    8       1     scrypt cost as a power of two: N = 2**log2_n
    9       1     scrypt r (block size)
    10      1     scrypt p (parallelism)
    11      1     reserved (0)
    12      16    salt
    28      16    IV (initialisation vector for CBC)
    44      16    key check - tells "wrong password" apart from "tampered file"
    60      n*16  ciphertext
    end-32  32    HMAC-SHA256 tag over everything before it

Files are processed in 1 MiB chunks, so even multi-GB scans and videos
are locked with constant, small memory use.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import struct
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from Crypto.Cipher import AES
from Crypto.Protocol.KDF import scrypt
from Crypto.Random import get_random_bytes
from Crypto.Util.Padding import pad, unpad

# ----------------------------------------------------------------- constants
MAGIC = b"AESLOCK"
VERSION = 1
EXTENSION = ".aeslock"

SALT_SIZE = 16
IV_SIZE = 16                 # AES block size
KEY_CHECK_SIZE = 16
TAG_SIZE = 32                # HMAC-SHA256 output
BLOCK = AES.block_size       # 16
CHUNK = 1024 * 1024          # 1 MiB (a multiple of 16)
MAX_LOCKED_NAME = 100        # keeps .aeslock names short (Windows 260-char path limit)

HEADER_FORMAT = ">7sBBBBB16s16s16s"          # big-endian, no padding
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)  # 60

# Security levels offered in the GUI -> scrypt parameters.
# A higher N makes every password guess slower and more memory-hungry.
SECURITY_LEVELS = {
    "Fast":     {"log2_n": 15, "r": 8, "p": 1},   # ~32 MB RAM, ~0.06 s
    "Standard": {"log2_n": 17, "r": 8, "p": 1},   # ~128 MB RAM, ~0.25 s
    "Maximum":  {"log2_n": 18, "r": 8, "p": 1},   # ~256 MB RAM, ~0.5 s
}
DEFAULT_LEVEL = "Standard"

# Upper bound accepted when unlocking, so a malicious header can't ask for
# a key derivation that needs gigabytes of RAM.
MAX_LOG2_N = 20

ProgressFn = Optional[Callable[[int, int], None]]   # (bytes_done, bytes_total)


# ---------------------------------------------------------------- exceptions
class LockerError(Exception):
    """Base class for every error this module raises on purpose."""


class InvalidFileError(LockerError):
    """The file is not an .aeslock file, or it is truncated."""


class WrongPasswordError(LockerError):
    """The password does not match the one used to lock the file."""


class TamperedError(LockerError):
    """The password is right but the file contents were changed."""


# ------------------------------------------------------------------ results
@dataclass
class LockResult:
    source: str
    output: str
    original_size: int
    locked_size: int
    seconds: float
    kdf_seconds: float
    level: str
    salt_hex: str
    iv_hex: str
    preview_hex: str              # first ciphertext bytes, for display


@dataclass
class UnlockResult:
    source: str
    output: str
    restored_size: int
    seconds: float
    kdf_seconds: float


@dataclass
class HeaderInfo:
    path: str
    file_size: int
    version: int
    log2_n: int
    r: int
    p: int
    salt: bytes
    iv: bytes
    key_check: bytes
    ciphertext_size: int
    tag: bytes
    raw_header: bytes = field(repr=False)

    @property
    def kdf_memory_mb(self) -> int:
        # scrypt memory use is about 128 * r * N bytes
        return (128 * self.r * (2 ** self.log2_n)) // (1024 * 1024)


# -------------------------------------------------------------- key handling
def derive_keys(password: str, salt: bytes, log2_n: int, r: int, p: int) -> tuple[bytes, bytes]:
    """Stretch the password with scrypt into (aes_key, hmac_key)."""
    material = scrypt(password.encode("utf-8"), salt, key_len=64, N=2 ** log2_n, r=r, p=p)
    return material[:32], material[32:]


def make_key_check(mac_key: bytes) -> bytes:
    """A short value stored in the header to detect a wrong password quickly."""
    return hmac.new(mac_key, b"AESLOCK key check", hashlib.sha256).digest()[:KEY_CHECK_SIZE]


# ----------------------------------------------------------------- helpers
def unique_path(path: str) -> str:
    """Return `path`, or 'name (1).ext', 'name (2).ext'... if it already exists."""
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{base} ({i}){ext}"):
        i += 1
    return f"{base} ({i}){ext}"


def safe_filename(name: str) -> str:
    """Strip any folder parts so a crafted file can't write outside the output folder."""
    name = name.replace("\\", "/").split("/")[-1].strip()
    if name in ("", ".", ".."):
        return "unlocked_file"
    return name


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def locked_name(original: str) -> str:
    """Name for the .aeslock file. Long names are shortened - the real name is
    stored inside the encrypted data and restored exactly on unlock."""
    if len(original) > MAX_LOCKED_NAME:
        stem, ext = os.path.splitext(original)
        ext = ext[:15]
        original = stem[:MAX_LOCKED_NAME - len(ext) - 1] + "~" + ext
    return original + EXTENSION


def temp_path(folder: str) -> str:
    """Short, unique temporary file name used while a file is being written."""
    return os.path.join(folder, f".aeslock-{os.getpid()}-{time.time_ns()}.part")


def _remove_quietly(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


# --------------------------------------------------------------------- lock
def lock_file(src: str, password: str, out_dir: Optional[str] = None,
              level: str = DEFAULT_LEVEL, progress: ProgressFn = None) -> LockResult:
    """Encrypt `src` into '<src>.aeslock'. Returns details about the operation."""
    if not password:
        raise LockerError("Password must not be empty.")
    params = SECURITY_LEVELS[level]
    started = time.perf_counter()

    # 1. Fresh random salt and IV for every file
    salt = get_random_bytes(SALT_SIZE)
    iv = get_random_bytes(IV_SIZE)

    # 2. Password -> keys
    t = time.perf_counter()
    enc_key, mac_key = derive_keys(password, salt, params["log2_n"], params["r"], params["p"])
    kdf_seconds = time.perf_counter() - t

    header = struct.pack(HEADER_FORMAT, MAGIC, VERSION, params["log2_n"], params["r"],
                         params["p"], 0, salt, iv, make_key_check(mac_key))

    # 3. Encrypted payload starts with the original file name
    name = os.path.basename(src).encode("utf-8")[:1024]
    buffer = struct.pack(">H", len(name)) + name

    out_dir = out_dir or os.path.dirname(os.path.abspath(src))
    out_path = unique_path(os.path.join(out_dir, locked_name(os.path.basename(src))))
    tmp_path = temp_path(out_dir)

    cipher = AES.new(enc_key, AES.MODE_CBC, iv)
    mac = hmac.new(mac_key, header, hashlib.sha256)
    total = os.path.getsize(src)
    done = 0
    preview = b""

    try:
        with open(src, "rb") as fin, open(tmp_path, "wb") as fout:
            fout.write(header)
            while True:
                chunk = fin.read(CHUNK)
                if not chunk:
                    break
                done += len(chunk)
                buffer += chunk
                usable = len(buffer) - (len(buffer) % BLOCK)   # whole blocks only
                if usable:
                    ct = cipher.encrypt(buffer[:usable])
                    buffer = buffer[usable:]
                    mac.update(ct)
                    fout.write(ct)
                    preview = preview or ct[:32]
                if progress:
                    progress(done, total)
            # 4. Last (partial) block gets PKCS#7 padding - always adds 1..16 bytes
            ct = cipher.encrypt(pad(buffer, BLOCK))
            mac.update(ct)
            fout.write(ct)
            preview = preview or ct[:32]
            # 5. Authentication tag
            fout.write(mac.digest())
        os.replace(tmp_path, out_path)       # appears only once fully written
    except BaseException:
        _remove_quietly(tmp_path)
        raise

    if progress:
        progress(total, total)
    return LockResult(
        source=src, output=out_path, original_size=total,
        locked_size=os.path.getsize(out_path),
        seconds=time.perf_counter() - started, kdf_seconds=kdf_seconds, level=level,
        salt_hex=salt.hex(), iv_hex=iv.hex(), preview_hex=preview.hex(),
    )


# ------------------------------------------------------------------- header
def read_header(path: str) -> HeaderInfo:
    """Parse and sanity-check the header of an .aeslock file (no password needed)."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        raw = f.read(HEADER_SIZE)
        if size >= HEADER_SIZE + TAG_SIZE:
            f.seek(size - TAG_SIZE)
            tag = f.read(TAG_SIZE)
        else:
            tag = b""
    if len(raw) < HEADER_SIZE or not raw.startswith(MAGIC):
        raise InvalidFileError("This is not an AES Locker (.aeslock) file.")

    magic, version, log2_n, r, p, _reserved, salt, iv, key_check = struct.unpack(HEADER_FORMAT, raw)
    if version != VERSION:
        raise InvalidFileError(f"Unsupported file version {version}.")
    if not (10 <= log2_n <= MAX_LOG2_N) or not (1 <= r <= 32) or not (1 <= p <= 16):
        raise InvalidFileError("Header has invalid key-derivation settings.")

    ct_size = size - HEADER_SIZE - TAG_SIZE
    if ct_size < BLOCK or ct_size % BLOCK:
        raise InvalidFileError("File is truncated or corrupted.")

    return HeaderInfo(path=path, file_size=size, version=version, log2_n=log2_n, r=r, p=p,
                      salt=salt, iv=iv, key_check=key_check, ciphertext_size=ct_size,
                      tag=tag, raw_header=raw)


# ------------------------------------------------------------------- unlock
def unlock_file(src: str, password: str, out_dir: Optional[str] = None,
                progress: ProgressFn = None) -> UnlockResult:
    """Decrypt an .aeslock file back to its original name and contents."""
    started = time.perf_counter()
    info = read_header(src)

    t = time.perf_counter()
    enc_key, mac_key = derive_keys(password, info.salt, info.log2_n, info.r, info.p)
    kdf_seconds = time.perf_counter() - t

    # Fast, constant-time password check before touching the ciphertext
    if not hmac.compare_digest(make_key_check(mac_key), info.key_check):
        raise WrongPasswordError("Wrong password.")

    out_dir = out_dir or os.path.dirname(os.path.abspath(src))
    tmp_path = temp_path(out_dir)

    cipher = AES.new(enc_key, AES.MODE_CBC, info.iv)
    mac = hmac.new(mac_key, info.raw_header, hashlib.sha256)

    name: Optional[str] = None
    head = b""            # collects the name prefix
    held = b""            # last decrypted block, kept back for unpadding
    remaining = info.ciphertext_size
    total = remaining

    try:
        with open(src, "rb") as fin, open(tmp_path, "wb") as fout:
            fin.seek(HEADER_SIZE)
            while remaining:
                ct = fin.read(min(CHUNK, remaining))
                if not ct:
                    raise InvalidFileError("File ended unexpectedly.")
                remaining -= len(ct)
                mac.update(ct)
                pt = held + cipher.decrypt(ct)
                held, pt = pt[-BLOCK:], pt[:-BLOCK]       # keep last block back

                if name is None:                          # still reading the name
                    head += pt
                    if len(head) >= 2:
                        n = struct.unpack(">H", head[:2])[0]
                        if len(head) >= 2 + n:
                            name = head[2:2 + n].decode("utf-8", errors="replace")
                            fout.write(head[2 + n:])
                            head = b""
                else:
                    fout.write(pt)
                if progress:
                    progress(total - remaining, total)

            # Verify the HMAC tag BEFORE trusting anything we decrypted
            if not hmac.compare_digest(mac.digest(), info.tag):
                raise TamperedError("File has been modified or corrupted - integrity check failed.")

            last = unpad(held, BLOCK)
            if name is None:                               # tiny file: name ends in last block
                head += last
                n = struct.unpack(">H", head[:2])[0]
                name = head[2:2 + n].decode("utf-8", errors="replace")
                last = head[2 + n:]
            fout.write(last)

        out_path = unique_path(os.path.join(out_dir, safe_filename(name)))
        os.replace(tmp_path, out_path)
    except BaseException:
        _remove_quietly(tmp_path)
        raise

    return UnlockResult(source=src, output=out_path, restored_size=os.path.getsize(out_path),
                        seconds=time.perf_counter() - started, kdf_seconds=kdf_seconds)


# --------------------------------------------------------------- demo tools
def make_tampered_copy(path: str) -> str:
    """Copy an .aeslock file and flip one bit in its ciphertext (for the demo)."""
    info = read_header(path)
    with open(path, "rb") as f:
        data = bytearray(f.read())
    position = HEADER_SIZE + info.ciphertext_size // 2
    data[position] ^= 0x01
    base = path[:-len(EXTENSION)] if path.endswith(EXTENSION) else path
    out = unique_path(base + "_TAMPERED" + EXTENSION)
    with open(out, "wb") as f:
        f.write(data)
    return out
