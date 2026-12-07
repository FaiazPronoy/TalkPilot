from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from talkpilot.sim import demo_shop, pick
from talkpilot.tools.shop import Shop

TODAY = date(2026, 12, 8)


@pytest.fixture
def shop() -> Shop:
    return demo_shop(TODAY)


def customer(shop: Shop, status: str, single: bool = True) -> dict[str, Any]:
    return pick(shop, status, single=single)


def other_customer_order(shop: Shop, phone: str) -> str:
    row = shop.conn.execute(
        "SELECT o.id FROM orders o JOIN customers c ON c.id = o.customer_id "
        "WHERE c.phone != ? AND o.status = 'placed' LIMIT 1",
        (phone,),
    ).fetchone()
    return str(row["id"])
