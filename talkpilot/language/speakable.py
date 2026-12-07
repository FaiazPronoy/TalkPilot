"""Render values so they are easy to hear on a call.

Phone numbers and order IDs are read digit by digit in groups. Money is read as
words. The output is Bangla script, which is what the TTS voices read best.
"""

from __future__ import annotations

from typing import Any

from talkpilot.language.gazetteer import AREAS
from talkpilot.language.numbers import _BN_0_99
from talkpilot.language.text import to_bangla_digits

DIGIT_WORDS = ["শূন্য", "এক", "দুই", "তিন", "চার", "পাঁচ", "ছয়", "সাত", "আট", "নয়"]


def digits_spoken(d: str) -> str:
    return " ".join(DIGIT_WORDS[int(c)] for c in d if c.isdigit())


def phone_spoken(phone: str) -> str:
    """01711234567 -> "শূন্য এক সাত এক এক, দুই তিন চার, পাঁচ ছয় সাত" (5, 3, 3 grouping)."""
    groups = [phone[:5], phone[5:8], phone[8:]]
    return ", ".join(digits_spoken(g) for g in groups if g)


def phone_masked(phone: str) -> str:
    """Only the last three digits, for confirming identity without reading the whole number."""
    return "শেষে " + digits_spoken(phone[-3:])


def order_spoken(order_id: str) -> str:
    digits = order_id.split("-")[-1]
    return "কে টি " + digits_spoken(digits)


def number_words(n: int) -> str:
    """Bangla words for 0 <= n < 10 crore."""
    if n < 0:
        raise ValueError("negative")
    if n < 100:
        return _BN_0_99[n]
    parts: list[str] = []
    for unit, word in ((10_000_000, "কোটি"), (100_000, "লাখ"), (1000, "হাজার")):
        if n >= unit:
            parts.append(f"{number_words(n // unit)} {word}")
            n %= unit
    if n >= 100:
        parts.append(f"{_BN_0_99[n // 100]}শো")
        n %= 100
    if n:
        parts.append(_BN_0_99[n])
    return " ".join(parts)


def money_spoken(amount: float) -> str:
    whole = round(amount)
    return f"{number_words(int(whole))} টাকা"


def money_display(amount: float) -> str:
    return f"৳{to_bangla_digits(f'{round(amount):,}')}"


def date_spoken(iso: str) -> str:
    y, m, d = iso.split("-")
    months = [
        "জানুয়ারি",
        "ফেব্রুয়ারি",
        "মার্চ",
        "এপ্রিল",
        "মে",
        "জুন",
        "জুলাই",
        "আগস্ট",
        "সেপ্টেম্বর",
        "অক্টোবর",
        "নভেম্বর",
        "ডিসেম্বর",
    ]
    del y
    return f"{number_words(int(d))} {months[int(m) - 1]}"


def address_spoken(addr: dict[str, Any]) -> str:
    area = addr.get("area", "")
    bn = AREAS.get(area, (area, []))[0]
    bits: list[str] = []
    if addr.get("flat"):
        bits.append(f"ফ্ল্যাট {_spoken_label(addr['flat'])}")
    if addr.get("house"):
        bits.append(f"বাসা {_spoken_label(addr['house'])}")
    if addr.get("road"):
        bits.append(f"রোড {_spoken_label(addr['road'])}")
    if addr.get("block"):
        bits.append(f"ব্লক {LETTERS.get(str(addr['block']).upper(), addr['block'])}")
    if addr.get("landmark"):
        bits.append(f"{addr['landmark']} এর কাছে")
    place = bn
    if addr.get("sector"):
        place = f"{bn} {_spoken_label(addr['sector'])}"
    bits.append(place)
    return ", ".join(bits)


def _spoken_label(label: str) -> str:
    """ "12/A" -> "বারো এ"."""
    head, _, tail = str(label).partition("/")
    out = number_words(int(head)) if head.isdigit() and int(head) < 10_000 else head
    return f"{out} {LETTERS.get(tail.upper(), tail)}".strip()


LETTERS = dict(
    zip(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        [
            "এ",
            "বি",
            "সি",
            "ডি",
            "ই",
            "এফ",
            "জি",
            "এইচ",
            "আই",
            "জে",
            "কে",
            "এল",
            "এম",
            "এন",
            "ও",
            "পি",
            "কিউ",
            "আর",
            "এস",
            "টি",
            "ইউ",
            "ভি",
            "ডাবলিউ",
            "এক্স",
            "ওয়াই",
            "জেড",
        ],
        strict=True,
    )
)
