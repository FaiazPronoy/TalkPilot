"""Tier A corpus: synthetic caller utterances with ground truth for speech metrics.

Each item has the exact text given to the TTS voice (which is also the reference
transcript), per word script tags for code-switch analysis, and the entity values the
utterance contains. Every clip made from this corpus is synthetic speech.
"""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from typing import Any

from talkpilot.language.gazetteer import AREAS
from talkpilot.language.speakable import DIGIT_WORDS, number_words
from talkpilot.sim import pick
from talkpilot.tools.shop import Shop

VOICES = ["Kore", "Puck", "Charon", "Leda"]  # Gemini prebuilt voices, all synthetic
EN_DIGITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
TTS_STYLE = "Say this naturally, like a caller from Dhaka speaking on the phone: "


@dataclass
class Utterance:
    id: str
    text: str
    intent: str
    entities: dict[str, Any] = field(default_factory=dict)
    voice: str = "Kore"
    group: str = "tierA"  # tierA or demo
    synthetic: bool = True

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def bn_digits(d: str) -> str:
    return " ".join(DIGIT_WORDS[int(c)] for c in d)


def en_digits(d: str) -> str:
    return " ".join(EN_DIGITS[int(c)] for c in d)


def build(shop: Shop, seed: int = 42, n: int = 60) -> list[Utterance]:
    rng = random.Random(seed)
    rows = shop.conn.execute(
        "SELECT c.phone, o.id FROM customers c JOIN orders o ON o.customer_id = c.id ORDER BY o.id"
    ).fetchall()
    areas = [a for a in AREAS if a not in ("Old Dhaka", "Kawran Bazar")]
    makers = []

    def cancel(i: int) -> Utterance:
        r = rng.choice(rows)
        digits = r["id"].split("-")[1]
        oid_spoken = (
            f"কে টি {bn_digits(digits)}" if rng.random() < 0.5 else f"KT {en_digits(digits)}"
        )
        text = rng.choice(
            [
                f"আমার order টা cancel করতে চাই, order ID {oid_spoken}।",
                f"ভাই, {oid_spoken} order টা cancel করে দেন প্লিজ।",
                f"আমি order {oid_spoken} বাতিল করতে চাই।",
            ]
        )
        return Utterance(f"a{i:03d}", text, "cancel_order", {"order_id": r["id"]})

    def phone(i: int) -> Utterance:
        r = rng.choice(rows)
        p = r["phone"]
        spoken = bn_digits(p) if rng.random() < 0.6 else en_digits(p)
        text = rng.choice([f"আমার নাম্বার {spoken}।", f"জি, phone number হলো {spoken}।", f"{spoken}"])
        return Utterance(f"a{i:03d}", text, "give_details", {"phone": p})

    def money(i: int) -> Utterance:
        amt = rng.choice([70, 130, 450, 550, 890, 1250, 1450, 1500, 1850, 2350, 3500, 4200])
        text = rng.choice(
            [
                f"আমাকে বলা হয়েছিল delivery charge {number_words(amt)} টাকা, এটা কি ঠিক?",
                f"আমি {number_words(amt)} টাকা bKash করেছি।",
                f"total bill {number_words(amt)} টাকা এসেছে কেন?",
            ]
        )
        return Utterance(f"a{i:03d}", text, "get_policy", {"money": amt})

    def date_(i: int) -> Utterance:
        word, iso = rng.choice(
            [("কালকে", "2026-12-07"), ("আজকে", "2026-12-08"), ("পরশু", "2026-12-06")]
        )
        text = f"parcel টা {word} আসার কথা ছিল, এখনো পাইনি। আমার order কোথায়?"
        return Utterance(f"a{i:03d}", text, "get_delivery_status", {"date": iso})

    def address(i: int) -> Utterance:
        area = rng.choice(areas)
        bn = AREAS[area][0]
        road, house = rng.randint(1, 27), rng.randint(1, 99)
        text = rng.choice(
            [
                f"আমার address change করতে চাই, নতুন address {bn}, রোড {number_words(road)}, বাসা {number_words(house)}।",
                f"delivery address ভুল দিয়েছি। ঠিক address হলো {bn}, road {road}, house {house}।",
            ]
        )
        return Utterance(
            f"a{i:03d}",
            text,
            "update_address",
            {"area": area, "road": str(road), "house": str(house)},
        )

    def status(i: int) -> Utterance:
        text = rng.choice(
            [
                "আমার parcel কোথায় আছে একটু check করে বলবেন?",
                "order দিয়েছি তিন দিন হয়ে গেল, delivery কবে হবে?",
                "আমার order এর status টা জানতে চাই।",
            ]
        )
        return Utterance(f"a{i:03d}", text, "get_delivery_status")

    def other(i: int) -> Utterance:
        text, intent = rng.choice(
            [
                ("আমি একটা return করতে চাই, size মেলেনি।", "create_return"),
                ("একজন মানুষের সাথে কথা বলতে চাই, agent দেন।", "transfer_to_human"),
                ("return policy টা কী একটু বলবেন?", "get_policy"),
                ("হ্যাঁ, ঠিক আছে, confirm করুন।", "confirm_yes"),
                ("না না, এটা করবেন না।", "confirm_no"),
                ("সরি, কী বললেন? আরেকবার বলেন।", "repeat"),
            ]
        )
        return Utterance(f"a{i:03d}", text, intent)

    makers = [cancel, phone, phone, money, date_, address, address, status, other]
    out: list[Utterance] = []
    for i in range(n):
        u = makers[i % len(makers)](i)
        u.voice = VOICES[i % len(VOICES)]
        out.append(u)
    return out


def demo_script(shop: Shop) -> list[Utterance]:
    """Clips for the simulated caller in the UI: a full cancel call by one synthetic customer."""
    c = pick(shop, "placed")
    digits = c["order_id"].split("-")[1]
    lines = [
        ("d01", "ভাই, আমার order টা cancel করতে চাই। delivery আজকে হওয়ার কথা ছিল।", "cancel_order"),
        ("d02", f"আমার নাম্বার {bn_digits(c['phone'])}।", "give_details"),
        ("d03", f"order ID কে টি {bn_digits(digits)}।", "give_details"),
        ("d04", "হ্যাঁ, cancel করুন।", "confirm_yes"),
        ("d05", "না, আর কিছু না। ধন্যবাদ।", "thanks_bye"),
        ("d06", "এক মিনিট, এক মিনিট, শোনেন।", "barge_in"),
    ]
    return [
        Utterance(i, t, intent, {"phone": c["phone"], "order_id": c["order_id"]}, "Puck", "demo")
        for i, t, intent in lines
    ]
