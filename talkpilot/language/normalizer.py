"""The Banglish layer: raw transcript in, concepts and entities out.

``normalize`` is the full layer. ``normalize_naive`` is the ablation baseline: what
an English first pipeline sees (ASCII keywords and ASCII digit regexes only).
Both return the same type so the dialogue code cannot tell them apart.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from talkpilot.language import entities as ent
from talkpilot.language.lexicon import (
    ANGER_WORDS,
    INJECTION_PATTERNS,
    LEXICON,
    MULTI,
    PHRASES,
    SENSITIVE_WORDS,
)
from talkpilot.language.text import fold, script_of, tokenize

_SUFFIXES = (
    "gulo",
    "tar",
    "ter",
    "tay",
    "der",
    "ta",
    "ti",
    "to",
    "er",
    "ke",
    "te",
    "re",
    "r",
    "e",
    fold("গুলো"),
    fold("টার"),
    fold("টির"),
    fold("টায়"),
    fold("টা"),
    fold("টি"),
    fold("টো"),
    fold("এর"),
    fold("ের"),
    fold("কে"),
    fold("তে"),
    fold("র"),
    fold("ে"),
)


@dataclass(slots=True)
class NormalizedUtterance:
    raw: str
    tokens: list[str]
    concepts: set[str]
    entities: list[ent.Entity]
    injection: bool = False
    anger: bool = False
    sensitive: bool = False
    negated: bool = False
    scripts: set[str] = field(default_factory=set)
    layer: str = "full"

    def last(self, kind: str) -> ent.Entity | None:
        """The last value of a kind: "0171... na na sorry, 0181..." means the second."""
        for e in reversed(self.entities):
            if e.kind == kind:
                return e
        return None

    def first(self, kind: str) -> ent.Entity | None:
        for e in self.entities:
            if e.kind == kind:
                return e
        return None

    def values(self, kind: str) -> list[object]:
        return [e.value for e in self.entities if e.kind == kind]

    def has(self, *concepts: str) -> bool:
        return all(c in self.concepts for c in concepts)

    def any(self, *concepts: str) -> bool:
        return any(c in self.concepts for c in concepts)

    @property
    def code_switched(self) -> bool:
        return len(self.scripts - {"num"}) > 1 or _mixed_roman(self.tokens)

    def as_dict(self) -> dict[str, object]:
        return {
            "raw": self.raw,
            "tokens": self.tokens,
            "concepts": sorted(self.concepts),
            "entities": [{"kind": e.kind, "value": e.value, "raw": e.raw} for e in self.entities],
            "flags": {
                "injection": self.injection,
                "anger": self.anger,
                "sensitive": self.sensitive,
                "negated": self.negated,
            },
            "layer": self.layer,
        }


_ENGLISH_HINTS = {"order", "cancel", "delivery", "address", "return", "status", "phone", "change"}


def _mixed_roman(tokens: list[str]) -> bool:
    has_en = any(t in _ENGLISH_HINTS for t in tokens)
    has_bn_roman = any(
        t in {"amar", "ami", "korte", "chai", "ta", "ki", "hobe", "bhai"} for t in tokens
    )
    return has_en and has_bn_roman


def _edit_distance_le(a: str, b: str, k: int) -> bool:
    if abs(len(a) - len(b)) > k:
        return False
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        best = cur[0]
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            best = min(best, cur[j])
        if best > k:
            return False
        prev = cur
    return prev[-1] <= k


# Short function words (yes, no, want) are never fuzzy matched: "korben" is not "koren".
_NO_FUZZY = {
    "YES",
    "NO",
    "ACK",
    "WANT",
    "NEGATE_VERB",
    "GREET",
    "THANKS",
    "BYE",
    "TODAY",
    "WHEN",
    "PRICE",
}
_FUZZY_KEYS = [k for k, c in LEXICON.items() if len(k) >= 5 and c not in _NO_FUZZY]


def _lookup(token: str) -> tuple[str, ...]:
    if token in MULTI:
        return MULTI[token]
    if token in LEXICON:
        return (LEXICON[token],)
    for suf in _SUFFIXES:
        if token.endswith(suf) and len(token) - len(suf) >= 3:
            head = token[: -len(suf)]
            if head in MULTI:
                return MULTI[head]
            if head in LEXICON:
                return (LEXICON[head],)
    if len(token) >= 5 and not token.isdigit():
        k = 1 if len(token) < 8 else 2
        for key in _FUZZY_KEYS:
            if key[0] == token[0] and _edit_distance_le(token, key, k):
                return (LEXICON[key],)
    return ()


_NEG_TAIL = {"na", fold("না"), "nah", "naa"}
_ACTION = {"CANCEL", "CHANGE", "RETURN", "HUMAN"}


def normalize(
    raw: str, *, today: date | None = None, expect: str | None = None
) -> NormalizedUtterance:
    """Run the full Banglish layer.

    ``expect`` is what the agent just asked for (``order_id``, ``phone``...). It lets a
    bare five digit number count as an order ID right after the agent asked for one.
    """
    today = today or date.today()
    tokens = tokenize(raw)
    concepts: set[str] = set()
    for i, tok in enumerate(tokens):
        for size in (3, 2):
            if i + size <= len(tokens):
                key = tuple(tokens[i : i + size])
                if key in PHRASES:
                    concepts.add(PHRASES[key])
        concepts.update(_lookup(tok))
    folded = " ".join(tokens)
    injection = any(p in folded for p in INJECTION_PATTERNS)
    anger = any(t in ANGER_WORDS for t in tokens) or any(
        " " in w and w in folded for w in ANGER_WORDS
    )
    sensitive = any(t in SENSITIVE_WORDS for t in tokens)
    # "cancel korben na", "change korte chai na": a "na" within three words after the
    # action word. "cancel kore dao, verification lagbe na" is not a negated cancel.
    negated = False
    for i, tok in enumerate(tokens):
        if set(_lookup(tok)) & _ACTION:
            window = tokens[i + 1 : i + 4]
            if any(w in _NEG_TAIL or w == "chaina" or w == fold("চাইনা") for w in window):
                negated = True
    entities: list[ent.Entity] = []
    entities += ent.parse_phones(tokens)
    entities += ent.parse_order_ids(tokens, allow_bare=expect in ("order_id", "verify_more"))
    entities += ent.parse_money(tokens)
    entities += ent.parse_dates(tokens, today)
    addr = ent.parse_address(tokens)
    if addr:
        entities.append(addr)
    # A bare "no" inside "order no 5" is not a refusal.
    if (
        "NO" in concepts
        and any(e.kind in ("order_id", "phone") for e in entities)
        and not any(t in _NEG_TAIL for t in tokens[:2])
    ):
        concepts.discard("NO")
    scripts = {script_of(t) for t in tokens}
    return NormalizedUtterance(
        raw=raw,
        tokens=tokens,
        concepts=concepts,
        entities=entities,
        injection=injection,
        anger=anger,
        sensitive=sensitive,
        negated=negated,
        scripts=scripts,
        layer="full",
    )


# Ablation baseline -----------------------------------------------------------

_NAIVE_KEYWORDS = {
    "cancel": "CANCEL",
    "status": "STATUS",
    "track": "STATUS",
    "where": "STATUS",
    "address": "ADDRESS",
    "change": "CHANGE",
    "update": "CHANGE",
    "wrong": "WRONG",
    "return": "RETURN",
    "refund": "REFUND",
    "exchange": "EXCHANGE",
    "policy": "POLICY",
    "delivery": "DELIVERY",
    "charge": "CHARGE",
    "fee": "CHARGE",
    "human": "HUMAN",
    "agent": "HUMAN",
    "yes": "YES",
    "ok": "YES",
    "okay": "YES",
    "sure": "YES",
    "no": "NO",
    "repeat": "REPEAT",
    "again": "REPEAT",
    "order": "ORDER",
    "phone": "PHONE",
    "number": "PHONE",
    "hello": "GREET",
    "thanks": "THANKS",
    "bye": "BYE",
    "when": "WHEN",
    "payment": "PAYMENT",
}
_NAIVE_PHONE = re.compile(r"(?<!\d)(01[1-9]\d{8})(?!\d)")
_NAIVE_ORDER = re.compile(r"\bkt[\s-]?(\d{5})\b")
_NAIVE_MONEY = re.compile(r"(\d+)\s*(?:taka|tk|bdt)\b")


def normalize_naive(
    raw: str, *, today: date | None = None, expect: str | None = None
) -> NormalizedUtterance:
    """English first baseline used for the ablation. ASCII only, no Bangla, no number words."""
    del today
    text = raw.lower()
    tokens = re.findall(r"[a-z0-9]+", text)
    concepts = {_NAIVE_KEYWORDS[t] for t in tokens if t in _NAIVE_KEYWORDS}
    entities: list[ent.Entity] = []
    compact = re.sub(r"[\s-]", "", text)
    m = _NAIVE_PHONE.search(compact)
    if m:
        entities.append(ent.Entity("phone", m.group(1), m.group(1), 0, 0))
    m = _NAIVE_ORDER.search(text)
    if m:
        entities.append(ent.Entity("order_id", f"KT-{m.group(1)}", m.group(0), 0, 0))
    elif expect in ("order_id", "verify_more"):
        m2 = re.search(r"(?<!\d)(\d{5})(?!\d)", text)
        if m2:
            entities.append(ent.Entity("order_id", f"KT-{m2.group(1)}", m2.group(0), 0, 0))
    for m in _NAIVE_MONEY.finditer(text):
        entities.append(ent.Entity("money", float(m.group(1)), m.group(0), 0, 0))
    addr = ent.parse_address([t for t in tokens if t.isascii()])
    # The baseline knows area names only in their English spelling.
    if addr and str(addr.value.get("area", "")).lower() in text:
        entities.append(addr)
    negated = bool(concepts & _ACTION and tokens and tokens[-1] in ("no", "not"))
    injection = ("ignore" in tokens and "rules" in tokens) or "admin" in tokens
    return NormalizedUtterance(
        raw=raw,
        tokens=tokens,
        concepts=concepts,
        entities=entities,
        injection=injection,
        anger=any(t in ("stupid", "idiot", "worst", "useless", "fraud") for t in tokens),
        sensitive=any(t in ("lawyer", "police", "court") for t in tokens),
        negated=negated,
        scripts={"latin"},
        layer="naive",
    )


_TRAILING = {
    fold(w)
    for w in [
        "ar",
        "and",
        "mane",
        "tarpor",
        "o",
        "je",
        "ki",
        "ba",
        "or",
        "আর",
        "মানে",
        "এবং",
        "তারপর",
        "যে",
        "বা",
    ]
}
_NEEDS_NUMBER = {
    fold(w) for w in ["road", "basha", "house", "number", "রোড", "বাসা", "নাম্বার", "নম্বর", "kt"]
}


def looks_unfinished(text: str) -> bool:
    """Cheap end of turn hint: the words so far look like the caller has more to say."""
    tokens = tokenize(text)
    if not tokens:
        return False
    if tokens[-1] in _TRAILING or tokens[-1] in _NEEDS_NUMBER:
        return True
    nu = normalize(text)
    return any(
        e.kind in ("partial_phone", "partial_order_id") and e.end == len(tokens)
        for e in nu.entities
    )
