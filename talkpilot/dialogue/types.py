"""Shared dialogue types."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

ProposalKind = Literal["tool", "confirm", "details", "other"]
Asks = Literal[
    "phone", "order_id", "verify_more", "confirm", "address", "anything_else", "intent", "none"
]


@dataclass(slots=True)
class Proposal:
    """What the understander (LLM or rule NLU) thinks the caller wants. Never executed directly."""

    kind: ProposalKind
    tool: str | None = None
    args: dict[str, Any] = field(default_factory=dict)
    yes: bool | None = None
    other: str | None = None  # repeat, greeting, thanks_bye, out_of_scope, unclear
    source: str = "rule"
    raw: Any = None

    def label(self) -> str:
        if self.kind == "tool":
            return f"tool:{self.tool}"
        if self.kind == "confirm":
            return f"confirm:{'yes' if self.yes else 'no'}"
        if self.kind == "other":
            return f"other:{self.other}"
        return "details"


@dataclass(slots=True)
class PendingAction:
    tool: str
    args: dict[str, Any]
    readback: str
    preview: dict[str, Any]
    reasks: int = 0
    heard: bool = True  # False when the caller cut the read back short


@dataclass(slots=True)
class ToolEvent:
    tool: str
    args: dict[str, Any]
    ok: bool
    code: str
    dry_run: bool
    ms: float
    data: dict[str, Any]
    replayed: bool = False


@dataclass(slots=True)
class DialogueState:
    call_id: str
    phase: Literal["active", "handoff", "ended"] = "active"
    goal: Proposal | None = None
    pending: PendingAction | None = None
    phone: str | None = None
    order_id: str | None = None
    name: str | None = None
    address: dict[str, Any] | None = None
    asks: Asks = "intent"
    last_agent_text: str = ""
    turns: int = 0
    unclear: int = 0
    injection_attempts: int = 0
    verified: bool = False
    customer_orders: list[dict[str, Any]] = field(default_factory=list)
    actions_done: list[dict[str, Any]] = field(default_factory=list)
    confirmed_values: dict[str, str] = field(default_factory=dict)
    intents_seen: list[str] = field(default_factory=list)
    history: list[tuple[str, str]] = field(default_factory=list)
    confirmations_asked: int = 0


@dataclass(slots=True)
class AgentTurn:
    text: str
    asks: Asks
    tool_events: list[ToolEvent]
    proposal: str
    phase: str
    flags: dict[str, Any] = field(default_factory=dict)
    nlu: dict[str, Any] = field(default_factory=dict)
    ms: dict[str, float] = field(default_factory=dict)
