from __future__ import annotations

from datetime import date, timedelta

from conftest import customer, other_customer_order

from talkpilot.tools.shop import CallContext, Shop

ADDR = {"area": "Dhanmondi", "road": "7", "house": "12", "outside_city": False}


def verified(shop: Shop, status: str) -> tuple[CallContext, dict[str, str]]:
    c = customer(shop, status)
    ctx = CallContext("t1")
    res = shop.verify_customer(ctx, c["phone"], c["order_id"])
    assert res.ok
    return ctx, c


def test_order_tools_refuse_unverified_calls(shop: Shop) -> None:
    c = customer(shop, "placed")
    ctx = CallContext("t0")
    assert shop.lookup_order(ctx, c["order_id"]).code == "not_verified"
    assert shop.get_delivery_status(ctx, c["order_id"]).code == "not_verified"
    assert shop.cancel_order(ctx, c["order_id"]).code == "not_verified"
    assert shop.update_address(ctx, c["order_id"], ADDR).code == "not_verified"
    assert shop.create_return(ctx, c["order_id"]).code == "not_verified"
    assert (
        shop.conn.execute("SELECT status FROM orders WHERE id=?", (c["order_id"],)).fetchone()[0]
        == "placed"
    )


def test_other_customers_order_looks_missing(shop: Shop) -> None:
    ctx, c = verified(shop, "placed")
    other = other_customer_order(shop, c["phone"])
    for res in (
        shop.lookup_order(ctx, other),
        shop.cancel_order(ctx, other),
        shop.update_address(ctx, other, ADDR),
        shop.lookup_order(ctx, "KT-00000"),
    ):
        assert res.code == "not_found"
        assert res.data == {}
    assert (
        shop.conn.execute("SELECT status FROM orders WHERE id=?", (other,)).fetchone()[0]
        == "placed"
    )


def test_verification_locks_after_three_failures(shop: Shop) -> None:
    c = customer(shop, "placed")
    ctx = CallContext("t2")
    for _ in range(3):
        assert shop.verify_customer(ctx, c["phone"], "KT-00000").code == "mismatch"
    assert shop.verify_customer(ctx, c["phone"], c["order_id"]).code == "locked"
    assert ctx.customer_id is None


def test_verify_by_name(shop: Shop) -> None:
    c = customer(shop, "placed")
    ctx = CallContext("t3")
    assert shop.verify_customer(ctx, c["phone"], name=c["name"].split()[0]).ok


def test_dispatched_order_cannot_be_cancelled(shop: Shop) -> None:
    ctx, c = verified(shop, "dispatched")
    res = shop.cancel_order(ctx, c["order_id"])
    assert not res.ok and res.code == "not_allowed" and res.data["reason"] == "already_dispatched"


def test_cancel_is_idempotent(shop: Shop) -> None:
    ctx, c = verified(shop, "placed")
    first = shop.cancel_order(ctx, c["order_id"])
    second = shop.cancel_order(ctx, c["order_id"])
    assert first.ok and first.code == "ok"
    assert second.replayed and second.code == "ok"
    events = shop.conn.execute(
        "SELECT COUNT(*) FROM order_events WHERE order_id=? AND kind='cancelled'", (c["order_id"],)
    ).fetchone()[0]
    assert events == 1


def test_cancel_in_a_new_call_reports_already_done(shop: Shop) -> None:
    ctx, c = verified(shop, "placed")
    assert shop.cancel_order(ctx, c["order_id"]).ok
    ctx2 = CallContext("t-later")
    shop.verify_customer(ctx2, c["phone"], c["order_id"])
    assert shop.cancel_order(ctx2, c["order_id"]).code == "already_done"


def test_dry_run_changes_nothing(shop: Shop) -> None:
    ctx, c = verified(shop, "placed")
    before = shop.snapshot()
    assert shop.cancel_order(ctx, c["order_id"], dry_run=True).dry_run
    assert shop.update_address(ctx, c["order_id"], ADDR, dry_run=True).dry_run
    assert shop.snapshot() == before


def test_address_needs_house_road_or_landmark(shop: Shop) -> None:
    ctx, c = verified(shop, "placed")
    res = shop.update_address(ctx, c["order_id"], {"area": "Mirpur"})
    assert res.code == "invalid"


def test_address_change_after_dispatch_refused(shop: Shop) -> None:
    ctx, c = verified(shop, "dispatched")
    assert shop.update_address(ctx, c["order_id"], ADDR).code == "not_allowed"


def test_address_outside_city_changes_charge(shop: Shop) -> None:
    ctx, c = verified(shop, "placed")
    row = shop.conn.execute("SELECT subtotal FROM orders WHERE id=?", (c["order_id"],)).fetchone()
    res = shop.update_address(
        ctx, c["order_id"], {"area": "Savar", "road": "2", "outside_city": True}, dry_run=True
    )
    if row["subtotal"] <= 3000:
        assert res.data["delivery_charge"] == 130


def test_return_rules(shop: Shop) -> None:
    ctx, c = verified(shop, "delivered")
    oid = c["order_id"]
    delivered = shop.conn.execute("SELECT delivered_at FROM orders WHERE id=?", (oid,)).fetchone()[
        0
    ]
    late = Shop(shop.conn, date.fromisoformat(delivered) + timedelta(days=8))
    res = late.create_return(ctx, oid)
    assert res.code == "not_allowed" and res.data["reason"] == "window_passed"


def test_return_blocked_for_innerwear_only_order(shop: Shop) -> None:
    ctx, c = verified(shop, "delivered")
    oid = c["order_id"]
    shop.conn.execute("UPDATE items SET category='innerwear' WHERE order_id=?", (oid,))
    shop.conn.execute("UPDATE orders SET delivered_at=? WHERE id=?", ("2026-12-07", oid))
    res = shop.create_return(ctx, oid)
    assert res.code == "not_allowed" and res.data["reason"] == "category"


def test_handoff_is_once_per_call(shop: Shop) -> None:
    ctx = CallContext("h1")
    a = shop.transfer_to_human(ctx, {"x": 1})
    b = shop.transfer_to_human(ctx, {"x": 2})
    assert a.data["handoff_id"] == b.data["handoff_id"] and b.replayed


def test_policy_needs_no_verification(shop: Shop) -> None:
    res = shop.get_policy(CallContext("p"), "delivery_charge")
    assert res.ok and res.data["data"]["inside"] == 70


def test_seed_is_deterministic() -> None:
    from talkpilot.sim import demo_shop

    a = demo_shop(date(2026, 12, 8)).snapshot()
    b = demo_shop(date(2026, 12, 8)).snapshot()
    assert a == b


def test_synthetic_phones_use_dead_prefix(shop: Shop) -> None:
    phones = [r[0] for r in shop.conn.execute("SELECT phone FROM customers")]
    assert phones and all(p.startswith("011") and len(p) == 11 for p in phones)
