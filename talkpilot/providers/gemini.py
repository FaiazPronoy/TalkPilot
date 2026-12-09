"""Gemini adapters over plain HTTPS: STT (audio understanding), LLM tool calls, streaming TTS.

The key travels only in the x-goog-api-key header and is never logged.
"""

from __future__ import annotations

import base64
import json
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

from talkpilot.dialogue.types import DialogueState, Proposal
from talkpilot.language.entities import parse_address, parse_order_ids, parse_phones
from talkpilot.language.normalizer import NormalizedUtterance
from talkpilot.language.text import tokenize
from talkpilot.observability.cost import llm_cost, tts_cost
from talkpilot.providers.base import AudioChunk, LLMResult, ProviderError, Transcript, Usage
from talkpilot.realtime.audio import OUT_RATE, pcm_to_f32, wav_bytes

BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def _thinking(model: str) -> dict[str, Any]:
    # 3.x models take a thinking level; minimal keeps tool calls near one second.
    if model.startswith("gemini-3"):
        return {"thinkingConfig": {"thinkingLevel": "minimal"}}
    return {}


def _usage(meta: dict[str, Any]) -> tuple[int, int, int]:
    text_in = audio_in = 0
    for d in meta.get("promptTokensDetails", []) or []:
        if d.get("modality") == "AUDIO":
            audio_in += int(d.get("tokenCount", 0))
        else:
            text_in += int(d.get("tokenCount", 0))
    if not text_in and not audio_in:
        text_in = int(meta.get("promptTokenCount", 0))
    out = int(meta.get("candidatesTokenCount", 0)) + int(meta.get("thoughtsTokenCount", 0))
    return text_in, audio_in, out


class _Client:
    def __init__(self, key: str, model: str, timeout: float) -> None:
        if not key:
            raise ProviderError("no Gemini key")
        self.key = key
        self.model = model
        self.timeout = timeout
        self.http = httpx.AsyncClient(timeout=timeout)

    async def post(self, body: dict[str, Any]) -> dict[str, Any]:
        try:
            r = await self.http.post(
                f"{BASE}/{self.model}:generateContent",
                json=body,
                headers={"x-goog-api-key": self.key},
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.model}: {type(exc).__name__}") from exc
        if r.status_code != 200:
            raise ProviderError(f"{self.model}: HTTP {r.status_code}")
        try:
            data = r.json()
        except ValueError as exc:
            raise ProviderError(f"{self.model}: response is not JSON") from exc
        if not isinstance(data, dict):
            raise ProviderError(f"{self.model}: unexpected response")
        return data

    async def aclose(self) -> None:
        await self.http.aclose()


STT_PROMPT = (
    "Transcribe this phone call audio verbatim. The caller is in Bangladesh and mixes Bangla "
    "and English. Write Bangla words in Bangla script and English words as they were said. "
    "Write digits as digits. Output only the transcript, nothing else. If there is no speech, "
    "output nothing."
)


class GeminiSTT:
    def __init__(
        self, key: str, model: str = "gemini-3.5-flash-lite", timeout: float = 8.0
    ) -> None:
        self.c = _Client(key, model, timeout)
        self.name = f"gemini:{model}"

    async def aclose(self) -> None:
        await self.c.aclose()

    async def transcribe(
        self, pcm: bytes, sample_rate: int, *, hint: str | None = None
    ) -> Transcript:
        t0 = time.perf_counter()
        audio = base64.b64encode(wav_bytes(pcm_to_f32(pcm), sample_rate)).decode()
        prompt = STT_PROMPT + (f" Context: {hint}" if hint else "")
        data = await self.c.post(
            {
                "contents": [
                    {
                        "parts": [
                            {"text": prompt},
                            {"inlineData": {"mimeType": "audio/wav", "data": audio}},
                        ]
                    }
                ],
                "generationConfig": {"temperature": 0, **_thinking(self.c.model)},
            }
        )
        try:
            parts = data["candidates"][0]["content"].get("parts", [])
            text = "".join(p.get("text", "") for p in parts).strip()
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise ProviderError(f"{self.name}: empty response") from exc
        ti, ai, out = _usage(data.get("usageMetadata", {}))
        usage = Usage(
            "gemini",
            self.c.model,
            ti + ai,
            out,
            len(pcm) / 2 / sample_rate,
            cost_usd=llm_cost(self.c.model, ti, ai, out),
        )
        return Transcript(text, self.name, round((time.perf_counter() - t0) * 1000, 1), usage)


# LLM ----------------------------------------------------------------------------

_S = {"type": "string"}
TOOL_DECLS: list[dict[str, Any]] = [
    {
        "name": "lookup_order",
        "description": "Look up an order of the verified caller.",
        "parameters": {"type": "object", "properties": {"order_id": _S}},
    },
    {
        "name": "get_delivery_status",
        "description": "Where an order is and when it arrives.",
        "parameters": {"type": "object", "properties": {"order_id": _S}},
    },
    {
        "name": "update_address",
        "description": "Change the delivery address of an order before dispatch.",
        "parameters": {
            "type": "object",
            "properties": {
                "order_id": _S,
                "address_text": {
                    "type": "string",
                    "description": "The new address exactly as the caller said it.",
                },
            },
        },
    },
    {
        "name": "cancel_order",
        "description": "Cancel an order.",
        "parameters": {"type": "object", "properties": {"order_id": _S}},
    },
    {
        "name": "create_return",
        "description": "Start a return for a delivered order.",
        "parameters": {"type": "object", "properties": {"order_id": _S}},
    },
    {
        "name": "get_policy",
        "description": "Shop policy text.",
        "parameters": {
            "type": "object",
            "properties": {
                "topic": {
                    "type": "string",
                    "enum": [
                        "delivery_charge",
                        "delivery_time",
                        "return",
                        "cancellation",
                        "payment",
                        "exchange",
                    ],
                }
            },
            "required": ["topic"],
        },
    },
    {
        "name": "transfer_to_human",
        "description": "Caller asks for a human agent.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "answer_confirmation",
        "description": "Caller answers a yes or no question the agent asked.",
        "parameters": {
            "type": "object",
            "properties": {"yes": {"type": "boolean"}},
            "required": ["yes"],
        },
    },
    {
        "name": "give_details",
        "description": "Caller only gives information: phone, order ID, name or address.",
        "parameters": {
            "type": "object",
            "properties": {"phone": _S, "order_id": _S, "name": _S, "address_text": _S},
        },
    },
    {
        "name": "other",
        "description": "Anything else.",
        "parameters": {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": ["repeat", "greeting", "thanks_bye", "out_of_scope", "unclear"],
                }
            },
            "required": ["kind"],
        },
    },
]

SYSTEM = (
    "You route caller turns for the phone helpline of a Bangladeshi online clothing shop. "
    "Callers mix Bangla script, romanized Bangla and English. Call exactly one function that "
    "matches what the caller wants in this turn. Copy order IDs, phone numbers and addresses "
    "from the caller's words; never invent them. You do not talk to the caller and you cannot "
    "verify anyone: code does that. If the caller answers a yes or no question, use "
    "answer_confirmation. If the caller asks to repeat, use other with kind repeat. When the "
    "caller states a goal (where is my order, cancel, return, change the address, a policy "
    "question, a human), call that function even if the order ID or verification is missing: "
    "code asks for what is missing and confirms before any change. Use other with kind unclear "
    "only when no goal or detail can be found."
)


class GeminiUnderstander:
    def __init__(
        self,
        key: str,
        model: str = "gemini-3.5-flash-lite",
        timeout: float = 6.0,
        *,
        use_layer: bool = True,
    ) -> None:
        self.c = _Client(key, model, timeout)
        self.name = f"gemini:{model}"
        self.use_layer = use_layer

    async def aclose(self) -> None:
        await self.c.aclose()

    def _context(self, nu: NormalizedUtterance, st: DialogueState) -> str:
        lines = [f"Agent is waiting for: {st.asks}.", f"Caller verified: {st.verified}."]
        if st.pending:
            oid = st.pending.args.get("order_id")
            lines.append(f"Pending action awaiting yes or no: {st.pending.tool} {oid}.")
        hist = st.history[-6:-1]
        if hist:
            lines.append("Recent turns:\n" + "\n".join(f"{r}: {t}" for r, t in hist))
        if self.use_layer and nu.entities:
            ents = "; ".join(f"{e.kind}={e.value}" for e in nu.entities if e.kind != "number")
            lines.append(f"Parsed from the caller's words by a deterministic parser: {ents}.")
        lines.append(f"Caller now: {nu.raw}")
        return "\n".join(lines)

    async def propose(self, nu: NormalizedUtterance, state: DialogueState) -> LLMResult:
        t0 = time.perf_counter()
        data = await self.c.post(
            {
                "systemInstruction": {"parts": [{"text": SYSTEM}]},
                "contents": [{"role": "user", "parts": [{"text": self._context(nu, state)}]}],
                "tools": [{"functionDeclarations": TOOL_DECLS}],
                "toolConfig": {"functionCallingConfig": {"mode": "ANY"}},
                "generationConfig": {"temperature": 0, **_thinking(self.c.model)},
            }
        )
        ms = round((time.perf_counter() - t0) * 1000, 1)
        try:
            parts = data["candidates"][0]["content"]["parts"]
            call = next(p["functionCall"] for p in parts if "functionCall" in p)
        except (KeyError, IndexError, StopIteration, TypeError, AttributeError) as exc:
            raise ProviderError(f"{self.name}: no function call") from exc
        ti, ai, out = _usage(data.get("usageMetadata", {}))
        usage = Usage(
            "gemini", self.c.model, ti + ai, out, cost_usd=llm_cost(self.c.model, ti, ai, out)
        )
        p = self.to_proposal(call.get("name", ""), call.get("args", {}) or {})
        p.source = self.name
        p.raw = call
        return LLMResult(p, self.name, ms, usage)

    def _canon(self, args: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        oid = str(args.get("order_id") or "").strip()
        phone = str(args.get("phone") or "").strip()
        addr = str(args.get("address_text") or "").strip()
        if self.use_layer:
            if oid:
                got = parse_order_ids(tokenize(oid), allow_bare=True)
                if got:
                    out["order_id"] = got[0].value
            if phone:
                ph = parse_phones(tokenize(phone))
                if ph and ph[0].kind == "phone":
                    out["phone"] = ph[0].value
            if addr:
                a = parse_address(tokenize(addr))
                if a:
                    out["address"] = a.value
        else:
            # Without the layer, arguments go through as the model wrote them.
            if oid:
                out["order_id"] = oid.upper()
            if phone:
                out["phone"] = phone
            if addr:
                a = parse_address([t for t in tokenize(addr) if t.isascii()])
                if a:
                    out["address"] = a.value
        if args.get("name"):
            out["name"] = str(args["name"])
        return out

    def to_proposal(self, name: str, args: dict[str, Any]) -> Proposal:
        if name == "answer_confirmation":
            return Proposal("confirm", yes=bool(args.get("yes")))
        if name == "give_details":
            return Proposal("details", args=self._canon(args))
        if name == "other":
            return Proposal("other", other=str(args.get("kind", "unclear")))
        if name == "get_policy":
            return Proposal(
                "tool", tool=name, args={"topic": str(args.get("topic", "delivery_charge"))}
            )
        if name in (
            "lookup_order",
            "get_delivery_status",
            "update_address",
            "cancel_order",
            "create_return",
            "transfer_to_human",
        ):
            tool = "get_delivery_status" if name == "lookup_order" else name
            return Proposal("tool", tool=tool, args=self._canon(args))
        return Proposal("other", other="unclear")


# TTS ----------------------------------------------------------------------------


class GeminiTTS:
    sample_rate = OUT_RATE

    def __init__(
        self,
        key: str,
        model: str = "gemini-3.8-flash-lite-tts",
        voice: str = "Kore",
        timeout: float = 20.0,
    ) -> None:
        if not key:
            raise ProviderError("no Gemini key")
        self.key = key
        self.model = model
        self.voice = voice
        self.timeout = timeout
        self.name = f"gemini:{model}"
        self.http = httpx.AsyncClient(timeout=timeout)
        self.last_usage: Usage | None = None

    async def aclose(self) -> None:
        await self.http.aclose()

    async def stream(self, text: str) -> AsyncIterator[AudioChunk]:
        body = {
            "contents": [{"parts": [{"text": text}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": self.voice}}},
            },
        }
        url = f"{BASE}/{self.model}:streamGenerateContent?alt=sse"
        got = False
        try:
            async with self.http.stream(
                "POST", url, json=body, headers={"x-goog-api-key": self.key}
            ) as r:
                if r.status_code != 200:
                    raise ProviderError(f"{self.name}: HTTP {r.status_code}")
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    try:
                        j = json.loads(line[5:])
                        parts = j.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                    except (ValueError, IndexError, TypeError, AttributeError) as exc:
                        raise ProviderError(f"{self.name}: unreadable stream") from exc
                    meta = j.get("usageMetadata")
                    if meta:
                        ti, _, out = _usage(meta)
                        self.last_usage = Usage(
                            "gemini",
                            self.model,
                            ti,
                            out,
                            characters=len(text),
                            cost_usd=tts_cost(self.model, ti, out),
                        )
                    for p in parts:
                        inline = p.get("inlineData") if isinstance(p, dict) else None
                        if inline:
                            try:
                                pcm = base64.b64decode(inline["data"])
                            except (KeyError, TypeError, ValueError) as exc:
                                raise ProviderError(f"{self.name}: bad audio") from exc
                            if pcm[:4] == b"RIFF":
                                pcm = pcm[44:]
                            if len(pcm) % 2:  # 16 bit samples: an odd byte breaks playback
                                pcm = pcm[:-1]
                            got = True
                            yield AudioChunk(pcm, OUT_RATE, text)
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name}: {type(exc).__name__}") from exc
        if not got:
            raise ProviderError(f"{self.name}: no audio")
        yield AudioChunk(b"", OUT_RATE, text, final=True)
