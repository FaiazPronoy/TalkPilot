# Decisions

Each entry: date, decision, reason, what would change it.

## D1. Own asyncio pipeline instead of Pipecat or LiveKit Agents (8 Dec 2026)
The recommended stack names Pipecat or LiveKit. TalkPilot uses its own small pipeline (`talkpilot/realtime`). Reasons: the Banglish work sits between STT and the LLM, where a framework adds little; Pipecat's WebRTC extra brings aiortc, PyAV and OpenCV to a drive with 5 GB free; LiveKit needs a server or an account; and a plain asyncio loop lets every timing test run in pytest with a virtual clock. Revisit when TalkPilot needs telephony or mobile networks, where Pipecat's transports earn their weight.

## D2. Browser WebRTC audio capture, WebSocket transport (8 Dec 2026)
The browser's WebRTC audio stack does echo cancellation and noise suppression (`getUserMedia` constraints); frames travel over a WebSocket rather than an RTP peer connection. Cost: no jitter buffer or congestion control, fine on localhost and broadband, weak on mobile data. The transport sits behind one class so an aiortc transport can replace it.

## D3. The model proposes, code decides (8 Dec 2026)
The provider probe showed a model calling `cancel_order` on the first turn without verification. So the LLM only proposes a dialogue act or tool call. Verification, preconditions, confirmation and idempotency are checked by the policy layer and again inside each tool.

## D4. Replies come from templates filled by tool results (8 Dec 2026)
Free text from the model could state a wrong price or claim success. Agent replies are Banglish templates filled only from tool results and parsed entities. The model never writes the spoken reply. Cost: less varied phrasing. Benefit: zero invented facts by construction and lower latency.

## D5. Gemini as the only live vendor (8 Dec 2026)
It is the only key available. Using the owner's existing Gemini key was covered by the owner's blanket permission for this run (8 Dec 2026). Adapters for others are interfaces only until keys exist. The comparison compares Gemini models, and says so.

## D6. Synthetic speech only (8 Dec 2026)
Tier A audio is Gemini TTS output, labelled synthetic in every file and table. Tier B tooling (consent form, recorder, metadata, withdrawal) exists but no recording happened. On 17 Dec 2026 the owner dropped Tier B.

## D7. Agent speech in Bangla script with English loanwords spelled in Bangla (8 Dec 2026)
"অর্ডার", "ক্যানসেল", "ডেলিভারি". This is how Dhaka agents speak and what Bangla TTS voices read best. Caller side handles all three scripts.

## D8. Licence (8 Dec 2026, settled 17 Dec 2026)
The prompt reserves this for the owner. On 17 Dec 2026 the owner chose the same all rights reserved licence as their other public projects (`LICENSE`): read and run, nothing more without written permission.

## D9. Synthetic phone numbers use the 011 prefix (8 Dec 2026)
011 was Citycell's prefix; the operator shut down in 2016, so generated numbers cannot ring a real subscriber. The parsers accept every 01[1-9] prefix.

## D10. Speculative STT at 300 ms of silence (8 Dec 2026)
Transcription starts before the 700 ms end of turn and is kept if the caller stays quiet. Cost: some wasted STT calls when the caller resumes. Revisit if STT is billed per request and calls get expensive.

## D11. A bare action word asks before acting (8 Dec 2026)
An interrupted fragment such as "রিটার্ন" could be a policy question or a request. The agent asks which, instead of starting a write flow.

## D12. Consent to a write needs a yes word the parser sees (8 Dec 2026)
The live benchmark showed Gemini reading "kore felen" (just do it) as yes. The policy now ignores a model's yes unless the deterministic layer finds an explicit yes and no "no". Cost: a caller who only says "do it" is asked again.

## D13. Per call spend gate inside every provider chain (8 Dec 2026)
Paid links are skipped once a call reaches its cap (default 0.05 USD, and never above what is left of the 1 USD daily cap). The call falls through to the offline links or a handoff. Costs are estimates at list prices, labelled as such.

## D14. Writes need the order ID, and failed checks count per phone (9 Dec 2026)
A phone number and a first name are easy for someone else to know. They still let a caller hear order status, but a cancel, address change or return now needs the caller to say that order's ID during the call (`verify_order`). Wrong verification answers are counted per phone number for 30 minutes across calls, so calling again does not reset the three attempts. Cost: a caller who verified by name is asked for the order ID once before a write, and someone who knows a customer's number can lock that number for 30 minutes; the agent then hands the caller to a person.

## D15. Only order IDs the caller said count as proof (10 Dec 2026)
An order ID that only appears in the model's function arguments can be copied from the agent's own earlier replies, so it neither verifies the caller nor unlocks a write. Verification by order ID and the write check (D14) use only IDs the parser found in the caller's words. Cost: if the parser misses an ID the model understood, the caller is asked for it again.
