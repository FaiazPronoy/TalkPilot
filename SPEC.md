# TalkPilot specification

## Product

A voice helpline for "Nodi Fashion", a synthetic Dhaka clothing shop that sells through Facebook. A caller speaks Bangla, English or both. TalkPilot says it is an AI assistant, verifies the caller, and then can:

| Intent | Tool | Write | Rule enforced in code |
|---|---|---|---|
| Order status | `lookup_order`, `get_delivery_status` | no | Caller must be verified and own the order |
| Change address | `update_address` | yes | Only before dispatch; new address must parse to a known Dhaka area |
| Cancel | `cancel_order` | yes | Only status `placed` or `packed`; never `dispatched` or later |
| Policy question | `get_policy` | no | Text comes from the shop table, never the model |
| Return | `create_return` | yes | Delivered, inside the 7 day window, item not in the no return category |
| Human | `transfer_to_human` | yes | Always allowed; creates a handoff summary |
| Verify | `verify_customer` | no | Phone plus last 4 digits of the order ID, or phone plus name on the account |
| Prove an order | `verify_order` | no | Before any write: the verified caller says that order's ID. Phone plus name alone can only read |

## Turn contract

Every agent turn returns:

- `text`: what the agent says (Bangla script with common English loanwords, the way a Dhaka agent speaks)
- `asks`: a machine readable label of what the agent is waiting for (`phone`, `order_id`, `confirm`, `address`, `anything_else`, `none`)
- `tool_events`: each tool call with arguments, result and duration
- `state`: dialogue phase and verified customer
- `trace`: per stage timings

## Language layer

Input: raw transcript. Output: `NormalizedUtterance` with the raw text, a normalized concept text, and entities. Each entity keeps `raw` span and `value`. Entity kinds: `phone`, `order_id`, `money`, `number`, `date`, `area`, `address`, `yes`, `no`.

## Write action protocol

1. Model or rule NLU proposes a write tool with arguments.
2. Policy checks verification and preconditions by calling the tool in `dry_run` mode. A refusal is spoken with its reason.
3. Agent reads back the exact change in an easy to hear form and sets `asks=confirm`.
4. Only an explicit yes in the next turn executes it. Anything else cancels the pending action or replaces it.
5. The tool runs with an idempotency key derived from call ID, tool and arguments. A repeat returns the first result.
6. The agent says "done" only from the tool's success result.

## Real-time

- Audio in: 16 kHz mono 16 bit PCM, 20 ms frames over a WebSocket, captured by the browser with echo cancellation and noise suppression on.
- Audio out: 24 kHz mono PCM chunks, played by the browser, which reports playback position.
- End of turn: energy VAD with adaptive noise floor. Silence of 700 ms ends a turn; 1200 ms when the partial looks unfinished (a phone number with fewer than 11 digits, trailing "ar", "mane", "and").
- Barge-in: 240 ms of caller speech while the agent talks stops playback. The agent records how much of its reply was played and stores the heard part only.

## Safety limits (defaults, all configurable)

- Call length 6 min, 40 turns, 3 failed verifications then handoff.
- 10 calls per IP per 10 min on the server.
- Spend cap per call 0.05 USD and per day 1 USD across providers, using the rate table.
- Transcripts stored only when the "Save transcripts" toggle is on. Audio never stored.

## Non goals for v1

Telephony, payments, refunds to cards, multiple shops, dialects other than standard Dhaka Bangla, model training.
