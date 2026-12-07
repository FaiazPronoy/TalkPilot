"""Entity parsers: phone, order ID, money, date, Dhaka address, yes and no.

Every entity keeps the raw tokens it came from next to the normalized value.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from talkpilot.language import gazetteer as gz
from talkpilot.language.numbers import (
    NumberRun,
    best_cardinal_prefix,
    best_cardinal_suffix,
    classify,
    find_runs,
)
from talkpilot.language.speakable import LETTERS
from talkpilot.language.text import fold

PHONE_RE = re.compile(r"(?:\+?88)?(01[1-9]\d{8})")
ORDER_PREFIX = {"kt", fold("কেটি"), fold("কে টি")}
ORDER_ID_DIGITS = 5


@dataclass(frozen=True, slots=True)
class Entity:
    kind: str
    value: Any
    raw: str
    start: int
    end: int
    extra: dict[str, Any] = field(default_factory=dict)


def _raw(tokens: list[str], start: int, end: int) -> str:
    return " ".join(tokens[start:end])


# Words allowed inside a spoken phone number without breaking it.
_PHONE_GLUE = {"plus", "dash", "hyphen", fold("প্লাস")}


def parse_phones(tokens: list[str]) -> list[Entity]:
    out: list[Entity] = []
    runs = _digit_runs(tokens, glue=_PHONE_GLUE)
    for run in runs:
        digits = run.digits
        if not digits:
            continue
        for m in PHONE_RE.finditer(digits):
            # Reject matches that are part of a longer digit string.
            tail = digits[m.end() :]
            if tail[:1].isdigit():
                continue
            out.append(
                Entity("phone", m.group(1), _raw(tokens, run.start, run.end), run.start, run.end)
            )
            break
        else:
            if 6 <= len(digits) < 11 and digits.startswith("01"):
                out.append(
                    Entity(
                        "partial_phone",
                        digits,
                        _raw(tokens, run.start, run.end),
                        run.start,
                        run.end,
                        {"missing": 11 - len(digits)},
                    )
                )
    return out


def _digit_runs(tokens: list[str], glue: set[str]) -> list[NumberRun]:
    """Runs of digit-capable tokens, allowing glue words in between."""
    kept = [i for i, t in enumerate(tokens) if t not in glue]
    sub = [tokens[i] for i in kept]
    runs = find_runs(sub)
    mapped: list[NumberRun] = []
    for r in runs:
        owners = tuple(kept[i] for i in r.item_tokens)
        mapped.append(NumberRun(kept[r.start], kept[r.end - 1] + 1, r.items, owners))
    return mapped


def parse_order_ids(tokens: list[str], *, allow_bare: bool = False) -> list[Entity]:
    """Order IDs look like KT-10452. Spoken: "KT 10452", "k t one zero four five two",
    "কেটি ১০৪৫২". With ``allow_bare`` a lone five digit number counts too (the agent
    just asked for the order number)."""
    out: list[Entity] = []
    n = len(tokens)
    i = 0
    while i < n:
        start = None
        j = i
        if tokens[i] in ORDER_PREFIX:
            start, j = i, i + 1
        elif (tokens[i] == "k" and i + 1 < n and tokens[i + 1] == "t") or (
            tokens[i] == fold("কে") and i + 1 < n and tokens[i + 1] == fold("টি")
        ):
            start, j = i, i + 2
        elif tokens[i].startswith("kt") and tokens[i][2:].isdigit():
            digits = tokens[i][2:]
            if len(digits) == ORDER_ID_DIGITS:
                out.append(Entity("order_id", f"KT-{digits}", tokens[i], i, i + 1))
            i += 1
            continue
        if start is not None:
            runs = [r for r in _digit_runs(tokens[j:], glue=set()) if r.start == 0]
            if runs:
                d = runs[0].digits
                if d and len(d) >= ORDER_ID_DIGITS:
                    d5 = d[:ORDER_ID_DIGITS]
                    end = j + runs[0].end
                    out.append(Entity("order_id", f"KT-{d5}", _raw(tokens, start, end), start, end))
                    i = end
                    continue
                if d:
                    end = j + runs[0].end
                    out.append(
                        Entity(
                            "partial_order_id",
                            d,
                            _raw(tokens, start, end),
                            start,
                            end,
                            {"missing": ORDER_ID_DIGITS - len(d)},
                        )
                    )
                    i = end
                    continue
        i += 1
    if not out and allow_bare:
        for r in _digit_runs(tokens, glue=set()):
            d = r.digits
            if d and len(d) == ORDER_ID_DIGITS:
                out.append(
                    Entity("order_id", f"KT-{d}", _raw(tokens, r.start, r.end), r.start, r.end)
                )
    return out


MONEY_MARKERS = {
    "taka",
    "tk",
    "tak",
    "takar",
    "bdt",
    "৳",
    fold("টাকা"),
    fold("টাকার"),
    fold("টাকায়"),
    fold("টেকা"),
}


def parse_money(tokens: list[str]) -> list[Entity]:
    out: list[Entity] = []
    runs = find_runs(tokens)
    for r in runs:
        after = tokens[r.end] if r.end < len(tokens) else ""
        before = tokens[r.start - 1] if r.start > 0 else ""
        got: tuple[float, NumberRun] | None = None
        if after in MONEY_MARKERS:
            got = best_cardinal_suffix(r)
            end = r.end + 1
        elif before in MONEY_MARKERS:
            got = best_cardinal_prefix(r)
            end = r.end
        if got is None:
            continue
        value, sub = got
        start = sub.start if after in MONEY_MARKERS else r.start - 1
        if after not in MONEY_MARKERS:
            end = sub.end
        out.append(Entity("money", round(value, 2), _raw(tokens, start, end), start, end))
    return out


def parse_numbers(tokens: list[str]) -> list[Entity]:
    out: list[Entity] = []
    for r in find_runs(tokens):
        v = r.value
        if v is not None:
            out.append(Entity("number", v, _raw(tokens, r.start, r.end), r.start, r.end))
    return out


# Dates ---------------------------------------------------------------------

_WEEKDAYS: dict[str, int] = {}
for _idx, _names in enumerate(
    [
        ["monday", "sombar", "shombar", "সোমবার"],
        ["tuesday", "mongolbar", "mongalbar", "মঙ্গলবার"],
        ["wednesday", "budhbar", "budbar", "বুধবার"],
        ["thursday", "brihospotibar", "brihoshpotibar", "bishudbar", "বৃহস্পতিবার"],
        ["friday", "shukrobar", "sukrobar", "jummabar", "শুক্রবার"],
        ["saturday", "shonibar", "sonibar", "শনিবার"],
        ["sunday", "robibar", "robibar", "রবিবার", "রোববার"],
    ]
):
    for _n in _names:
        _WEEKDAYS[fold(_n)] = _idx

_TODAY = {fold(w) for w in ["aj", "aaj", "ajke", "aajke", "today", "আজ", "আজকে"]}
_KAL = {fold(w) for w in ["kal", "kalke", "kaal", "kaalke", "কাল", "কালকে"]}
_TOMORROW = {"tomorrow"}
_YESTERDAY = {"yesterday", "gotokal", fold("গতকাল")}
_PORSHU = {fold(w) for w in ["porshu", "porshudin", "porsu", "পরশু"]}
_NEXT = {fold(w) for w in ["agami", "next", "ashche", "asche", "porer", "আগামী", "আসছে", "পরের"]}
_LAST = {fold(w) for w in ["gotto", "goto", "last", "previous", "আগের", "গত"]}
_THIS = {fold(w) for w in ["ei", "this", "এই"]}
_TARIKH = {fold(w) for w in ["tarikh", "tarik", "তারিখ", "date"]}
# Past tense markers that turn "kal" into yesterday.
_PAST = {
    fold(w)
    for w in [
        "chilo",
        "silo",
        "hoyechilo",
        "hoisilo",
        "dilam",
        "dichi",
        "disi",
        "korechi",
        "korsi",
        "korlam",
        "pathaisi",
        "pathiyechi",
        "ashar kotha chilo",
        "chhilo",
        "ছিল",
        "দিলাম",
        "দিয়েছি",
        "করেছি",
        "করলাম",
        "হয়েছিল",
        "পাঠিয়েছি",
        "এসেছিল",
        "আসার",
    ]
}


def parse_dates(tokens: list[str], today: date) -> list[Entity]:
    out: list[Entity] = []
    past = any(t in _PAST for t in tokens)
    for i, t in enumerate(tokens):
        if t in _TODAY:
            out.append(Entity("date", today.isoformat(), t, i, i + 1, {"rel": "today"}))
        elif t in _KAL:
            if i > 0 and tokens[i - 1] in _YESTERDAY:
                continue
            d = today - timedelta(days=1) if past else today + timedelta(days=1)
            out.append(Entity("date", d.isoformat(), t, i, i + 1, {"rel": "kal", "past": past}))
        elif t in _TOMORROW:
            out.append(Entity("date", (today + timedelta(days=1)).isoformat(), t, i, i + 1))
        elif t in _YESTERDAY:
            out.append(Entity("date", (today - timedelta(days=1)).isoformat(), t, i, i + 1))
        elif t in _PORSHU:
            d = today - timedelta(days=2) if past else today + timedelta(days=2)
            out.append(Entity("date", d.isoformat(), t, i, i + 1, {"rel": "porshu", "past": past}))
        elif t in _WEEKDAYS:
            wd = _WEEKDAYS[t]
            prev = tokens[i - 1] if i > 0 else ""
            start = i - 1 if prev in _NEXT | _LAST | _THIS else i
            delta = (wd - today.weekday()) % 7
            if prev in _NEXT:
                delta = delta or 7
            elif prev in _LAST or past:
                delta = -((today.weekday() - wd) % 7 or 7)
            out.append(
                Entity(
                    "date",
                    (today + timedelta(days=delta)).isoformat(),
                    _raw(tokens, start, i + 1),
                    start,
                    i + 1,
                )
            )
        elif t in _TARIKH and i > 0:
            items = classify(tokens[i - 1])
            if items and len(items) == 1 and items[0].kind == "num":
                day = int(items[0].value)
                if 1 <= day <= 31:
                    y, m = today.year, today.month
                    if day < today.day and not past:
                        m += 1
                        if m == 13:
                            y, m = y + 1, 1
                    try:
                        d = date(y, m, day)
                    except ValueError:
                        continue
                    out.append(
                        Entity("date", d.isoformat(), _raw(tokens, i - 1, i + 1), i - 1, i + 1)
                    )
    return out


# Addresses -----------------------------------------------------------------


def find_area(tokens: list[str]) -> tuple[str, int, int] | None:
    for size in range(gz.MAX_AREA_WORDS, 0, -1):
        for i in range(0, len(tokens) - size + 1):
            key = tuple(tokens[i : i + size])
            if key in gz.AREA_INDEX:
                return gz.AREA_INDEX[key], i, i + size
    return None


def _number_after(tokens: list[str], i: int) -> tuple[str, int] | None:
    """A house or road number right after index i: "road 7", "basha 12/a", "road saat"."""
    if i >= len(tokens):
        return None
    runs = [r for r in find_runs(tokens[i:]) if r.start == 0]
    if not runs:
        # house letters like "a" after a number are handled by the caller
        return None
    r = runs[0]
    v = r.value
    if v is None:
        d = r.digits
        if d is None:
            return None
        return d, i + r.end
    label = str(int(v)) if float(v).is_integer() else str(v)
    end = i + r.end
    if (
        end < len(tokens)
        and len(tokens[end]) == 1
        and tokens[end].isalpha()
        and tokens[end].isascii()
    ):
        label += "/" + tokens[end].upper()
        end += 1
    return label, end


_POSSESSIVE = {"er", "r", fold("এর"), fold("র")}
_BN_LETTERS = {fold(bn): en for en, bn in LETTERS.items()}
_ADDRESS_WORDS = (
    gz.ROAD_WORDS
    | gz.HOUSE_WORDS
    | gz.BLOCK_WORDS
    | gz.SECTOR_WORDS
    | gz.FLAT_WORDS
    | gz.NEAR_WORDS
)


def _landmark_word(tok: str) -> bool:
    if tok in _ADDRESS_WORDS or classify(tok) is not None or len(tok) == 1:
        return False
    return (tok,) not in gz.AREA_INDEX


def parse_address(tokens: list[str]) -> Entity | None:
    """Parse a Dhaka address into area, sector, road, house, block, flat and landmark."""
    found = find_area(tokens)
    if not found:
        return None
    area, a_start, a_end = found
    parts: dict[str, Any] = {"area": area}
    lo, hi = a_start, a_end
    # Area number right after the area name: "Mirpur 10", "Gulshan 2", "Uttara sector 7".
    num = _number_after(tokens, a_end)
    if num and area in ("Mirpur", "Gulshan", "Uttara", "Banani", "Mohakhali"):
        parts["sector"] = num[0]
        hi = max(hi, num[1])
    i = 0
    n = len(tokens)
    while i < n:
        t = tokens[i]
        key = None
        if t in gz.ROAD_WORDS:
            key = "road"
        elif t in gz.HOUSE_WORDS:
            key = "house"
        elif t in gz.BLOCK_WORDS:
            key = "block"
        elif t in gz.SECTOR_WORDS:
            key = "sector"
        elif t in gz.FLAT_WORDS:
            key = "flat"
        if key:
            got = _number_after(tokens, i + 1)
            if got:
                parts[key] = got[0]
                lo, hi = min(lo, i), max(hi, got[1])
                i = got[1]
                continue
            # "block c", "ব্লক সি", "flat 3b"
            nxt = tokens[i + 1] if i + 1 < n else ""
            letter = _BN_LETTERS.get(nxt) or (
                nxt.upper() if len(nxt) <= 2 and nxt.isascii() else ""
            )
            if letter:
                parts[key] = letter
                lo, hi = min(lo, i), max(hi, i + 2)
                i += 2
                continue
            # number before the word: "7 number road", "12 no basha"
            if i >= 1:
                j = i - 1
                if tokens[j] in ("no", "number", fold("নম্বর"), fold("নাম্বার")) and j >= 1:
                    j -= 1
                items = classify(tokens[j])
                if items and items[0].kind == "num":
                    parts[key] = str(int(items[0].value))
                    lo, hi = min(lo, j), max(hi, i + 1)
        if t in gz.NEAR_WORDS and i >= 1:
            # landmark is the one to three words before "pashe" / after "near"
            if t == "near" and i + 1 < n:
                lm = tokens[i + 1 : min(n, i + 4)]
                parts["landmark"] = " ".join(lm)
                hi = max(hi, min(n, i + 4))
            else:
                j = i - 1
                if tokens[j] in _POSSESSIVE and j >= 1:
                    j -= 1
                words: list[str] = []
                while j >= 0 and len(words) < 3 and _landmark_word(tokens[j]):
                    words.insert(0, tokens[j])
                    j -= 1
                if words:
                    parts["landmark"] = " ".join(words)
                    lo = min(lo, j + 1)
                    hi = max(hi, i + 1)
        i += 1
    parts["outside_city"] = area in gz.OUTSIDE_DHAKA_CITY
    return Entity("address", parts, _raw(tokens, lo, hi), lo, hi)


def address_is_complete(addr: dict[str, Any]) -> bool:
    """A courier needs an area and at least one of house, road or landmark."""
    return bool(addr.get("area")) and any(addr.get(k) for k in ("house", "road", "landmark"))


def format_address(addr: dict[str, Any]) -> str:
    """Canonical English one line form stored in the shop database."""
    bits: list[str] = []
    if addr.get("flat"):
        bits.append(f"Flat {addr['flat']}")
    if addr.get("house"):
        bits.append(f"House {addr['house']}")
    if addr.get("road"):
        bits.append(f"Road {addr['road']}")
    if addr.get("block"):
        bits.append(f"Block {addr['block']}")
    if addr.get("landmark"):
        bits.append(f"near {addr['landmark']}")
    area = addr.get("area", "")
    if addr.get("sector"):
        area = f"{area} {addr['sector']}"
    bits.append(area)
    return ", ".join(bits)
