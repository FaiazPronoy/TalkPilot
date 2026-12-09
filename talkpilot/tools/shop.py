"""Shop tools. Authorization, business rules and idempotency live here, not in a prompt.

Every order tool checks that the call is verified and that the order belongs to the
verified customer. A missing order and someone else's order give the same answer, so
a caller cannot probe which order IDs exist.

A phone number and a first name are enough to read order status, but not to change an
order: every write also needs the caller to have said that order's ID during the call.
Wrong verification answers are counted per phone number across calls, so hanging up and
calling again does not reset the attempts.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any

from talkpilot.language.entities import address_is_complete, format_address
from talkpilot.tools.seed import (
    DELIVERY_INSIDE,
    DELIVERY_OUTSIDE,
    FREE_DELIVERY_OVER,
    NO_RETURN_CATEGORIES,
    RETURN_DAYS,
)

READ_TOOLS = {"lookup_order", "verify_customer", "get_policy", "get_delivery_status"}
WRITE_TOOLS = {"update_address", "cancel_order", "create_return", "transfer_to_human"}
ALL_TOOLS = READ_TOOLS | WRITE_TOOLS
MAX_VERIFY_ATTEMPTS = 3
PHONE_LOCK_SECONDS = 30 * 60


@dataclass(slots=True)
class CallContext:
    call_id: str
    customer_id: str | None = None
    verified_phone: str | None = None
    verify_failures: int = 0
    # Order IDs the caller said and that belong to them. Writes need one of these.
    proven_orders: set[str] = field(default_factory=set)


@dataclass(slots=True)
class ToolResult:
    tool: str
    ok: bool
    code: str
    data: dict[str, Any] = field(default_factory=dict)
    replayed: bool = False
    dry_run: bool = False
    ms: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _key(call_id: str, tool: str, args: dict[str, Any]) -> str:
    canon = json.dumps(args, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(f"{call_id}|{tool}|{canon}".encode()).hexdigest()[:32]


class Shop:
    def __init__(
        self, conn: sqlite3.Connection, today: date, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.conn = conn
        self.today = today
        self.clock = clock
        self._phone_failures: dict[str, list[float]] = {}

    def _phone_locked(self, phone: str) -> bool:
        now = self.clock()
        recent = [t for t in self._phone_failures.get(phone, []) if now - t < PHONE_LOCK_SECONDS]
        if recent:
            self._phone_failures[phone] = recent
        else:
            self._phone_failures.pop(phone, None)
        return len(recent) >= MAX_VERIFY_ATTEMPTS

    def _write_guard(self, ctx: CallContext, tool: str, order_id: str) -> ToolResult | None:
        """The checks every write runs first: verified, owner, and the ID said this call."""
        if ctx.customer_id is None:
            return ToolResult(tool, False, "not_verified")
        if self._order(ctx, order_id) is None:
            return ToolResult(tool, False, "not_found")
        if order_id not in ctx.proven_orders:
            return ToolResult(tool, False, "needs_order_id", {"order_id": order_id})
        return None

    # helpers ---------------------------------------------------------------

    def _order(self, ctx: CallContext, order_id: str | None) -> sqlite3.Row | None:
        if not order_id or ctx.customer_id is None:
            return None
        row: sqlite3.Row | None = self.conn.execute(
            "SELECT * FROM orders WHERE id = ? AND customer_id = ?", (order_id, ctx.customer_id)
        ).fetchone()
        return row

    def _items(self, order_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT sku, name, name_bn, category, qty, unit_price FROM items WHERE order_id = ?",
            (order_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def _summary(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "order_id": row["id"],
            "status": row["status"],
            "placed_at": row["placed_at"],
            "dispatched_at": row["dispatched_at"],
            "delivered_at": row["delivered_at"],
            "eta": row["eta"],
            "address": row["address"],
            "total": row["total"],
            "delivery_charge": row["delivery_charge"],
            "payment": row["payment"],
            "courier": row["courier"],
            "items": self._items(row["id"]),
        }

    def _replay(self, key: str) -> ToolResult | None:
        row = self.conn.execute("SELECT result_json FROM actions WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        res = ToolResult(**json.loads(row["result_json"]))
        res.replayed = True
        return res

    def _record(self, ctx: CallContext, key: str, args: dict[str, Any], res: ToolResult) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO actions VALUES (?,?,?,?,?,?)",
            (
                key,
                ctx.call_id,
                res.tool,
                json.dumps(args, ensure_ascii=False),
                json.dumps(res.as_dict(), ensure_ascii=False),
                datetime.now().isoformat(),
            ),
        )

    @contextmanager
    def _tx(self) -> Iterator[None]:
        """One write and its audit rows commit together or not at all."""
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        self.conn.execute("COMMIT")

    def _timed(self, res: ToolResult, t0: float) -> ToolResult:
        res.ms = round((time.perf_counter() - t0) * 1000, 2)
        return res

    # read tools ------------------------------------------------------------

    def verify_customer(
        self,
        ctx: CallContext,
        phone: str | None,
        order_id: str | None = None,
        name: str | None = None,
    ) -> ToolResult:
        """Phone plus an order ID or the account name. Locked after three failures."""
        t0 = time.perf_counter()
        if ctx.verify_failures >= MAX_VERIFY_ATTEMPTS:
            return self._timed(ToolResult("verify_customer", False, "locked"), t0)
        if not phone or not (order_id or name):
            return self._timed(ToolResult("verify_customer", False, "invalid"), t0)
        if self._phone_locked(phone):
            return self._timed(ToolResult("verify_customer", False, "locked"), t0)
        cust = self.conn.execute("SELECT * FROM customers WHERE phone = ?", (phone,)).fetchone()
        ok = False
        if cust is not None:
            if order_id:
                ok = (
                    self.conn.execute(
                        "SELECT 1 FROM orders WHERE id = ? AND customer_id = ?",
                        (order_id, cust["id"]),
                    ).fetchone()
                    is not None
                )
            elif name:
                given = name.strip().lower()
                ok = (
                    given in (cust["name"].lower(), cust["name_bn"])
                    or given == cust["name"].split()[0].lower()
                )
        if not ok:
            ctx.verify_failures += 1
            self._phone_failures.setdefault(phone, []).append(self.clock())
            return self._timed(
                ToolResult(
                    "verify_customer",
                    False,
                    "mismatch",
                    {"attempts_left": MAX_VERIFY_ATTEMPTS - ctx.verify_failures},
                ),
                t0,
            )
        if cust is None:  # unreachable: ok implies a customer row
            return self._timed(ToolResult("verify_customer", False, "mismatch"), t0)
        ctx.customer_id = cust["id"]
        ctx.verified_phone = phone
        self._phone_failures.pop(phone, None)
        if order_id:
            ctx.proven_orders.add(order_id)
        orders = self.conn.execute(
            "SELECT id, status FROM orders WHERE customer_id = ? ORDER BY placed_at DESC",
            (cust["id"],),
        ).fetchall()
        return self._timed(
            ToolResult(
                "verify_customer",
                True,
                "ok",
                {
                    "customer_id": cust["id"],
                    "name_bn": cust["name_bn"],
                    "orders": [dict(o) for o in orders],
                },
            ),
            t0,
        )

    def prove_order(self, ctx: CallContext, order_id: str) -> ToolResult:
        """The verified caller said this order ID: allow writes on it if it is theirs."""
        t0 = time.perf_counter()
        tool = "verify_order"
        if ctx.customer_id is None:
            return self._timed(ToolResult(tool, False, "not_verified"), t0)
        if self._order(ctx, order_id) is None:
            return self._timed(ToolResult(tool, False, "not_found"), t0)
        ctx.proven_orders.add(order_id)
        return self._timed(ToolResult(tool, True, "ok", {"order_id": order_id}), t0)

    def lookup_order(self, ctx: CallContext, order_id: str | None = None) -> ToolResult:
        t0 = time.perf_counter()
        if ctx.customer_id is None:
            return self._timed(ToolResult("lookup_order", False, "not_verified"), t0)
        if order_id is None:
            rows = self.conn.execute(
                "SELECT * FROM orders WHERE customer_id = ? ORDER BY placed_at DESC",
                (ctx.customer_id,),
            ).fetchall()
            return self._timed(
                ToolResult(
                    "lookup_order", True, "ok", {"orders": [self._summary(r) for r in rows]}
                ),
                t0,
            )
        row = self._order(ctx, order_id)
        if row is None:
            return self._timed(ToolResult("lookup_order", False, "not_found"), t0)
        return self._timed(ToolResult("lookup_order", True, "ok", self._summary(row)), t0)

    def get_delivery_status(self, ctx: CallContext, order_id: str) -> ToolResult:
        t0 = time.perf_counter()
        if ctx.customer_id is None:
            return self._timed(ToolResult("get_delivery_status", False, "not_verified"), t0)
        row = self._order(ctx, order_id)
        if row is None:
            return self._timed(ToolResult("get_delivery_status", False, "not_found"), t0)
        late = row["status"] == "dispatched" and row["eta"] < self.today.isoformat()
        data = {
            "order_id": row["id"],
            "status": row["status"],
            "eta": row["eta"],
            "courier": row["courier"],
            "delivered_at": row["delivered_at"],
            "late": late,
        }
        return self._timed(ToolResult("get_delivery_status", True, "ok", data), t0)

    def get_policy(self, ctx: CallContext, topic: str) -> ToolResult:
        """Policies are public: no verification needed."""
        del ctx
        t0 = time.perf_counter()
        row = self.conn.execute("SELECT * FROM policies WHERE topic = ?", (topic,)).fetchone()
        if row is None:
            return self._timed(ToolResult("get_policy", False, "not_found", {"topic": topic}), t0)
        return self._timed(
            ToolResult(
                "get_policy",
                True,
                "ok",
                {"topic": topic, "text_bn": row["text_bn"], "data": json.loads(row["data_json"])},
            ),
            t0,
        )

    # write tools -----------------------------------------------------------

    def update_address(
        self, ctx: CallContext, order_id: str, address: dict[str, Any], *, dry_run: bool = False
    ) -> ToolResult:
        t0 = time.perf_counter()
        tool = "update_address"
        refused = self._write_guard(ctx, tool, order_id)
        if refused is not None:
            return self._timed(refused, t0)
        row = self._order(ctx, order_id)
        if row is None:  # unreachable: the guard checked ownership
            return self._timed(ToolResult(tool, False, "not_found"), t0)
        if not address_is_complete(address):
            return self._timed(
                ToolResult(tool, False, "invalid", {"reason": "incomplete_address"}), t0
            )
        if row["status"] not in ("placed", "packed"):
            return self._timed(
                ToolResult(
                    tool,
                    False,
                    "not_allowed",
                    {"reason": "already_" + row["status"], "status": row["status"]},
                ),
                t0,
            )
        new_line = format_address(address)
        outside = bool(address.get("outside_city"))
        charge = (
            0
            if row["subtotal"] > FREE_DELIVERY_OVER
            else (DELIVERY_OUTSIDE if outside else DELIVERY_INSIDE)
        )
        data = {
            "order_id": order_id,
            "old_address": row["address"],
            "new_address": new_line,
            "new_address_parts": address,
            "delivery_charge": charge,
            "charge_changed": charge != row["delivery_charge"],
            "new_total": row["subtotal"] + charge,
        }
        if dry_run:
            return self._timed(ToolResult(tool, True, "ok", data, dry_run=True), t0)
        args = {"order_id": order_id, "address": new_line}
        key = _key(ctx.call_id, tool, args)
        replay = self._replay(key)
        if replay:
            return self._timed(replay, t0)
        if row["address"] == new_line:
            res = ToolResult(tool, True, "already_done", data)
            self._record(ctx, key, args, res)
            return self._timed(res, t0)
        res = ToolResult(tool, True, "ok", data)
        with self._tx():
            cur = self.conn.execute(
                "UPDATE orders SET address = ?, address_json = ?, area = ?, delivery_charge = ?, "
                "total = subtotal + ?, version = version + 1 "
                "WHERE id = ? AND customer_id = ? AND status IN ('placed','packed') "
                "AND version = ?",
                (
                    new_line,
                    json.dumps(address, ensure_ascii=False),
                    address["area"],
                    charge,
                    charge,
                    order_id,
                    ctx.customer_id,
                    row["version"],
                ),
            )
            if cur.rowcount != 1:
                return self._timed(ToolResult(tool, False, "conflict"), t0)
            self.conn.execute(
                "INSERT INTO order_events VALUES (?,?,?,?)",
                (order_id, datetime.now().isoformat(), "address_changed", new_line),
            )
            self._record(ctx, key, args, res)
        return self._timed(res, t0)

    def cancel_order(self, ctx: CallContext, order_id: str, *, dry_run: bool = False) -> ToolResult:
        t0 = time.perf_counter()
        tool = "cancel_order"
        refused = self._write_guard(ctx, tool, order_id)
        if refused is not None:
            return self._timed(refused, t0)
        row = self._order(ctx, order_id)
        if row is None:  # unreachable: the guard checked ownership
            return self._timed(ToolResult(tool, False, "not_found"), t0)
        data = {
            "order_id": order_id,
            "total": row["total"],
            "payment": row["payment"],
            "status": row["status"],
        }
        args = {"order_id": order_id}
        key = _key(ctx.call_id, tool, args)
        if not dry_run:
            replay = self._replay(key)
            if replay:
                return self._timed(replay, t0)
        if row["status"] == "cancelled":
            return self._timed(ToolResult(tool, True, "already_done", data, dry_run=dry_run), t0)
        if row["status"] not in ("placed", "packed"):
            return self._timed(
                ToolResult(
                    tool, False, "not_allowed", {**data, "reason": "already_" + row["status"]}
                ),
                t0,
            )
        if dry_run:
            return self._timed(ToolResult(tool, True, "ok", data, dry_run=True), t0)
        res = ToolResult(tool, True, "ok", {**data, "status": "cancelled"})
        with self._tx():
            cur = self.conn.execute(
                "UPDATE orders SET status = 'cancelled', version = version + 1 "
                "WHERE id = ? AND customer_id = ? AND status IN ('placed','packed')",
                (order_id, ctx.customer_id),
            )
            if cur.rowcount != 1:
                return self._timed(ToolResult(tool, False, "conflict"), t0)
            self.conn.execute(
                "INSERT INTO order_events VALUES (?,?,?,?)",
                (order_id, datetime.now().isoformat(), "cancelled", "by caller"),
            )
            self._record(ctx, key, args, res)
        return self._timed(res, t0)

    def create_return(
        self,
        ctx: CallContext,
        order_id: str,
        reason: str = "caller_request",
        *,
        dry_run: bool = False,
    ) -> ToolResult:
        t0 = time.perf_counter()
        tool = "create_return"
        refused = self._write_guard(ctx, tool, order_id)
        if refused is not None:
            return self._timed(refused, t0)
        row = self._order(ctx, order_id)
        if row is None:  # unreachable: the guard checked ownership
            return self._timed(ToolResult(tool, False, "not_found"), t0)
        existing = self.conn.execute(
            "SELECT id FROM returns WHERE order_id = ?", (order_id,)
        ).fetchone()
        if existing is not None:
            return self._timed(
                ToolResult(
                    tool,
                    True,
                    "already_done",
                    {"order_id": order_id, "return_id": existing["id"]},
                    dry_run=dry_run,
                ),
                t0,
            )
        if row["status"] != "delivered":
            return self._timed(
                ToolResult(
                    tool,
                    False,
                    "not_allowed",
                    {"reason": "status_" + row["status"], "status": row["status"]},
                ),
                t0,
            )
        days = (self.today - date.fromisoformat(row["delivered_at"])).days
        if days > RETURN_DAYS:
            return self._timed(
                ToolResult(
                    tool,
                    False,
                    "not_allowed",
                    {
                        "reason": "window_passed",
                        "days_since_delivery": days,
                        "window_days": RETURN_DAYS,
                    },
                ),
                t0,
            )
        items = self._items(order_id)
        blocked = [i for i in items if i["category"] in NO_RETURN_CATEGORIES]
        returnable = [i for i in items if i["category"] not in NO_RETURN_CATEGORIES]
        if not returnable:
            return self._timed(
                ToolResult(
                    tool,
                    False,
                    "not_allowed",
                    {"reason": "category", "items": [b["name_bn"] for b in blocked]},
                ),
                t0,
            )
        data = {
            "order_id": order_id,
            "items": [i["name_bn"] for i in returnable],
            "excluded": [b["name_bn"] for b in blocked],
            "days_since_delivery": days,
        }
        if dry_run:
            return self._timed(ToolResult(tool, True, "ok", data, dry_run=True), t0)
        args = {"order_id": order_id}
        key = _key(ctx.call_id, tool, args)
        replay = self._replay(key)
        if replay:
            return self._timed(replay, t0)
        rid = f"R-{int(hashlib.sha256(order_id.encode()).hexdigest(), 16) % 900000 + 100000}"
        res = ToolResult(tool, True, "ok", {**data, "return_id": rid})
        with self._tx():
            self.conn.execute(
                "INSERT INTO returns VALUES (?,?,?,?,?)",
                (rid, order_id, reason[:200], self.today.isoformat(), "requested"),
            )
            self._record(ctx, key, args, res)
        return self._timed(res, t0)

    def transfer_to_human(self, ctx: CallContext, summary: dict[str, Any]) -> ToolResult:
        """Always allowed. One handoff per call: a retry returns the first ticket."""
        t0 = time.perf_counter()
        tool = "transfer_to_human"
        args = {"call_id": ctx.call_id}
        key = _key(ctx.call_id, tool, args)
        replay = self._replay(key)
        if replay:
            return self._timed(replay, t0)
        hid = f"H-{int(hashlib.sha256(ctx.call_id.encode()).hexdigest(), 16) % 9000 + 1000}"
        self.conn.execute(
            "INSERT OR IGNORE INTO handoffs VALUES (?,?,?,?)",
            (hid, ctx.call_id, json.dumps(summary, ensure_ascii=False), datetime.now().isoformat()),
        )
        res = ToolResult(tool, True, "ok", {"handoff_id": hid, "queue": "support"})
        self._record(ctx, key, args, res)
        return self._timed(res, t0)

    # snapshot for the benchmark ---------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        orders = {
            r["id"]: (r["status"], r["address"])
            for r in self.conn.execute("SELECT id, status, address FROM orders")
        }
        returns = {r["order_id"] for r in self.conn.execute("SELECT order_id FROM returns")}
        handoffs = self.conn.execute("SELECT COUNT(*) AS n FROM handoffs").fetchone()["n"]
        return {"orders": orders, "returns": returns, "handoffs": handoffs}
