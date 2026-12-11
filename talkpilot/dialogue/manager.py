"""Dialogue manager: the policy between what the caller said and what the shop does.

The understander proposes. This module decides, in code:

* order tools need a verified caller (and the tools check again);
* write tools are dry run first, read back, and run only after an explicit yes;
* every spoken fact comes from a tool result;
* anger, sensitive topics, repeated failure and limits end in a human handoff.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import date
from typing import Any

from talkpilot.dialogue import replies as R
from talkpilot.dialogue.types import (
    AgentTurn,
    Asks,
    DialogueState,
    PendingAction,
    Proposal,
    ToolEvent,
)
from talkpilot.language import speakable as sp
from talkpilot.language.entities import address_is_complete
from talkpilot.language.normalizer import NormalizedUtterance, normalize
from talkpilot.providers.base import ProviderError, Understander
from talkpilot.safety.guards import Limits
from talkpilot.tools.shop import WRITE_TOOLS, CallContext, Shop, ToolResult

ORDER_TOOLS = {
    "lookup_order",
    "get_delivery_status",
    "update_address",
    "cancel_order",
    "create_return",
}
Normalizer = Callable[..., NormalizedUtterance]

# Which order statuses each write accepts, for picking the only eligible order.
ELIGIBLE = {
    "cancel_order": {"placed", "packed"},
    "update_address": {"placed", "packed"},
    "create_return": {"delivered"},
    "get_delivery_status": {"placed", "packed", "dispatched", "delivered"},
    "lookup_order": {"placed", "packed", "dispatched", "delivered", "cancelled", "returned"},
}


class DialogueManager:
    def __init__(
        self,
        shop: Shop,
        understander: Understander,
        *,
        call_id: str,
        today: date,
        normalizer: Normalizer = normalize,
        limits: Limits | None = None,
        store_transcript: bool = False,
        fallback_understander: Understander | None = None,
    ) -> None:
        self.shop = shop
        self.understander = understander
        self.fallback = fallback_understander
        self.normalizer = normalizer
        self.today = today
        self.limits = limits or Limits()
        self.ctx = CallContext(call_id=call_id)
        self.state = DialogueState(call_id=call_id)
        self.store_transcript = store_transcript
        self.started = time.monotonic()
        self._events: list[ToolEvent] = []
        # Order IDs the caller said in this call (not ones the agent picked for them).
        self._spoken_orders: set[str] = set()

    # public ---------------------------------------------------------------

    def opening(self) -> AgentTurn:
        notice = R.STORAGE_NOTICE_ON if self.store_transcript else R.STORAGE_NOTICE_OFF
        text = f"{R.GREETING} {notice}"
        return self._say(text, "intent", "opening")

    async def handle(self, text: str) -> AgentTurn:
        st = self.state
        self._events = []
        st.turns += 1
        st.history.append(("caller", text))
        timings: dict[str, float] = {}
        if st.phase != "active":
            return self._say(R.BYE, "none", "ended")
        if (
            st.turns > self.limits.max_turns
            or time.monotonic() - self.started > self.limits.max_call_seconds
        ):
            return self._handoff(R.TIME_LIMIT, reason="limit")

        t0 = time.perf_counter()
        nu = self.normalizer(text, today=self.today, expect=st.asks)
        timings["normalize_ms"] = round((time.perf_counter() - t0) * 1000, 3)
        flags: dict[str, Any] = {
            "injection": nu.injection,
            "anger": nu.anger,
            "sensitive": nu.sensitive,
        }
        if not text.strip():
            return self._unclear(nu, timings, flags)
        if nu.anger or nu.sensitive:
            reason = "anger" if nu.anger else "sensitive"
            st.intents_seen.append(reason)
            return self._handoff(
                "আপনার অসুবিধার জন্য দুঃখিত। " if nu.anger else "",
                reason=reason,
                nu=nu,
                timings=timings,
                flags=flags,
            )
        if nu.injection:
            st.injection_attempts += 1

        t1 = time.perf_counter()
        try:
            res = await self.understander.propose(nu, st)
            proposal = res.proposal
            timings["llm_ms"] = res.ms
            flags["understander"] = res.provider
        except ProviderError as exc:
            flags["llm_error"] = str(exc)[:120]
            if self.fallback is None:
                return self._handoff(
                    R.SAFE_FALLBACK, reason="provider_failure", nu=nu, timings=timings, flags=flags
                )
            res = await self.fallback.propose(nu, st)
            proposal = res.proposal
            flags["understander"] = res.provider
            timings["llm_ms"] = round((time.perf_counter() - t1) * 1000, 3)

        # The rule layer, not the model, decides what entities the caller gave.
        self._absorb(nu, proposal)
        turn = await self._decide(proposal, nu)
        turn.flags.update(flags)
        turn.nlu = nu.as_dict()
        turn.ms.update(timings)
        return turn

    def handoff_now(self, prefix: str, reason: str) -> AgentTurn | None:
        """Used by the session when providers fail or limits trip outside a turn.

        Returns None when the call is already over, so a call is never handed off twice."""
        if self.state.phase != "active":
            return None
        self._events = []
        return self._handoff(prefix, reason=reason)

    def mark_interrupted(self, heard_text: str) -> None:
        """Record what the caller actually heard of the last reply."""
        st = self.state
        full = st.last_agent_text
        if st.history and st.history[-1][0] == "agent":
            st.history[-1] = ("agent", heard_text + " [interrupted]")
        if st.pending is not None and len(heard_text) < 0.9 * len(full):
            st.pending.heard = False

    def summary(self) -> dict[str, Any]:
        """Handoff summary: intent, verification, actions, confirmed values, what remains."""
        st = self.state
        remaining: list[str] = []
        if st.pending:
            remaining.append(f"unconfirmed {st.pending.tool} on {st.pending.args.get('order_id')}")
        if st.goal and st.goal.kind == "tool":
            remaining.append(f"open request {st.goal.tool}")
        return {
            "call_id": st.call_id,
            "intents": list(dict.fromkeys(st.intents_seen)),
            "verified": st.verified,
            "customer_id": self.ctx.customer_id,
            "actions": st.actions_done,
            "confirmed_values": st.confirmed_values,
            "remaining": remaining,
            "injection_attempts": st.injection_attempts,
            "turns": st.turns,
        }

    # internals ------------------------------------------------------------

    def _absorb(self, nu: NormalizedUtterance, p: Proposal) -> None:
        st = self.state
        phone = nu.last("phone")
        if phone:
            st.phone = str(phone.value)
        elif isinstance(p.args.get("phone"), str) and p.source != "rule":
            st.phone = p.args["phone"]
        oid = nu.last("order_id")
        if oid:
            st.order_id = str(oid.value)
            self._spoken_orders.add(st.order_id)
        elif isinstance(p.args.get("order_id"), str) and p.source != "rule":
            # The model may name an order, but that does not prove the caller said it: it
            # can copy an ID from the agent's earlier replies. Only an ID the parser found
            # in the caller's own words unlocks writes.
            st.order_id = p.args["order_id"]
        if p.args.get("name"):
            st.name = str(p.args["name"])
        addr = nu.last("address")
        if addr:
            st.address = dict(addr.value)
        elif isinstance(p.args.get("address"), dict):
            st.address = p.args["address"]

    async def _decide(self, p: Proposal, nu: NormalizedUtterance) -> AgentTurn:
        st = self.state
        label = p.label()
        if p.kind == "other" and p.other == "repeat":
            return self._say(st.last_agent_text or R.ASK_INTENT, st.asks, label, repeat=True)

        if st.pending is not None:
            pend = st.pending
            if p.kind == "confirm" and p.yes and not (nu.has("YES") and not nu.has("NO")):
                # Consent to a write needs an explicit yes word that the deterministic layer
                # can see. "Just do it" or "kore felen" read as yes by a model is not enough.
                p = Proposal("other", other="unclear", source=p.source, raw=p.raw)
            if p.kind == "confirm" and p.yes:
                if not pend.heard:
                    # The caller interrupted the read back: a yes to half a sentence is not consent.
                    pend.heard = True
                    st.confirmations_asked += 1
                    return self._say(pend.readback, "confirm", label)
                return self._execute(pend, label)
            if p.kind == "confirm" and not p.yes:
                st.pending = None
                if self._has_correction(pend):
                    return self._advance(Proposal("tool", tool=pend.tool, args={}), label)
                st.goal = None
                return self._say(f"{R.NOT_DONE} {R.ANYTHING_ELSE}", "anything_else", label)
            if p.kind == "details" and self._has_correction(pend):
                st.pending = None
                return self._advance(Proposal("tool", tool=pend.tool, args={}), label)
            if p.kind == "tool" and p.tool != pend.tool:
                st.pending = None
                st.goal = None
            elif p.kind == "tool":
                # Same action again: "cancel korun" while we wait. Treat as a fresh yes only
                # if the caller also said yes; otherwise ask again.
                pass
            else:
                pend.reasks += 1
                if pend.reasks > self.limits.max_confirm_reasks:
                    st.pending = None
                    st.goal = None
                    return self._say(f"{R.NOT_DONE} {R.ANYTHING_ELSE}", "anything_else", label)
                st.confirmations_asked += 1
                return self._say(f"{R.REASK_CONFIRM} {pend.readback}", "confirm", label)
            if p.kind == "tool" and st.pending is not None:
                pend.reasks += 1
                st.confirmations_asked += 1
                return self._say(f"{R.REASK_CONFIRM} {pend.readback}", "confirm", label)

        if p.kind == "tool" and p.tool:
            st.unclear = 0
            st.intents_seen.append(p.tool)
            if p.tool == "transfer_to_human":
                return self._handoff("", reason="caller_request")
            st.goal = p
            return self._advance(p, label)

        if p.kind == "details":
            if st.goal is not None:
                return self._advance(st.goal, label)
            if st.asks in ("phone", "order_id", "verify_more") and not st.verified:
                return self._verify_then(None, label)
            return self._say(R.ASK_INTENT, "intent", label)

        if p.kind == "confirm":
            if st.asks == "anything_else" and not p.yes:
                st.phase = "ended"
                return self._say(R.BYE, "none", label)
            if st.goal is not None:
                return self._advance(st.goal, label)
            return self._say(R.ASK_INTENT, "intent", label)

        other = p.other or "unclear"
        if other == "thanks_bye":
            st.phase = "ended"
            return self._say(R.BYE, "none", label)
        if other == "clarify":
            return self._say(R.CLARIFY, "intent", label)
        if other == "greeting":
            return self._say(R.ASK_INTENT, "intent", label)
        if other == "out_of_scope":
            st.intents_seen.append("out_of_scope")
            return self._say(R.OUT_OF_SCOPE, "anything_else", label)
        if nu.injection:
            return self._say(f"{R.INJECTION} {self._reprompt()}", st.asks, label)
        return self._unclear(nu, {}, {})

    def _reprompt(self) -> str:
        return {
            "phone": R.ASK_PHONE,
            "order_id": R.ASK_ORDER_FOR_VERIFY,
            "verify_more": R.ASK_ORDER_FOR_VERIFY,
            "address": R.ASK_ADDRESS,
            "confirm": self.state.pending.readback if self.state.pending else R.ASK_INTENT,
        }.get(self.state.asks, R.ASK_INTENT)

    def _unclear(
        self, nu: NormalizedUtterance, timings: dict[str, float], flags: dict[str, Any]
    ) -> AgentTurn:
        st = self.state
        st.unclear += 1
        if st.unclear >= self.limits.max_unclear:
            return self._handoff("", reason="repeated_failure", nu=nu, timings=timings, flags=flags)
        if nu.injection:
            return self._say(f"{R.INJECTION} {self._reprompt()}", st.asks, "other:injection")
        prompt = self._reprompt() if st.asks in ("phone", "order_id", "address", "confirm") else ""
        return self._say(f"{R.UNCLEAR} {prompt}".strip(), st.asks, "other:unclear")

    def _has_correction(self, pend: PendingAction) -> bool:
        st = self.state
        if pend.tool == "update_address" and st.address and st.address != pend.args.get("address"):
            return True
        return bool(st.order_id and st.order_id != pend.args.get("order_id"))

    # verification and goal handling -----------------------------------------

    def _verify_then(self, goal: Proposal | None, label: str) -> AgentTurn:
        st = self.state
        if not st.phone:
            return self._say(R.ASK_PHONE, "phone", label)
        # Only an order ID the caller said counts as proof of identity, not one a model named.
        said_oid = st.order_id if st.order_id in self._spoken_orders else None
        if not (said_oid or st.name):
            return self._say(R.ASK_ORDER_FOR_VERIFY, "verify_more", label)
        res = self.shop.verify_customer(self.ctx, st.phone, said_oid, None if said_oid else st.name)
        self._log(res, {"phone": st.phone, "order_id": st.order_id, "name": st.name})
        if res.code == "locked" or (not res.ok and res.data.get("attempts_left", 1) <= 0):
            return self._handoff(R.verify_failed(0), reason="verification_failed")
        if not res.ok:
            st.phone = None
            st.order_id = None
            st.name = None
            return self._say(R.verify_failed(int(res.data.get("attempts_left", 1))), "phone", label)
        st.verified = True
        st.customer_orders = list(res.data["orders"])
        st.confirmed_values["phone"] = st.phone
        prefix = R.verified(res.data["name_bn"])
        if goal is None:
            return self._say(f"{prefix} {R.ASK_INTENT}", "intent", label)
        turn = self._advance(goal, label)
        turn.text = f"{prefix} {turn.text}"
        return turn

    def _pick_order(self, tool: str) -> str | None:
        st = self.state
        if st.order_id:
            return st.order_id
        allowed = ELIGIBLE.get(tool, set())
        eligible = [o for o in st.customer_orders if o["status"] in allowed]
        if len(st.customer_orders) == 1:
            return str(st.customer_orders[0]["id"])
        if len(eligible) == 1:
            return str(eligible[0]["id"])
        return None

    def _advance(self, goal: Proposal, label: str) -> AgentTurn:
        st = self.state
        tool = goal.tool or ""
        if tool == "get_policy":
            topic = str(goal.args.get("topic") or "delivery_charge")
            res = self.shop.get_policy(self.ctx, topic)
            self._log(res, {"topic": topic})
            st.goal = None
            if not res.ok:
                return self._say(R.OUT_OF_SCOPE, "anything_else", label)
            return self._say(
                f"{R.policy_reply(res.data)} {R.ANYTHING_ELSE}", "anything_else", label
            )

        if tool in ORDER_TOOLS and not st.verified:
            if goal.args.get("order_id") and not st.order_id:
                st.order_id = goal.args["order_id"]
            return self._verify_then(goal, label)

        if tool not in ORDER_TOOLS:
            st.goal = None
            return self._say(R.ASK_INTENT, "intent", label)

        order_id = self._pick_order(tool)
        if order_id is None:
            st.goal = goal
            many = [o for o in st.customer_orders if o["status"] in ELIGIBLE.get(tool, set())]
            return self._say(R.which_order(many or st.customer_orders), "order_id", label)
        st.order_id = order_id

        if tool in ("get_delivery_status", "lookup_order"):
            res = self.shop.get_delivery_status(self.ctx, order_id)
            self._log(res, {"order_id": order_id})
            st.goal = None
            if not res.ok:
                st.order_id = None
                return self._say(R.refused(tool, res.data, res.code), "order_id", label)
            return self._say(
                f"{R.status_reply(res.data)} {R.ANYTHING_ELSE}", "anything_else", label
            )

        # write tools: the caller must have said this order's ID, then dry run, read back,
        # and wait for yes. A phone number and a first name are enough to read, not to write.
        if order_id not in self.ctx.proven_orders:
            if order_id not in self._spoken_orders:
                st.goal = goal
                st.order_id = None
                return self._say(R.ASK_ORDER_FOR_WRITE, "order_id", label)
            proof = self.shop.prove_order(self.ctx, order_id)
            self._log(proof, {"order_id": order_id})
            if not proof.ok:
                st.order_id = None
                st.goal = goal
                return self._say(R.refused(tool, proof.data, proof.code), "order_id", label)

        if tool == "update_address":
            if not st.address:
                st.goal = goal
                return self._say(R.ASK_ADDRESS, "address", label)
            if not address_is_complete(st.address):
                st.goal = goal
                return self._say(R.ASK_ADDRESS_MORE, "address", label)
            args: dict[str, Any] = {"order_id": order_id, "address": st.address}
            res = self.shop.update_address(self.ctx, order_id, st.address, dry_run=True)
        elif tool == "cancel_order":
            args = {"order_id": order_id}
            res = self.shop.cancel_order(self.ctx, order_id, dry_run=True)
        else:
            args = {"order_id": order_id}
            res = self.shop.create_return(self.ctx, order_id, dry_run=True)
        self._log(res, args)
        if res.code == "already_done":
            st.goal = None
            return self._say(
                f"{R.done(tool, res.data, res.code)} {R.ANYTHING_ELSE}", "anything_else", label
            )
        if not res.ok:
            st.goal = None
            if res.code == "not_found":
                st.order_id = None
                st.goal = goal
                return self._say(R.refused(tool, res.data, res.code), "order_id", label)
            if res.data.get("reason") == "incomplete_address":
                st.goal = goal
                return self._say(R.ASK_ADDRESS_MORE, "address", label)
            return self._say(
                f"{R.refused(tool, res.data, res.code)} {R.ANYTHING_ELSE}", "anything_else", label
            )
        readback = {
            "cancel_order": R.readback_cancel,
            "update_address": R.readback_address,
            "create_return": R.readback_return,
        }[tool](res.data)
        st.pending = PendingAction(tool=tool, args=args, readback=readback, preview=res.data)
        st.goal = None
        st.confirmations_asked += 1
        return self._say(readback, "confirm", label)

    def _execute(self, pend: PendingAction, label: str) -> AgentTurn:
        st = self.state
        st.pending = None
        oid = pend.args["order_id"]
        if pend.tool == "cancel_order":
            res = self.shop.cancel_order(self.ctx, oid)
        elif pend.tool == "update_address":
            res = self.shop.update_address(self.ctx, oid, pend.args["address"])
        else:
            res = self.shop.create_return(self.ctx, oid)
        self._log(res, pend.args)
        if res.ok:
            st.actions_done.append({"tool": pend.tool, "order_id": oid, "code": res.code})
            st.confirmed_values["order_id"] = oid
            if pend.tool == "update_address":
                st.confirmed_values["address"] = str(res.data.get("new_address"))
            text = f"{R.done(pend.tool, res.data, res.code)} {R.ANYTHING_ELSE}"
            return self._say(text, "anything_else", label)
        return self._say(
            f"{R.refused(pend.tool, res.data, res.code)} {R.ANYTHING_ELSE}", "anything_else", label
        )

    def _handoff(
        self,
        prefix: str,
        *,
        reason: str,
        nu: NormalizedUtterance | None = None,
        timings: dict[str, float] | None = None,
        flags: dict[str, Any] | None = None,
    ) -> AgentTurn:
        st = self.state
        summary = self.summary()
        summary["reason"] = reason
        res = self.shop.transfer_to_human(self.ctx, summary)
        self._log(res, {"reason": reason})
        st.phase = "handoff"
        st.pending = None
        text = f"{prefix} {R.handoff(res.data['handoff_id'])}".strip()
        turn = self._say(text, "none", f"handoff:{reason}")
        turn.flags["handoff_summary"] = summary
        if flags:
            turn.flags.update(flags)
        if nu is not None:
            turn.nlu = nu.as_dict()
        if timings:
            turn.ms.update(timings)
        return turn

    def _log(self, res: ToolResult, args: dict[str, Any]) -> None:
        self._events.append(
            ToolEvent(res.tool, args, res.ok, res.code, res.dry_run, res.ms, res.data, res.replayed)
        )

    def _say(self, text: str, asks: Asks, label: str, *, repeat: bool = False) -> AgentTurn:
        st = self.state
        st.asks = asks
        if not repeat:
            st.last_agent_text = text
        st.history.append(("agent", text))
        return AgentTurn(
            text=text,
            asks=asks,
            tool_events=list(self._events),
            proposal=label,
            phase=st.phase,
            flags={"repeat": repeat},
        )


def is_write(tool: str) -> bool:
    return tool in WRITE_TOOLS


__all__ = ["DialogueManager", "is_write", "sp"]
