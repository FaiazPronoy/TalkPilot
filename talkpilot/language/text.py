"""Low level text helpers: Unicode normalization, Bangla digits, tokenization."""

from __future__ import annotations

import re
import unicodedata

BANGLA_DIGITS = "০১২৩৪৫৬৭৮৯"
_DIGIT_TABLE = str.maketrans(BANGLA_DIGITS, "0123456789")
_TO_BANGLA_TABLE = str.maketrans("0123456789", BANGLA_DIGITS)

# Characters that STT and keyboards produce interchangeably in Bangla.
_BN_FOLD = str.maketrans(
    {
        "ঊ": "উ",
        "ঈ": "ই",
        "‌": None,  # zero width non joiner
        "‍": None,  # zero width joiner
        "।": " ",
        "॥": " ",
    }
)

_TOKEN_RE = re.compile(r"[0-9]+(?:[.,][0-9]+)*|[a-z]+(?:'[a-z]+)?|[ঀ-৿]+|[+]")


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def to_ascii_digits(text: str) -> str:
    return text.translate(_DIGIT_TABLE)


def to_bangla_digits(text: str) -> str:
    return text.translate(_TO_BANGLA_TABLE)


def fold(text: str) -> str:
    """Canonical form used for matching: NFC, ASCII digits, lower case, folded Bangla vowels."""
    out = nfc(text).translate(_BN_FOLD)
    out = to_ascii_digits(out).lower()
    # Bangla words often carry a hasanta or nukta variant: NFC makes nukta forms stable.
    return out


def tokenize(text: str) -> list[str]:
    """Split folded text into tokens: numbers, Latin words, Bangla words.

    Hyphens and punctuation separate tokens, so "KT-10452" becomes ["kt", "10452"].
    """
    return _TOKEN_RE.findall(fold(text))


def is_bangla(token: str) -> bool:
    return any("ঀ" <= ch <= "৿" for ch in token)


def script_of(token: str) -> str:
    if is_bangla(token):
        return "bn"
    if token.isdigit():
        return "num"
    return "latin"
