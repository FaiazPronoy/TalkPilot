"""Deterministic number parsing for Bangla script, romanized Bangla and English.

Two readings are produced for every run of number tokens:

* ``value``: the cardinal reading ("ek hajar pachsho" -> 1500), or None when the
  run is not a well formed cardinal ("ek dui tin").
* ``digits``: the digit by digit reading ("zero one seven double one" -> "01711"),
  or None when the run contains a multiplier or a fraction.

Entity parsers pick the reading they need.
"""

from __future__ import annotations

from dataclasses import dataclass

from talkpilot.language.text import fold

# Bangla script cardinals 0..99, written in their common standard spelling.
_BN_0_99 = [
    "শূন্য",
    "এক",
    "দুই",
    "তিন",
    "চার",
    "পাঁচ",
    "ছয়",
    "সাত",
    "আট",
    "নয়",
    "দশ",
    "এগারো",
    "বারো",
    "তেরো",
    "চৌদ্দ",
    "পনেরো",
    "ষোলো",
    "সতেরো",
    "আঠারো",
    "উনিশ",
    "বিশ",
    "একুশ",
    "বাইশ",
    "তেইশ",
    "চব্বিশ",
    "পঁচিশ",
    "ছাব্বিশ",
    "সাতাশ",
    "আটাশ",
    "ঊনত্রিশ",
    "ত্রিশ",
    "একত্রিশ",
    "বত্রিশ",
    "তেত্রিশ",
    "চৌত্রিশ",
    "পঁয়ত্রিশ",
    "ছত্রিশ",
    "সাঁইত্রিশ",
    "আটত্রিশ",
    "ঊনচল্লিশ",
    "চল্লিশ",
    "একচল্লিশ",
    "বিয়াল্লিশ",
    "তেতাল্লিশ",
    "চুয়াল্লিশ",
    "পঁয়তাল্লিশ",
    "ছেচল্লিশ",
    "সাতচল্লিশ",
    "আটচল্লিশ",
    "ঊনপঞ্চাশ",
    "পঞ্চাশ",
    "একান্ন",
    "বাহান্ন",
    "তিপ্পান্ন",
    "চুয়ান্ন",
    "পঞ্চান্ন",
    "ছাপ্পান্ন",
    "সাতান্ন",
    "আটান্ন",
    "ঊনষাট",
    "ষাট",
    "একষট্টি",
    "বাষট্টি",
    "তেষট্টি",
    "চৌষট্টি",
    "পঁয়ষট্টি",
    "ছেষট্টি",
    "সাতষট্টি",
    "আটষট্টি",
    "ঊনসত্তর",
    "সত্তর",
    "একাত্তর",
    "বাহাত্তর",
    "তিয়াত্তর",
    "চুয়াত্তর",
    "পঁচাত্তর",
    "ছিয়াত্তর",
    "সাতাত্তর",
    "আটাত্তর",
    "ঊনআশি",
    "আশি",
    "একাশি",
    "বিরাশি",
    "তিরাশি",
    "চুরাশি",
    "পঁচাশি",
    "ছিয়াশি",
    "সাতাশি",
    "অষ্টাশি",
    "ঊননব্বই",
    "নব্বই",
    "একানব্বই",
    "বিরানব্বই",
    "তিরানব্বই",
    "চুরানব্বই",
    "পঁচানব্বই",
    "ছিয়ানব্বই",
    "সাতানব্বই",
    "আটানব্বই",
    "নিরানব্বই",
]
if len(_BN_0_99) != 100:
    raise RuntimeError("Bangla number table must hold 0 to 99")

# Spelling variants seen in STT output and typed text.
_BN_VARIANTS: dict[str, int] = {
    "শুন্য": 0,
    "দু": 2,
    "পাচ": 5,
    "ছ": 6,
    "ছয়": 6,
    "নয়": 9,
    "এগার": 11,
    "তের": 13,
    "পনের": 15,
    "ষোল": 16,
    "সতের": 17,
    "আঠার": 18,
    "জিরো": 0,
    "ওয়ান": 1,
    "টু": 2,
    "থ্রি": 3,
    "ফোর": 4,
    "ফাইভ": 5,
    "সিক্স": 6,
    "সেভেন": 7,
    "এইট": 8,
    "নাইন": 9,
}

_ROMAN: dict[str, int] = {
    "shunno": 0,
    "shunyo": 0,
    "sunno": 0,
    "zero": 0,
    "ek": 1,
    "one": 1,
    "dui": 2,
    "du": 2,
    "two": 2,
    "tin": 3,
    "teen": 3,
    "three": 3,
    "char": 4,
    "chaar": 4,
    "four": 4,
    "panch": 5,
    "pach": 5,
    "paanch": 5,
    "paach": 5,
    "five": 5,
    "choy": 6,
    "chhoy": 6,
    "choi": 6,
    "chhoi": 6,
    "six": 6,
    "sat": 7,
    "saat": 7,
    "seven": 7,
    "aat": 8,
    "aath": 8,
    "eight": 8,
    "noy": 9,
    "noi": 9,
    "nine": 9,
    "dosh": 10,
    "dos": 10,
    "ten": 10,
    "egaro": 11,
    "eggaro": 11,
    "eleven": 11,
    "baro": 12,
    "twelve": 12,
    "tero": 13,
    "thirteen": 13,
    "choddo": 14,
    "chouddo": 14,
    "fourteen": 14,
    "ponero": 15,
    "ponro": 15,
    "fifteen": 15,
    "sholo": 16,
    "solo": 16,
    "sixteen": 16,
    "sotero": 17,
    "shotero": 17,
    "seventeen": 17,
    "atharo": 18,
    "aatharo": 18,
    "eighteen": 18,
    "unish": 19,
    "nineteen": 19,
    "bish": 20,
    "bis": 20,
    "twenty": 20,
    "ekush": 21,
    "baish": 22,
    "teish": 23,
    "chobbish": 24,
    "pochish": 25,
    "pochis": 25,
    "panchish": 25,
    "tirish": 30,
    "trish": 30,
    "thirty": 30,
    "poyotrish": 35,
    "poitrish": 35,
    "chollish": 40,
    "forty": 40,
    "poytallish": 45,
    "poyetallish": 45,
    "ponchash": 50,
    "panchash": 50,
    "fifty": 50,
    "ponchanno": 55,
    "shat": 60,
    "sixty": 60,
    "poyshotti": 65,
    "sottor": 70,
    "shottor": 70,
    "seventy": 70,
    "ekattor": 71,
    "pochattor": 75,
    "ashi": 80,
    "eighty": 80,
    "pochashi": 85,
    "nobboi": 90,
    "ninety": 90,
    "pochanobboi": 95,
    "niranobboi": 99,
}

WORD_VALUES: dict[str, int] = {}
for _i, _w in enumerate(_BN_0_99):
    WORD_VALUES[fold(_w)] = _i
for _w, _v in _BN_VARIANTS.items():
    WORD_VALUES[fold(_w)] = _v
WORD_VALUES.update(_ROMAN)

MULTIPLIERS: dict[str, int] = {
    "sho": 100,
    "shoo": 100,
    "hundred": 100,
    fold("শো"): 100,
    fold("শ"): 100,
    fold("শত"): 100,
    fold("হান্ড্রেড"): 100,
    "hajar": 1000,
    "hazar": 1000,
    "thousand": 1000,
    "k": 1000,
    fold("হাজার"): 1000,
    fold("থাউজেন্ড"): 1000,
    "lakh": 100_000,
    "lac": 100_000,
    "lakhs": 100_000,
    "lak": 100_000,
    fold("লাখ"): 100_000,
    fold("লক্ষ"): 100_000,
    "koti": 10_000_000,
    "crore": 10_000_000,
    fold("কোটি"): 10_000_000,
}

# Words that stand for a value that is then multiplied: "dedh hajar" is 1500.
FRACTIONS: dict[str, float] = {
    "dedh": 1.5,
    "der": 1.5,
    "deer": 1.5,
    fold("দেড়"): 1.5,
    "arai": 2.5,
    "adai": 2.5,
    "araai": 2.5,
    fold("আড়াই"): 2.5,
}

# Words that modify the next number: "sare tin hajar" is 3500.
MODIFIERS: dict[str, float] = {
    "sare": 0.5,
    "share": 0.5,
    "saare": 0.5,
    "shaare": 0.5,
    fold("সাড়ে"): 0.5,
    "poune": -0.25,
    "pone": -0.25,
    fold("পৌনে"): -0.25,
}

REPEATERS: dict[str, int] = {
    "double": 2,
    "dabol": 2,
    "dobol": 2,
    fold("ডাবল"): 2,
    "triple": 3,
    "tripol": 3,
    fold("ট্রিপল"): 3,
}

_GLUED_HUNDRED = ("shoo", "sho", fold("শো"), fold("শ"))
_CLASSIFIERS = ("ta", "ti", "to", "tay", fold("টা"), fold("টি"), fold("টো"))


@dataclass(frozen=True, slots=True)
class Item:
    kind: str  # num, mult, frac, mod, rep
    value: float
    digits: str | None  # how this token reads digit by digit


def _int_digits(n: int) -> str:
    return str(n)


def classify(token: str) -> list[Item] | None:
    """Return the number items a token stands for, or None if it is not a number token."""
    t = token
    if t[:1].isdigit():
        raw = t.replace(",", "")
        if raw.count(".") == 1:
            try:
                return [Item("num", float(raw), None)]
            except ValueError:
                return None
        if raw.isdigit():
            return [Item("num", float(int(raw)), raw)]
        return None
    if t in WORD_VALUES:
        v = WORD_VALUES[t]
        return [Item("num", float(v), _int_digits(v))]
    if t in MULTIPLIERS:
        return [Item("mult", float(MULTIPLIERS[t]), None)]
    if t in FRACTIONS:
        return [Item("frac", FRACTIONS[t], None)]
    if t in MODIFIERS:
        return [Item("mod", MODIFIERS[t], None)]
    if t in REPEATERS:
        return [Item("rep", float(REPEATERS[t]), None)]
    for suffix in _GLUED_HUNDRED:
        if t.endswith(suffix) and len(t) > len(suffix):
            head = t[: -len(suffix)]
            if head in WORD_VALUES and 0 < WORD_VALUES[head] < 100:
                return [Item("num", float(WORD_VALUES[head]), None), Item("mult", 100.0, None)]
    for suffix in _CLASSIFIERS:
        if t.endswith(suffix) and len(t) > len(suffix):
            head = t[: -len(suffix)]
            if head in WORD_VALUES and head not in ("du",):
                v = WORD_VALUES[head]
                return [Item("num", float(v), None)]
    return None


def cardinal(items: list[Item]) -> float | None:
    """Evaluate items as a cardinal number, or None if they do not form one."""
    if not items:
        return None
    total = 0.0
    cur: float | None = None
    last: str | None = None  # kind of the previous item
    last_mult = 0.0
    pending_mod = 0.0
    for it in items:
        if it.kind == "rep":
            return None
        if it.kind == "mod":
            if pending_mod:
                return None
            pending_mod = it.value
            last = "mod"
            continue
        if it.kind in ("num", "frac"):
            v = it.value + pending_mod
            pending_mod = 0.0
            if cur is None:
                cur = v
            elif last == "mult" and v < last_mult:
                cur += v
            elif last == "num" and cur in (20, 30, 40, 50, 60, 70, 80, 90) and v < 10:
                cur += v  # English "twenty five"
            else:
                return None
            last = "num"
            continue
        # multiplier
        m = it.value
        if m >= 1000:
            if total and total < m * (cur or 1):
                # "dui hajar ek lakh" is not a number a caller says
                return None
            total += (cur if cur is not None else 1.0) * m
            cur = None
            last_mult = m
        else:
            if last == "mult" and cur is not None and last_mult == 100:
                return None
            cur = (cur if cur is not None else 1.0) * m
            last_mult = m
        last = "mult"
    if pending_mod:
        return None
    result = total + (cur or 0.0)
    return result


_TENS_WORD_DIGITS = {"20", "30", "40", "50", "60", "70", "80", "90"}


def digit_string(items: list[Item]) -> str | None:
    """Read items digit by digit, applying "double" and "triple"."""
    out: list[str] = []
    repeat = 1
    merged: list[Item] = []
    for it in items:
        # "twenty three" read in pairs is 23, not 203.
        prev = merged[-1] if merged else None
        if (
            prev is not None
            and prev.kind == "num"
            and prev.digits in _TENS_WORD_DIGITS
            and it.kind == "num"
            and it.digits is not None
            and len(it.digits) == 1
            and it.digits != "0"
        ):
            merged[-1] = Item("num", prev.value + it.value, str(int(prev.value + it.value)))
            continue
        merged.append(it)
    for it in merged:
        if it.kind == "rep":
            repeat = int(it.value)
            continue
        if it.kind != "num" or it.digits is None:
            return None
        if repeat > 1:
            if len(it.digits) != 1:
                return None
            out.append(it.digits * repeat)
            repeat = 1
        else:
            out.append(it.digits)
    if repeat > 1:
        return None
    return "".join(out) or None


@dataclass(frozen=True, slots=True)
class NumberRun:
    start: int  # token index, inclusive
    end: int  # token index, exclusive
    items: tuple[Item, ...]
    item_tokens: tuple[int, ...]  # token index of each item

    @property
    def value(self) -> float | None:
        return cardinal(list(self.items))

    @property
    def digits(self) -> str | None:
        return digit_string(list(self.items))

    def sub(self, first_item: int, last_item: int) -> NumberRun:
        items = self.items[first_item:last_item]
        toks = self.item_tokens[first_item:last_item]
        return NumberRun(toks[0], toks[-1] + 1, items, toks)


def find_runs(tokens: list[str]) -> list[NumberRun]:
    """Maximal runs of consecutive number tokens."""
    runs: list[NumberRun] = []
    items: list[Item] = []
    owners: list[int] = []
    start = -1
    for i, tok in enumerate(tokens):
        got = classify(tok)
        # "k" is a multiplier only right after a number: "1.5k"
        if got and tok == "k" and not items:
            got = None
        if got:
            if start < 0:
                start = i
            items.extend(got)
            owners.extend([i] * len(got))
        elif start >= 0:
            runs.append(NumberRun(start, i, tuple(items), tuple(owners)))
            items, owners, start = [], [], -1
    if start >= 0:
        runs.append(NumberRun(start, len(tokens), tuple(items), tuple(owners)))
    return runs


def parse_amount(text_tokens: list[str]) -> float | None:
    """Cardinal value of a whole token list, used by tests and simple callers."""
    runs = find_runs(text_tokens)
    if len(runs) != 1:
        return None
    return runs[0].value


def best_cardinal_suffix(run: NumberRun) -> tuple[float, NumberRun] | None:
    """Longest suffix of the run that is a valid cardinal (the part right before "taka")."""
    for first in range(len(run.items)):
        sub = run.sub(first, len(run.items))
        v = sub.value
        if v is not None:
            return v, sub
    return None


def best_cardinal_prefix(run: NumberRun) -> tuple[float, NumberRun] | None:
    """Longest prefix of the run that is a valid cardinal (the part right after "taka")."""
    for last in range(len(run.items), 0, -1):
        sub = run.sub(0, last)
        v = sub.value
        if v is not None:
            return v, sub
    return None
