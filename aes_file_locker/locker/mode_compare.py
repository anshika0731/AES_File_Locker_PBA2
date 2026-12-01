"""
mode_compare.py - shows visually why ECB mode is insecure.

The raw pixel bytes of an image are encrypted twice with the SAME AES-256 key:
  * ECB - every 16-byte block is encrypted on its own, so identical plaintext
          blocks give identical ciphertext blocks -> the picture's outline survives.
  * CBC - every block is XOR-ed with the previous ciphertext block (the first
          with a random IV) before encryption -> output looks like random noise.

Only the pixel data is encrypted; the image dimensions are kept so the result
can still be shown as a picture.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from Crypto.Cipher import AES
from Crypto.Random import get_random_bytes
from Crypto.Util.Padding import pad
from PIL import Image, ImageDraw, ImageFont

MAX_SIDE = 1000     # large photos are scaled down so the demo stays instant


@dataclass
class ModeStats:
    total_blocks: int
    unique_blocks: int
    seconds: float

    @property
    def repeated_percent(self) -> float:
        if not self.total_blocks:
            return 0.0
        return 100.0 * (self.total_blocks - self.unique_blocks) / self.total_blocks


@dataclass
class Comparison:
    original: Image.Image
    ecb: Image.Image
    cbc: Image.Image
    plain_stats: ModeStats
    ecb_stats: ModeStats
    cbc_stats: ModeStats
    key_hex: str
    iv_hex: str


def block_stats(data: bytes, seconds: float = 0.0) -> ModeStats:
    """Count how many 16-byte blocks are repeats of an earlier block."""
    blocks = [data[i:i + 16] for i in range(0, len(data) - len(data) % 16, 16)]
    return ModeStats(total_blocks=len(blocks), unique_blocks=len(set(blocks)), seconds=seconds)


def _encrypt_pixels(img: Image.Image, cipher) -> tuple[Image.Image, ModeStats]:
    raw = img.tobytes()
    t = time.perf_counter()
    ct = cipher.encrypt(pad(raw, AES.block_size))
    seconds = time.perf_counter() - t
    stats = block_stats(ct, seconds)
    # drop the padding so the byte count matches width * height * 3 again
    return Image.frombytes(img.mode, img.size, ct[:len(raw)]), stats


def compare_modes(image: Image.Image) -> Comparison:
    """Encrypt an image with AES-256 in ECB and CBC mode using one random key."""
    img = image.convert("RGB")
    if max(img.size) > MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE))

    key = get_random_bytes(32)       # AES-256
    iv = get_random_bytes(16)

    ecb_img, ecb_stats = _encrypt_pixels(img, AES.new(key, AES.MODE_ECB))
    cbc_img, cbc_stats = _encrypt_pixels(img, AES.new(key, AES.MODE_CBC, iv))
    return Comparison(original=img, ecb=ecb_img, cbc=cbc_img,
                      plain_stats=block_stats(img.tobytes()),
                      ecb_stats=ecb_stats, cbc_stats=cbc_stats,
                      key_hex=key.hex(), iv_hex=iv.hex())


# ----------------------------------------------------------------- drawing
def _font(size: int, bold: bool = True):
    names = (["arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf", "Inter-Bold.otf"] if bold
             else ["arial.ttf", "Arial.ttf", "DejaVuSans.ttf", "Inter-Regular.otf"])
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)     # Pillow >= 10.1
    except TypeError:
        return ImageFont.load_default()


def make_sample_image() -> Image.Image:
    """A flat-colour 'patient record' graphic - big uniform areas make ECB's leak obvious."""
    w, h = 720, 480
    img = Image.new("RGB", (w, h), (241, 245, 249))
    d = ImageDraw.Draw(img)

    d.rectangle([0, 0, w, 70], fill=(15, 23, 42))                        # top bar
    d.text((28, 18), "CITY HOSPITAL", font=_font(30), fill=(255, 255, 255))

    d.rounded_rectangle([50, 115, 300, 365], radius=36, fill=(37, 99, 235))   # blue tile
    d.rectangle([145, 150, 205, 330], fill=(255, 255, 255))                    # cross
    d.rectangle([85, 210, 265, 270], fill=(255, 255, 255))

    d.ellipse([370, 120, 470, 220], fill=(239, 68, 68))                   # heart
    d.ellipse([440, 120, 540, 220], fill=(239, 68, 68))
    d.polygon([(374, 190), (536, 190), (455, 290)], fill=(239, 68, 68))

    d.text((360, 315), "PATIENT", font=_font(48), fill=(15, 23, 42))
    d.text((360, 370), "RECORD", font=_font(48), fill=(15, 23, 42))

    d.rectangle([0, h - 40, w, h], fill=(20, 184, 166))                   # bottom bar
    return img


def save_comparison(cmp: Comparison, path: str) -> None:
    """Save Original | ECB | CBC side by side with labels - ready for a slide."""
    tile_w, tile_h = cmp.original.size
    gap, top, bottom = 24, 70, 70
    canvas = Image.new("RGB", (tile_w * 3 + gap * 4, tile_h + top + bottom), (11, 17, 32))
    d = ImageDraw.Draw(canvas)
    panels = [
        ("Original image", cmp.original, cmp.plain_stats, (226, 232, 240)),
        ("AES-256 ECB", cmp.ecb, cmp.ecb_stats, (248, 113, 113)),
        ("AES-256 CBC", cmp.cbc, cmp.cbc_stats, (45, 212, 191)),
    ]
    for i, (title, im, stats, colour) in enumerate(panels):
        x = gap + i * (tile_w + gap)
        canvas.paste(im, (x, top))
        d.text((x, 22), title, font=_font(28), fill=colour)
        d.text((x, top + tile_h + 20),
               f"Repeated 16-byte blocks: {stats.repeated_percent:.1f}%",
               font=_font(22, bold=False), fill=(148, 163, 184))
    canvas.save(path)
