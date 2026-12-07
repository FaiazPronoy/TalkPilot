"""Synthetic shop data. Every name, phone and order here is generated.

Phone numbers use the 011 prefix, which belonged to Citycell and has had no
subscribers since 2016, so a generated number cannot reach a real person.
"""

from __future__ import annotations

import json
import random
import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

from talkpilot.language.entities import format_address
from talkpilot.language.gazetteer import AREAS, OUTSIDE_DHAKA_CITY

SHOP_NAME = "Nodi Fashion"
SHOP_NAME_BN = "নদী ফ্যাশন"

FIRST = [
    ("Rahim", "রহিম"),
    ("Karim", "করিম"),
    ("Nusrat", "নুসরাত"),
    ("Farhana", "ফারহানা"),
    ("Tanvir", "তানভীর"),
    ("Sabbir", "সাব্বির"),
    ("Mitu", "মিতু"),
    ("Shila", "শিলা"),
    ("Arif", "আরিফ"),
    ("Rumana", "রুমানা"),
    ("Imran", "ইমরান"),
    ("Sumaiya", "সুমাইয়া"),
    ("Joy", "জয়"),
    ("Priya", "প্রিয়া"),
    ("Rakib", "রাকিব"),
    ("Tania", "তানিয়া"),
    ("Hasan", "হাসান"),
    ("Mim", "মিম"),
    ("Shuvo", "শুভ"),
    ("Lamia", "লামিয়া"),
    ("Naim", "নাঈম"),
    ("Jannat", "জান্নাত"),
    ("Biplob", "বিপ্লব"),
    ("Ritu", "ঋতু"),
]
LAST = [
    ("Ahmed", "আহমেদ"),
    ("Hossain", "হোসেন"),
    ("Islam", "ইসলাম"),
    ("Rahman", "রহমান"),
    ("Akter", "আক্তার"),
    ("Khan", "খান"),
    ("Chowdhury", "চৌধুরী"),
    ("Das", "দাস"),
    ("Sarker", "সরকার"),
    ("Mia", "মিয়া"),
    ("Begum", "বেগম"),
    ("Roy", "রায়"),
]
PRODUCTS = [
    ("SAR-01", "Jamdani saree", "জামদানি শাড়ি", "saree", 4200),
    ("SAR-02", "Cotton saree", "সুতি শাড়ি", "saree", 1450),
    ("PAN-01", "Eid panjabi", "ঈদ পাঞ্জাবি", "panjabi", 1850),
    ("PAN-02", "Cotton panjabi", "সুতি পাঞ্জাবি", "panjabi", 1250),
    ("TPC-01", "Three piece", "থ্রি পিস", "three_piece", 2350),
    ("KUR-01", "Kurti", "কুর্তি", "kurti", 890),
    ("SHI-01", "Formal shirt", "ফরমাল শার্ট", "shirt", 1100),
    ("TSH-01", "T-shirt", "টি শার্ট", "tshirt", 450),
    ("JEA-01", "Denim jeans", "ডেনিম জিন্স", "jeans", 1350),
    ("HIJ-01", "Hijab", "হিজাব", "hijab", 390),
    ("ORN-01", "Orna", "ওড়না", "orna", 550),
    ("KID-01", "Kids frock", "বাচ্চাদের ফ্রক", "kids", 750),
    ("INR-01", "Innerwear set", "ইনারওয়্যার সেট", "innerwear", 650),
    ("COS-01", "Lipstick", "লিপস্টিক", "cosmetics", 480),
]
NO_RETURN_CATEGORIES = {"innerwear", "cosmetics"}
COURIERS = ["Pathao", "Steadfast", "RedX"]

DELIVERY_INSIDE = 70
DELIVERY_OUTSIDE = 130
FREE_DELIVERY_OVER = 3000
RETURN_DAYS = 7

POLICIES: dict[str, tuple[str, dict[str, object]]] = {
    "delivery_charge": (
        "ঢাকা সিটির ভেতরে ডেলিভারি চার্জ সত্তর টাকা, সিটির বাইরে একশো ত্রিশ টাকা। "
        "তিন হাজার টাকার বেশি অর্ডারে ডেলিভারি ফ্রি।",
        {"inside": DELIVERY_INSIDE, "outside": DELIVERY_OUTSIDE, "free_over": FREE_DELIVERY_OVER},
    ),
    "delivery_time": (
        "ঢাকার ভেতরে সাধারণত এক থেকে দুই দিন, ঢাকার বাইরে তিন থেকে পাঁচ দিন লাগে।",
        {"inside_days": [1, 2], "outside_days": [3, 5]},
    ),
    "return": (
        "ডেলিভারির সাত দিনের মধ্যে রিটার্ন করা যায়। ইনারওয়্যার আর কসমেটিক্স রিটার্ন হয় না। "
        "প্রোডাক্ট ট্যাগসহ অব্যবহৃত থাকতে হবে।",
        {"days": RETURN_DAYS, "no_return": sorted(NO_RETURN_CATEGORIES)},
    ),
    "cancellation": (
        "ডিসপ্যাচ হওয়ার আগে অর্ডার ক্যানসেল করা যায়। ডিসপ্যাচ হয়ে গেলে ক্যানসেল হয় না, "
        "তখন ডেলিভারির পর রিটার্ন করতে পারেন।",
        {"allowed_status": ["placed", "packed"]},
    ),
    "payment": (
        "ক্যাশ অন ডেলিভারি আর বিকাশে পেমেন্ট নেওয়া হয়। বিকাশে দেওয়া টাকা রিটার্ন হলে "
        "সাত কর্মদিবসের মধ্যে ফেরত যায়।",
        {"methods": ["COD", "bKash"], "refund_days": 7},
    ),
    "exchange": (
        "সাইজ না মিললে ডেলিভারির সাত দিনের মধ্যে একবার এক্সচেঞ্জ করা যায়।",
        {"days": RETURN_DAYS},
    ),
}


@dataclass(frozen=True)
class SeedInfo:
    seed: int
    today: str
    customers: int
    orders: int


def _phone(rng: random.Random, used: set[str]) -> str:
    while True:
        p = "011" + "".join(str(rng.randint(0, 9)) for _ in range(8))
        if p not in used:
            used.add(p)
            return p


def _address(rng: random.Random, area: str) -> dict[str, object]:
    addr: dict[str, object] = {"area": area}
    if area in ("Mirpur",):
        addr["sector"] = str(rng.choice([1, 2, 6, 10, 11, 12]))
    if area == "Uttara":
        addr["sector"] = str(rng.randint(1, 14))
    addr["road"] = str(rng.randint(1, 27))
    addr["house"] = str(rng.randint(1, 120))
    addr["outside_city"] = area in OUTSIDE_DHAKA_CITY
    return addr


def seed(conn: sqlite3.Connection, *, seed: int = 42, today: date, customers: int = 60) -> SeedInfo:
    rng = random.Random(seed)
    used_phones: set[str] = set()
    used_orders: set[str] = set()
    areas = list(AREAS)
    for topic, (text, data) in POLICIES.items():
        conn.execute(
            "INSERT OR REPLACE INTO policies VALUES (?,?,?)", (topic, text, json.dumps(data))
        )
    n_orders = 0
    statuses = ["placed", "packed", "dispatched", "delivered", "delivered", "cancelled", "returned"]
    weights = [3, 2, 3, 5, 3, 1, 1]
    for c in range(1, customers + 1):
        fn, fn_bn = rng.choice(FIRST)
        ln, ln_bn = rng.choice(LAST)
        cid = f"C{c:03d}"
        home = rng.choice(areas)
        phone = _phone(rng, used_phones)
        conn.execute(
            "INSERT INTO customers VALUES (?,?,?,?,?)",
            (cid, f"{fn} {ln}", f"{fn_bn} {ln_bn}", phone, home),
        )
        k = rng.choices([1, 2, 3], weights=[5, 3, 1])[0]
        for _ in range(k):
            while True:
                oid = f"KT-{rng.randint(10000, 99999)}"
                if oid not in used_orders:
                    used_orders.add(oid)
                    break
            status = rng.choices(statuses, weights=weights)[0]
            age = {
                "placed": rng.randint(0, 1),
                "packed": rng.randint(1, 2),
                "dispatched": rng.randint(2, 3),
                "delivered": rng.randint(3, 16),
                "cancelled": rng.randint(2, 10),
                "returned": rng.randint(9, 20),
            }[status]
            placed = today - timedelta(days=age)
            addr = _address(rng, home)
            outside = bool(addr["outside_city"])
            lines = rng.sample(PRODUCTS, rng.choices([1, 2, 3], weights=[5, 3, 1])[0])
            subtotal = 0
            items = []
            for sku, name, name_bn, cat, price in lines:
                qty = rng.choices([1, 2], weights=[4, 1])[0]
                subtotal += qty * price
                items.append((oid, sku, name, name_bn, cat, qty, price))
            charge = (
                0
                if subtotal > FREE_DELIVERY_OVER
                else (DELIVERY_OUTSIDE if outside else DELIVERY_INSIDE)
            )
            dispatched = delivered = None
            eta = placed + timedelta(days=(4 if outside else 2))
            if status in ("dispatched", "delivered", "returned"):
                dispatched = placed + timedelta(days=1)
            if status in ("delivered", "returned"):
                delivered = placed + timedelta(days=2 + (2 if outside else 0))
                delivered = min(delivered, today)
            if status == "dispatched":
                eta = max(eta, today)
            conn.execute(
                "INSERT INTO orders (id, customer_id, status, placed_at, dispatched_at, "
                "delivered_at, eta, address, address_json, area, subtotal, delivery_charge, total, "
                "payment, courier) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    oid,
                    cid,
                    status,
                    placed.isoformat(),
                    dispatched.isoformat() if dispatched else None,
                    delivered.isoformat() if delivered else None,
                    eta.isoformat(),
                    format_address(addr),
                    json.dumps(addr),
                    home,
                    subtotal,
                    charge,
                    subtotal + charge,
                    rng.choice(["COD", "COD", "bKash"]),
                    rng.choice(COURIERS),
                ),
            )
            conn.executemany("INSERT INTO items VALUES (?,?,?,?,?,?,?)", items)
            n_orders += 1
    return SeedInfo(seed=seed, today=today.isoformat(), customers=customers, orders=n_orders)
