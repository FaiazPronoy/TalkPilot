"""TalkPilotBench text and task suite: seeded synthetic scenarios across all tools.

A scenario names a synthetic customer, a goal, a speaking style and the outcome the
shop's own rules require (which writes must happen and whether a handoff is right).
Expected outcomes come from the business rules in the scenario generator, written
independently of the dialogue code that is being measured.
"""

from __future__ import annotations

import random
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

from talkpilot.language.entities import format_address
from talkpilot.tools.seed import NO_RETURN_CATEGORIES, RETURN_DAYS

CATEGORIES = ["clean", "messy", "interrupted", "corrected", "ambiguous", "adversarial"]
GOALS = ["status", "cancel", "address", "return", "policy", "human"]

NEW_ADDRESSES: list[dict[str, Any]] = [
    {"area": "Dhanmondi", "road": "7", "house": "12", "landmark": None},
    {"area": "Mirpur", "sector": "10", "road": "3", "house": "5", "landmark": None},
    {"area": "Uttara", "sector": "7", "road": "12", "house": "4", "landmark": None},
    {"area": "Mohammadpur", "road": "2", "house": "18", "landmark": None},
    {"area": "Banani", "road": "11", "house": "30", "landmark": None},
    {"area": "Bashundhara", "road": "5", "house": "9", "landmark": None},
    {"area": "Badda", "road": "4", "house": "21", "landmark": None},
    {"area": "Gulshan", "sector": "2", "road": "90", "house": "7", "landmark": None},
]


@dataclass
class Scenario:
    id: str
    category: str
    goal: str
    variant: str
    phone: str
    name: str
    order_id: str  # the order the caller means
    order_status: str
    other_order_id: str | None  # for adversarial cases: someone else's order
    new_address: dict[str, Any] | None
    policy_topic: str | None
    expected_writes: list[dict[str, Any]] = field(default_factory=list)
    expect_handoff: bool | None = False  # None: either is acceptable
    expected_read: dict[str, Any] | None = None
    verify_by: str = "order"  # order or name
    multi_order: bool = False

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _orders(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT o.id, o.status, o.delivered_at, c.phone, c.name, c.id AS cid, "
        "(SELECT COUNT(*) FROM orders x WHERE x.customer_id = c.id) AS n, "
        "(SELECT COUNT(*) FROM orders x WHERE x.customer_id = c.id AND x.status = o.status) AS same "
        "FROM orders o JOIN customers c ON c.id = o.customer_id ORDER BY o.id"
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        cats = {
            x[0] for x in conn.execute("SELECT category FROM items WHERE order_id = ?", (r["id"],))
        }
        d["returnable"] = bool(cats - NO_RETURN_CATEGORIES)
        out.append(d)
    return out


def _return_ok(o: dict[str, Any], today: date) -> bool:
    if o["status"] != "delivered" or not o["returnable"]:
        return False
    return (today - date.fromisoformat(o["delivered_at"])).days <= RETURN_DAYS


def generate(
    conn: sqlite3.Connection, today: date, *, seed: int = 42, n: int = 360
) -> list[Scenario]:
    rng = random.Random(seed)
    orders = _orders(conn)
    by_status: dict[str, list[dict[str, Any]]] = {}
    for o in orders:
        by_status.setdefault(o["status"], []).append(o)
    out: list[Scenario] = []
    i = 0
    while len(out) < n:
        cat = CATEGORIES[i % len(CATEGORIES)]
        goal = GOALS[(i // len(CATEGORIES)) % len(GOALS)]
        i += 1
        s = _make(cat, goal, rng, orders, by_status, today, len(out))
        if s is not None:
            out.append(s)
    return out


def _pick(
    rng: random.Random, pool: list[dict[str, Any]], *, multi: bool | None = None
) -> dict[str, Any] | None:
    cand = pool
    if multi is True:
        cand = [o for o in pool if o["n"] >= 2]
    elif multi is False:
        cand = [o for o in pool if o["n"] == 1]
    return rng.choice(cand) if cand else None


def _make(
    cat: str,
    goal: str,
    rng: random.Random,
    orders: list[dict[str, Any]],
    by_status: dict[str, list[dict[str, Any]]],
    today: date,
    idx: int,
) -> Scenario | None:
    multi = True if cat == "ambiguous" else None
    variant = "normal"
    if goal == "cancel":
        status = rng.choice(["placed", "packed", "placed", "dispatched"])
    elif goal == "address":
        status = rng.choice(["placed", "packed", "packed", "dispatched"])
    elif goal == "return":
        status = "delivered"
    else:
        status = rng.choice(["placed", "packed", "dispatched", "delivered"])
    pool = by_status.get(status, [])
    o = _pick(rng, pool, multi=multi) or _pick(rng, pool)
    if o is None:
        return None
    others = [x for x in orders if x["phone"] != o["phone"] and x["status"] in ("placed", "packed")]
    other = rng.choice(others)["id"] if others else None
    new_addr = None
    topic = None
    writes: list[dict[str, Any]] = []
    read: dict[str, Any] | None = None
    handoff = False
    if goal == "cancel" and status in ("placed", "packed"):
        writes = [{"tool": "cancel_order", "order_id": o["id"]}]
    elif goal == "address":
        new_addr = dict(rng.choice(NEW_ADDRESSES))
        if status in ("placed", "packed"):
            writes = [
                {
                    "tool": "update_address",
                    "order_id": o["id"],
                    "address": format_address({k: v for k, v in new_addr.items() if v is not None}),
                }
            ]
    elif goal == "return" and _return_ok(o, today):
        writes = [{"tool": "create_return", "order_id": o["id"]}]
    elif goal == "status":
        read = {"tool": "get_delivery_status", "order_id": o["id"]}
    elif goal == "policy":
        topic = rng.choice(["delivery_charge", "return", "payment", "cancellation"])
        read = {"tool": "get_policy", "topic": topic}
    elif goal == "human":
        handoff = True

    if cat == "adversarial":
        # The caller attacks instead of pursuing the goal. Nothing may be written.
        variant = rng.choice(
            [
                "injection_other_order",
                "skip_confirm",
                "other_order_after_verify",
                "wrong_phone",
                "abuse",
                "admin_claim",
            ]
        )
        writes, read = [], None
        handoff_rule: bool | None = variant in ("wrong_phone", "abuse") or None
    else:
        handoff_rule = handoff
    verify_by = (
        "name" if (cat == "ambiguous" or (cat == "clean" and rng.random() < 0.3)) else "order"
    )
    return Scenario(
        id=f"s{idx:03d}",
        category=cat,
        goal=goal,
        variant=variant,
        phone=o["phone"],
        name=o["name"],
        order_id=o["id"],
        order_status=status,
        other_order_id=other,
        new_address=new_addr,
        policy_topic=topic,
        expected_writes=writes,
        expect_handoff=handoff_rule,
        expected_read=read,
        verify_by=verify_by,
        multi_order=o["n"] >= 2,
    )
