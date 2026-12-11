import { AlertTriangle, Info, Mic, MicOff, PhoneOff, Send, Volume2, Waves } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, type Config, type Demo } from "./api";
import { Spinner } from "./App";
import { CallClient, MicDenied, type AgentState, type ServerEvent } from "./call";
import { Robot, RobotStage, type Mood } from "./Robot";

type Turn = { key: number; role: "agent" | "caller" | "system" | "tool"; text: string; cut?: boolean; meta?: string; failed?: boolean };
type ToolEv = { tool: string; args: Record<string, unknown>; ok: boolean; code: string; dry_run: boolean; ms: number; turn: number };
type Trace = {
  turn: number; eot_delay_ms: number; stt_ms: number; llm_ms: number; tool_ms: number;
  tts_first_byte_ms: number; total_ms: number; spec_hit: boolean; filler: boolean; extended_wait: boolean;
};
type Phase = "idle" | "connecting" | "active" | "ended";

const STATE_LABEL: Record<AgentState, string> = {
  idle: "Waiting",
  listening: "Listening",
  hearing: "Caller speaking",
  thinking: "Thinking",
  speaking: "Agent speaking",
};

const SEGMENTS: { key: keyof Trace; label: string; color: string }[] = [
  { key: "eot_delay_ms", label: "End of turn", color: "var(--seg-eot)" },
  { key: "stt_ms", label: "STT", color: "var(--seg-stt)" },
  { key: "llm_ms", label: "Understanding", color: "var(--seg-llm)" },
  { key: "tool_ms", label: "Tools", color: "var(--seg-tool)" },
  { key: "tts_first_byte_ms", label: "First audio", color: "var(--seg-tts)" },
];

let keySeq = 0;

export function CallView({ config, configError }: { config: Config | null; configError: string | null }) {
  const [demo, setDemo] = useState<Demo | null>(null);
  const [demoError, setDemoError] = useState<string | null>(null);
  const [phase, setPhase] = useState<Phase>("idle");
  const [pendingMode, setPendingMode] = useState<"mic" | "text" | null>(null);
  const [agent, setAgent] = useState<AgentState>("idle");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [tools, setTools] = useState<ToolEv[]>([]);
  const [traces, setTraces] = useState<Trace[]>([]);
  const [summary, setSummary] = useState<Record<string, any> | null>(null);
  const [errors, setErrors] = useState<string[]>([]);
  const [micDenied, setMicDenied] = useState(false);
  const [connectError, setConnectError] = useState<string | null>(null);
  const [providers, setProviders] = useState<Record<string, string> | null>(null);
  const [level, setLevel] = useState(-90);
  const [live, setLive] = useState(false);
  const [store, setStore] = useState(false);
  const [usingMic, setUsingMic] = useState(false);
  const [text, setText] = useState("");
  const [clipBusy, setClipBusy] = useState<string | null>(null);
  const [resetting, setResetting] = useState(false);
  const client = useRef<CallClient | null>(null);
  const micRef = useRef(false);
  const turnsEnd = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.demo().then(setDemo, (e: Error) => setDemoError(e.message));
    return () => client.current?.close();
  }, []);

  useEffect(() => {
    turnsEnd.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [turns]);

  const push = (t: Omit<Turn, "key">) => setTurns((xs) => [...xs, { ...t, key: ++keySeq }]);

  function onEvent(ev: ServerEvent) {
    switch (ev.type) {
      case "state":
        setAgent(ev.state as AgentState);
        if (ev.state === "thinking" || ev.state === "speaking") setClipBusy(null);
        break;
      case "transcript": {
        const flags = ev.flags ?? {};
        const meta = ev.role === "agent" && flags.understander ? `via ${flags.understander}` : undefined;
        push({ role: ev.role, text: ev.text, meta });
        break;
      }
      case "level":
        if (!micRef.current) setLevel(Number(ev.db));
        break;
      case "tool": {
        const t = ev as unknown as ToolEv;
        setTools((xs) => [...xs, t]);
        push({
          role: "tool",
          text: `${t.tool} ${t.dry_run ? "dry run, waiting for a yes" : t.ok ? "done" : t.code}`,
          meta: `${Math.round(t.ms)} ms`,
          failed: !t.ok && !t.dry_run,
        });
        break;
      }
      case "latency":
        setTraces((xs) => [...xs, ev as unknown as Trace]);
        break;
      case "barge_in":
        setTurns((xs) => {
          const out = [...xs];
          for (let i = out.length - 1; i >= 0; i--) {
            if (out[i].role === "agent") {
              out[i] = { ...out[i], cut: true };
              break;
            }
          }
          return [...out, { key: ++keySeq, role: "system", text: `Caller interrupted. Agent audio stopped in ${Math.round(ev.stop_ms)} ms.` }];
        });
        break;
      case "sim_clip":
        push({ role: "system", text: `Playing synthetic clip ${ev.id} into the line.` });
        break;
      case "handoff":
        setSummary(ev.summary);
        push({ role: "system", text: "Handed to a human agent with a summary." });
        break;
      case "ended":
        setSummary(ev.summary);
        client.current?.finish();
        break;
      case "provider_error":
        setErrors((xs) => [...xs, `${ev.stage}: ${ev.error}`]);
        break;
      case "error":
        setErrors((xs) => [...xs, String(ev.error)]);
        break;
    }
  }

  async function start(mode: "mic" | "text") {
    setPendingMode(mode);
    setPhase("connecting");
    setConnectError(null);
    setMicDenied(false);
    setTurns([]);
    setTools([]);
    setTraces([]);
    setSummary(null);
    setErrors([]);
    setUsingMic(mode === "mic");
    micRef.current = mode === "mic";
    const c = new CallClient({
      onEvent,
      onLevel: (db) => setLevel(db),
      onClose: (reason) => {
        setPhase("ended");
        setAgent("idle");
        setClipBusy(null);
        push({ role: "system", text: reason === "call ended" ? "Call ended." : `Call ended: ${reason}.` });
      },
    });
    client.current = c;
    try {
      const hello = await c.open({ live, storeTranscript: store, mic: mode === "mic" });
      if (mode === "mic" && !hello.live) {
        c.close("live speech is not available now");
        throw new Error("Live speech is not available now (the daily budget may be used up). Use a text call.");
      }
      setProviders(hello.providers);
      setPhase("active");
      setAgent("listening");
    } catch (e) {
      client.current = null;
      setPhase("idle");
      if (e instanceof MicDenied) setMicDenied(true);
      else setConnectError((e as Error).message);
    } finally {
      setPendingMode(null);
    }
  }

  function end() {
    client.current?.hangUp();
    client.current = null;
  }

  function sendText(e: React.FormEvent) {
    e.preventDefault();
    const t = text.trim();
    if (!t || phase !== "active") return;
    client.current?.sendText(t);
    setText("");
  }

  function sendClip(id: string) {
    setClipBusy(id);
    client.current?.sendClip(id);
  }

  async function reset() {
    setResetting(true);
    try {
      await api.reset();
      setDemo(await api.demo());
    } catch (e) {
      setDemoError((e as Error).message);
    } finally {
      setResetting(false);
    }
  }

  const active = phase === "active";
  const mood: Mood = active ? agent : phase === "ended" ? "ended" : "greeting";
  const lastAgentLine = [...turns].reverse().find((t) => t.role === "agent")?.text ?? null;
  // Offline STT only replays the injected clips, so a microphone call needs the live chain.
  const micReady = live && Boolean(config?.live_available);
  const meterPct = Math.max(0, Math.min(100, ((level + 70) / 60) * 100));
  // One fixed scale for every turn: 2 s, or the next half second above the slowest turn.
  const maxTotal = Math.max(2000, Math.ceil(Math.max(0, ...traces.map((t) => t.eot_delay_ms + t.total_ms)) / 500) * 500);

  if (configError) {
    return (
      <div className="card">
        <div className="body">
          <div className="notice bad">
            <AlertTriangle size={16} />
            <div>
              <b>The call server is not reachable.</b>
              Start it with <span className="mono">talkpilot serve</span> and reload this page. ({configError})
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="desk">
      <div className="stack">
        <section className="card" aria-labelledby="line-h">
          <header>
            <h2 id="line-h">Line</h2>
            <div className="spacer" />
            {providers && <span className={`pill ${providers.llm.includes("gemini") ? "live" : ""}`}>{providers.llm.includes("gemini") ? "Live" : "Offline"}</span>}
          </header>
          <div className="body line">
            <div className="disclosure">
              <Info size={15} />
              <span>The agent says it is an AI at the start of every call. All customers and orders are synthetic.</span>
            </div>
            <div className="state-row">
              <div className="orb" data-state={active ? agent : "idle"} aria-hidden="true">
                {agent === "speaking" && active ? <Volume2 size={26} /> : active && usingMic ? <Mic size={26} /> : <Waves size={26} />}
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div className="state-name" aria-live="polite">
                  {phase === "connecting" ? "Connecting" : active ? STATE_LABEL[agent] : phase === "ended" ? "Call ended" : "Not in a call"}
                </div>
                <div className="small muted">{active ? (usingMic ? "Microphone on" : "Text and clips only") : "Start a call to talk to the shop helpline"}</div>
                <div className="meter" aria-label="Input level"><i style={{ width: `${active ? meterPct : 0}%` }} /></div>
              </div>
            </div>

            {micDenied && (
              <div className="notice bad" role="alert">
                <MicOff size={16} />
                <div>
                  <b>Microphone blocked.</b>
                  Allow the microphone in the address bar and try again, or start a text call and use the synthetic clips.
                </div>
              </div>
            )}
            {connectError && (
              <div className="notice bad" role="alert">
                <AlertTriangle size={16} />
                <div>
                  <b>Could not start the call.</b>
                  {connectError === "rate_limited" ? "Too many calls from this browser. Wait a minute." : connectError}
                </div>
              </div>
            )}

            {!active ? (
              <div className="stack" style={{ gap: 10 }}>
                <button
                  className="btn primary big"
                  onClick={() => start("mic")}
                  disabled={phase === "connecting" || !micReady}
                  aria-describedby={micReady ? undefined : "mic-needs-live"}
                >
                  {pendingMode === "mic" ? <Spinner label="Connecting" /> : <Mic size={18} />}
                  Call with microphone
                </button>
                {!micReady && (
                  <p id="mic-needs-live" className="subtle small" style={{ margin: 0 }}>
                    {config?.live_available
                      ? "Speech to text is live only: tick the live box below to call with the microphone."
                      : "Speech to text needs live Gemini (a key and TALKPILOT_MODE live). Without it, use a text call and the clips."}
                  </p>
                )}
                <button className="btn" onClick={() => start("text")} disabled={phase === "connecting"} style={{ minHeight: 44 }}>
                  {pendingMode === "text" ? <Spinner label="Connecting" /> : <Send size={16} />}
                  Text call and clips
                </button>
                <label className="check">
                  <input type="checkbox" checked={live} onChange={(e) => setLive(e.target.checked)} disabled={!config?.live_available} />
                  <span>
                    Use live Gemini voice and understanding
                    <span className="subtle small" style={{ display: "block" }}>
                      {config?.live_available ? "Costs a little per turn; capped per call." : config?.mode === "mock" ? "Off: TALKPILOT_MODE is mock." : "Needs GEMINI_API_KEY in .env."}
                    </span>
                  </span>
                </label>
                <label className="check">
                  <input type="checkbox" checked={store} onChange={(e) => setStore(e.target.checked)} />
                  <span>
                    Save the transcript of this call
                    <span className="subtle small" style={{ display: "block" }}>Off by default. Audio is never saved.</span>
                  </span>
                </label>
              </div>
            ) : (
              <button className="btn end big" onClick={end}>
                <PhoneOff size={18} />
                End call
              </button>
            )}
          </div>
        </section>

        <section className="card" aria-labelledby="cust-h">
          <header>
            <h2 id="cust-h">Test customers</h2>
            <div className="spacer" />
            <button className="btn small" onClick={reset} disabled={resetting || active}>
              {resetting && <Spinner label="Resetting" />}
              Reset shop
            </button>
          </header>
          <div className="body">
            {demoError ? (
              <div className="notice warn"><AlertTriangle size={16} /><div>{demoError}</div></div>
            ) : !demo ? (
              <div className="small muted" style={{ display: "flex", gap: 8, alignItems: "center" }}><Spinner /> Loading</div>
            ) : (
              <ul className="list">
                {demo.customers.map((c) => (
                  <li key={c.order_id} className="cust">
                    <span className="name">{c.name_bn}</span>
                    <span className="pill">{c.status}</span>
                    <span className="mono subtle">{c.phone}</span>
                    <span className="mono subtle">{c.order_id}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        <section className="card" aria-labelledby="clip-h">
          <header>
            <h2 id="clip-h">Synthetic caller clips</h2>
          </header>
          <div className="body">
            {!demo ? (
              <div className="small muted">Loading clips</div>
            ) : demo.clips.length === 0 ? (
              <p className="small muted" style={{ margin: 0 }}>No clips yet. Generate them once with <span className="mono">talkpilot audio</span>.</p>
            ) : (
              <ul className="list scroll">
                {demo.clips.map((c) => (
                  <li key={c.id}>
                    <button className="clip" onClick={() => sendClip(c.id)} disabled={!active || clipBusy !== null} title={active ? "Send this clip as caller audio" : "Start a call first"}>
                      <span className="id mono">{clipBusy === c.id ? <Spinner label="Playing" /> : c.id}</span>
                      <span>{c.text}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>

      <section className="card convo" aria-labelledby="convo-h">
        <header>
          <h2 id="convo-h">Conversation</h2>
          <div className="spacer" />
          {providers && <span className="small subtle mono">{providers.stt} / {providers.tts}</span>}
        </header>
        <div className="turns" aria-live="polite">
          {turns.length === 0 ? (
            <div className="empty">
              <div className="mini">
                <Robot mood="greeting" />
                <span className="hello" lang="bn">জি, বলুন</span>
              </div>
              <h3>No call yet</h3>
              <p className="small">Start a call. Try saying or typing "amar order ta kothay" or "order cancel korte chai", then give a test phone number and order ID from the list.</p>
            </div>
          ) : (
            turns.map((t) => (
              <div key={t.key} className={`turn ${t.role}${t.failed ? " failed" : ""}`}>
                {(t.role === "agent" || t.role === "caller") && (
                  <div className="who">
                    <span className="thread" aria-hidden="true" />
                    {t.role === "agent" ? "TalkPilot (AI)" : "Caller"}
                    {t.meta && <span className="mono">{t.meta}</span>}
                  </div>
                )}
                {t.role === "tool" ? (
                  <div className="say">
                    <span className="check-sq" aria-hidden="true" />
                    <span>{t.text}</span>
                    <span className="subtle">{t.meta}</span>
                  </div>
                ) : (
                  <div className={`say ${t.cut ? "cut" : ""}`}>{t.text}</div>
                )}
              </div>
            ))
          )}
          <div ref={turnsEnd} />
        </div>
        <form className="composer" onSubmit={sendText}>
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={active ? "Type as the caller, in Bangla, English or Banglish" : "Start a call to type"}
            disabled={!active}
            aria-label="Caller message"
            maxLength={500}
          />
          <button className="btn primary" type="submit" disabled={!active || !text.trim()} style={{ minHeight: 44 }}>
            <Send size={16} /> Send
          </button>
        </form>
      </section>

      <div className="stack instruments">
        <RobotStage mood={mood} lastAgentLine={lastAgentLine} />
        {errors.length > 0 && (
          <div className="notice warn" role="alert">
            <AlertTriangle size={16} />
            <div>
              <b>Provider trouble, fallback used</b>
              {errors.slice(-3).map((e, i) => <div key={i} className="mono small">{e}</div>)}
            </div>
          </div>
        )}
        <section className="card" aria-labelledby="tools-h">
          <header><h2 id="tools-h">Tool calls</h2><div className="spacer" /><span className="small subtle">{tools.length}</span></header>
          <div className="body">
            {tools.length === 0 ? (
              <p className="small muted" style={{ margin: 0 }}>Lookups and actions appear here. Writes show a dry run first and run only after the caller says yes.</p>
            ) : (
              <div className="events">
                {tools.map((t, i) => (
                  <div key={i} className="ev">
                    <span className={`tag ${t.dry_run ? "dry" : t.ok ? "ok" : "bad"}`}>{t.dry_run ? "dry run" : t.ok ? "ok" : t.code}</span>
                    <span className="mono">{t.tool}</span>
                    <span className="mono subtle">{Math.round(t.ms)} ms</span>
                    <span className="args mono">{JSON.stringify(t.args)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>

        <section className="card" aria-labelledby="lat-h">
          <header><h2 id="lat-h">Latency per turn</h2></header>
          <div className="body">
            {traces.length === 0 ? (
              <p className="small muted" style={{ margin: 0 }}>Each answered turn shows where the time went, from the caller stopping to the first agent audio.</p>
            ) : (
              <>
                <div className="wf">
                  {traces.map((t) => (
                    <div key={t.turn} className="wf-row">
                      <span className="mono subtle">T{t.turn}</span>
                      <div className="wf-bar" title={SEGMENTS.map((s) => `${s.label} ${Math.round(Number(t[s.key]))} ms`).join(", ")}>
                        {SEGMENTS.map((s) => (
                          <i key={s.key} style={{ width: `${(Number(t[s.key]) / maxTotal) * 100}%`, background: s.color }} />
                        ))}
                      </div>
                      <span className="mono">{Math.round(t.eot_delay_ms + t.total_ms)} ms</span>
                    </div>
                  ))}
                  <div className="wf-scale" aria-hidden="true">
                    <span />
                    <div>
                      <span>0</span>
                      <span>{maxTotal / 2} ms</span>
                      <span>{maxTotal} ms</span>
                    </div>
                    <span />
                  </div>
                </div>
                <div className="legend">
                  {SEGMENTS.map((s) => <span key={s.key}><i style={{ background: s.color }} />{s.label}</span>)}
                </div>
              </>
            )}
          </div>
        </section>

        <section className="card" aria-labelledby="sum-h">
          <header><h2 id="sum-h">Call summary</h2></header>
          <div className="body">
            {!summary ? (
              <p className="small muted" style={{ margin: 0 }}>When the call ends or goes to a human, the summary a human agent would receive shows here.</p>
            ) : (
              <dl className="kv">
                <dt>Intents</dt><dd>{(summary.intents ?? []).join(", ") || "none"}</dd>
                <dt>Verified</dt><dd>{summary.verified ? "yes" : "no"}</dd>
                <dt>Actions</dt><dd className="mono small">{(summary.actions ?? []).length ? JSON.stringify(summary.actions) : "none"}</dd>
                <dt>Remaining</dt><dd>{(summary.remaining ?? []).join(", ") || "nothing"}</dd>
                <dt>Turns</dt><dd className="mono">{summary.turns}</dd>
              </dl>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
