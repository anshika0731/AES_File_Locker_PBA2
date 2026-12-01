"""passwords.py - password strength estimate and a secure password generator."""

from __future__ import annotations

import math
import secrets
import string

SYMBOLS = "!@#$%^&*-_=+?"
COMMON = {"password", "123456", "12345678", "qwerty", "admin", "welcome",
          "letmein", "iloveyou", "hospital", "patient", "abc123", "111111"}

# (minimum entropy bits, label, colour key used by the UI)
LEVELS = [
    (0,   "Very weak",   "danger"),
    (36,  "Weak",        "warn"),
    (60,  "Fair",        "info"),
    (80,  "Strong",      "accent"),
    (100, "Very strong", "accent"),
]


def entropy_bits(password: str) -> float:
    """Rough estimate: length x log2(size of the character pool used)."""
    if not password:
        return 0.0
    pool = 0
    if any(c.islower() for c in password):
        pool += 26
    if any(c.isupper() for c in password):
        pool += 26
    if any(c.isdigit() for c in password):
        pool += 10
    if any(not c.isalnum() for c in password):
        pool += 32
    bits = len(password) * math.log2(max(pool, 2))
    if password.lower() in COMMON or len(set(password)) <= 2:
        bits = min(bits, 10)                      # famous or repetitive passwords
    return bits


def strength(password: str) -> tuple[float, str, str]:
    """Return (score 0..1, label, colour key)."""
    bits = entropy_bits(password)
    label, colour = LEVELS[0][1], LEVELS[0][2]
    for minimum, name, col in LEVELS:
        if bits >= minimum:
            label, colour = name, col
    return min(bits / 100.0, 1.0), label, colour


def generate(length: int = 20) -> str:
    """Cryptographically random password containing every character class."""
    alphabet = string.ascii_letters + string.digits + SYMBOLS
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if (any(c.islower() for c in pw) and any(c.isupper() for c in pw)
                and any(c.isdigit() for c in pw) and any(c in SYMBOLS for c in pw)):
            return pw
