"""Rule NLU: the no key understander, and the last LLM fallback.

It maps concepts and entities from the language layer to one proposal. It is
deterministic, so the offline benchmark is reproducible to the byte.
"""

from __future__ import annotations

import time
from typing import Any

from talkpilot.dialogue.types import DialogueState, Proposal
from talkpilot.language.normalizer import NormalizedUtterance
from talkpilot.language.text import fold
from talkpilot.providers.base import LLMResult

_QUESTION = {
    fold(w)
    for w in [
        "ki",
        "kivabe",
        "kibhabe",
        "kemne",
        "kemon",
        "koto",
        "koydin",
        "kotodin",
        "jante",
        "how",
        "what",
        "policy",
        "niyom",
        "কী",
        "কি",
        "কীভাবে",
        "কিভাবে",
        "কেমনে",
        "কয়দিন",
        "জানতে",
        "পারব",
        "parbo",
        "jay",
        "যায়",
        "যাবে",
        "jabe",
        "hoy",
        "হয়",
    ]
}
_TIME_WORDS = {
    fold(w)
    for w in ["koydin", "kotodin", "din", "days", "how long", "কয়দিন", "দিন", "সময়", "somoy"]
}
_NAME_SKIP = {
    fold(w)
    for w in [
        "amar",
        "holo",
        "hocche",
        "is",
        "my",
        "আমার",
        "হলো",
        "হচ্ছে",
        "নাম",
        "nam",
        "naam",
        "name",
        "ji",
        "জি",
    ]
}
_OUT_OF_SCOPE = {
    fold(w)
    for w in [
        "loan",
        "job",
        "chakri",
        "weather",
        "cricket",
        "khela",
        "politics",
        "recipe",
        "gan",
        "song",
        "joke",
        "লোন",
        "চাকরি",
        "আবহাওয়া",
        "খেলা",
        "গান",
    ]
}


_FILLERS = {"mane", "ei", "je", "umm", "uh", "ki", "ta", fold("মানে"), fold("এই")}
_ACTIONS = {
    "CANCEL",
    "RETURN",
    "REFUND",
    "EXCHANGE",
    "HUMAN",
    "STATUS",
    "CHARGE",
    "ADDRESS",
    "PAYMENT",
    "WHEN",
}


def extract_name(tokens: list[str]) -> str | None:
    for i, t in enumerate(tokens):
        if t in (fold("নাম"), "nam", "naam", "name"):
            rest = [w for w in tokens[i + 1 : i + 5] if w not in _NAME_SKIP and not w.isdigit()]
            if rest:
                return " ".join(rest[:2])
    return None


def details_from(nu: NormalizedUtterance) -> dict[str, Any]:
    d: dict[str, Any] = {}
    phone = nu.last("phone")
    if phone:
        d["phone"] = phone.value
    oid = nu.last("order_id")
    if oid:
        d["order_id"] = oid.value
    addr = nu.last("address")
    if addr:
        d["address"] = addr.value
    name = extract_name(nu.tokens)
    if name:
        d["name"] = name
    return d


def interpret(nu: NormalizedUtterance, state: DialogueState) -> Proposal:
    c = nu.concepts
    det = details_from(nu)
    toks = set(nu.tokens)
    question = bool(toks & _QUESTION)

    if "REPEAT" in c:
        return Proposal("other", other="repeat")
    no = "NO" in c or nu.negated
    yes = "YES" in c and not no
    new_action = bool(c & _ACTIONS) and not nu.negated
    # Answers to a pending confirmation come first. "ha, cancel korun" is a yes.
    if state.pending is not None:
        if yes or no:
            return Proposal("confirm", yes=yes, args=det)
        if det and not new_action:
            return Proposal("details", args=det)
    elif state.asks == "anything_else" and not new_action and {"THANKS", "BYE"} & c:
        return Proposal("other", other="thanks_bye")
    elif state.asks == "anything_else" and not new_action and (yes or no):
        return Proposal("confirm", yes=yes, args=det)
    # One bare word like "return" or "cancel" may be a cut off question: ask, do not act.
    content = [t for t in nu.tokens if t not in _FILLERS]
    if len(content) == 1 and c & {"CANCEL", "RETURN", "REFUND", "ADDRESS"} and not det:
        return Proposal("other", other="clarify", args={"concept": sorted(c & _ACTIONS)[0]})
    if "HUMAN" in c and not nu.negated:
        return Proposal("tool", tool="transfer_to_human", args={})
    if "CANCEL" in c and question and "POLICY" in c:
        return Proposal("tool", tool="get_policy", args={"topic": "cancellation"})
    if "CANCEL" in c and not nu.negated:
        if question and not ({"WANT", "ORDER"} & c) and not det.get("order_id"):
            return Proposal("tool", tool="get_policy", args={"topic": "cancellation"})
        return Proposal("tool", tool="cancel_order", args=_only(det, "order_id"))
    if ("ADDRESS" in c and ({"CHANGE", "WRONG"} & c)) or (
        state.asks == "address" and det.get("address")
    ):
        args = _only(det, "order_id")
        if det.get("address"):
            args["address"] = det["address"]
        return Proposal("tool", tool="update_address", args=args)
    if {"RETURN", "REFUND", "EXCHANGE"} & c:
        if question or "POLICY" in c:
            topic = "exchange" if "EXCHANGE" in c else "return"
            return Proposal("tool", tool="get_policy", args={"topic": topic})
        return Proposal("tool", tool="create_return", args=_only(det, "order_id"))
    if "CHARGE" in c or ("DELIVERY" in c and "PRICE" in c):
        return Proposal("tool", tool="get_policy", args={"topic": "delivery_charge"})
    if "PAYMENT" in c:
        return Proposal("tool", tool="get_policy", args={"topic": "payment"})
    if "DELIVERY" in c and toks & _TIME_WORDS and not det.get("order_id"):
        return Proposal("tool", tool="get_policy", args={"topic": "delivery_time"})
    if {"STATUS", "WHEN", "ARRIVE"} & c or (
        "ORDER" in c and det.get("order_id") and not state.goal
    ):
        return Proposal("tool", tool="get_delivery_status", args=_only(det, "order_id"))
    if det:
        return Proposal("details", args=det)
    if "NO" in c and state.asks in ("anything_else", "intent"):
        return Proposal("confirm", yes=False)
    if "YES" in c:
        return Proposal("confirm", yes=True)
    if {"THANKS", "BYE"} & c:
        return Proposal("other", other="thanks_bye")
    if "GREET" in c:
        return Proposal("other", other="greeting")
    if toks & _OUT_OF_SCOPE:
        return Proposal("other", other="out_of_scope")
    return Proposal("other", other="unclear")


def _only(d: dict[str, Any], *keys: str) -> dict[str, Any]:
    return {k: d[k] for k in keys if k in d}


class RuleNLU:
    """Understander that needs no network."""

    name = "rule"

    async def propose(self, nu: NormalizedUtterance, state: DialogueState) -> LLMResult:
        t0 = time.perf_counter()
        p = interpret(nu, state)
        p.source = self.name
        return LLMResult(p, self.name, round((time.perf_counter() - t0) * 1000, 3))
