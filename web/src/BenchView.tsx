import { AlertTriangle, BarChart3 } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type BenchEntry } from "./api";
import { Spinner } from "./App";

type Rate = { num: number; den: number; rate: number | null } | null | undefined;
type Dist = { n: number; p50: number | null; p95?: number | null; p90?: number | null; max: number | null } | null | undefined;

const pct = (r: Rate) => (r && r.rate !== null ? `${(r.rate * 100).toFixed(1)}%` : "n/a");
const frac = (r: Rate) => (r ? `${r.num}/${r.den}` : "");
const ms = (d: Dist) => (d && d.p50 !== null ? `${Math.round(d.p50)}` : "n/a");
const msTail = (d: Dist) => {
  if (!d) return "n/a";
  const tail = d.p95 ?? d.p90;
  return tail !== null && tail !== undefined ? `${Math.round(tail)}` : "n/a";
};

function TextTable({ text }: { text: Record<string, any> }) {
  const names = Object.keys(text).filter((k) => text[k] && typeof text[k] === "object" && "task_success" in text[k]);
  if (!names.length) return null;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Configuration</th>
            <th className="num">Task success</th>
            <th className="num">Wrong action</th>
            <th className="num">Correct tool</th>
            <th className="num">Correct args</th>
            <th className="num">Unneeded confirm</th>
            <th className="num">Handoff right</th>
            <th className="num">Scenarios</th>
          </tr>
        </thead>
        <tbody>
          {names.map((n) => {
            const t = text[n];
            return (
              <tr key={n}>
                <td>{n.replace(/_/g, " ")}</td>
                <td className="num" title={frac(t.task_success)}>{pct(t.task_success)}</td>
                <td className="num" title={frac(t.wrong_action)}>{pct(t.wrong_action)}</td>
                <td className="num">{pct(t.correct_tool)}</td>
                <td className="num">{pct(t.correct_args)}</td>
                <td className="num">{pct(t.unnecessary_confirmation)}</td>
                <td className="num">{pct(t.handoff_correct)}</td>
                <td className="num">{t.scenarios ?? t.scenarios_run}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function CategoryTable({ cats }: { cats: Record<string, { n: number; success: Rate; wrong_action: Rate }> }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr><th>Category</th><th className="num">n</th><th className="num">Success</th><th className="num">Wrong action</th></tr>
        </thead>
        <tbody>
          {Object.entries(cats).map(([c, v]) => (
            <tr key={c}>
              <td>{c.replace(/_/g, " ")}</td>
              <td className="num">{v.n}</td>
              <td className="num">{pct(v.success)}</td>
              <td className="num">{pct(v.wrong_action)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SpeechTable({ sp }: { sp: Record<string, any> }) {
  const e = (ea: Record<string, any>, k: string) => (ea?.[k] ? `${ea[k].hit}/${ea[k].n}` : "n/a");
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Provider, condition</th><th className="num">Clips</th><th className="num">WER</th><th className="num">CER</th>
            <th className="num">Concept WER</th><th className="num">Switch points</th><th className="num">Phone</th>
            <th className="num">Order ID</th><th className="num">p50 ms</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(sp).map(([k, v]) => (
            <tr key={k}>
              <td className="mono small">{k}</td>
              <td className="num">{v.clips}</td>
              <td className="num">{v.wer ?? "n/a"}</td>
              <td className="num">{v.cer ?? "n/a"}</td>
              <td className="num">{v.concept_wer ?? "n/a"}</td>
              <td className="num">{v.switch_point_accuracy ?? "n/a"}</td>
              <td className="num">{e(v.entity_accuracy, "phone")}</td>
              <td className="num">{e(v.entity_accuracy, "order_id")}</td>
              <td className="num">{ms(v.latency_ms)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Run({ entry }: { entry: BenchEntry }) {
  const m = entry.meta ?? {};
  const s = entry.summary ?? {};
  const text = s.text ?? (s.llm ? Object.fromEntries(Object.entries(s.llm).filter(([k]) => k !== "scenarios")) : null);
  const firstText = text ? (Object.values(text)[0] as any) : null;
  const rt = s.realtime;
  const speech = s.speech ?? s.speech_from_cached_live_transcripts;
  const withLayer = s.text?.rule_with_language_layer;
  const without = s.text?.rule_without_language_layer;

  return (
    <div className="bench">
      <p className="meta-line">
        {m.suite} suite, seed <span className="mono">{m.seed}</span>, {m.date}, commit <span className="mono">{String(m.commit ?? "").slice(0, 10)}</span>
        {m.dirty ? " (uncommitted changes)" : ""}, {m.machine?.os}, {m.machine?.cores} cores. All data synthetic.
      </p>

      {withLayer && without && (
        <div className="stats">
          <div className="stat"><div className="v">{pct(withLayer.task_success)}</div><div className="l">Task success with the Banglish layer</div></div>
          <div className="stat"><div className="v">{pct(without.task_success)}</div><div className="l">Task success without it</div></div>
          <div className="stat"><div className="v">{pct(withLayer.wrong_action)}</div><div className="l">Calls with a wrong write action</div></div>
          {rt && <div className="stat"><div className="v">{ms(rt.end_of_turn_delay_ms)}<span className="small"> ms</span></div><div className="l">End of turn delay, median</div></div>}
          {rt && <div className="stat"><div className="v">{ms(rt.barge_in_stop_ms)}<span className="small"> ms</span></div><div className="l">Barge-in stop time, median</div></div>}
        </div>
      )}

      {text && (
        <section className="card">
          <header><h2>Task suite</h2></header>
          <div className="body stack" style={{ gap: 12 }}>
            <TextTable text={text} />
            {firstText?.by_category && <CategoryTable cats={firstText.by_category} />}
            {s.text && (
              <p className="caveat">
                The offline suite uses a rule based understander and a simulated caller that share vocabulary. It measures the
                policy, tools and the language layer, not how people speak in the wild.
              </p>
            )}
          </div>
        </section>
      )}

      {rt && (
        <section className="card">
          <header><h2>Real time</h2><div className="spacer" /><span className="small subtle">{rt.audio_source}, {rt.clips} clips</span></header>
          <div className="body">
            <div className="table-wrap">
              <table>
                <thead><tr><th>Metric</th><th className="num">p50</th><th className="num">tail</th></tr></thead>
                <tbody>
                  <tr><td>End of turn delay (ms)</td><td className="num">{ms(rt.end_of_turn_delay_ms)}</td><td className="num">{msTail(rt.end_of_turn_delay_ms)}</td></tr>
                  <tr><td>Barge-in stop (ms)</td><td className="num">{ms(rt.barge_in_stop_ms)}</td><td className="num">{msTail(rt.barge_in_stop_ms)}</td></tr>
                  <tr><td>First audio, mock providers (ms)</td><td className="num">{ms(rt.time_to_first_audio_ms_mock_providers)}</td><td className="num">{msTail(rt.time_to_first_audio_ms_mock_providers)}</td></tr>
                  <tr><td>False cut-offs with a 500 ms pause</td><td className="num">{pct(rt.false_cut_offs_with_500ms_pause)}</td><td /></tr>
                  {Object.entries(rt.false_interruptions ?? {}).map(([k, v]) => (
                    <tr key={k}><td>False interruption: {k.replace(/_/g, " ")}</td><td className="num">{pct(v as Rate)}</td><td /></tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="caveat" style={{ marginTop: 12 }}>{rt.note}</p>
          </div>
        </section>
      )}

      {speech && Object.keys(speech).length > 0 && (
        <section className="card">
          <header><h2>Speech recognition</h2></header>
          <div className="body"><SpeechTable sp={speech} /></div>
        </section>
      )}

      {s.tts && (
        <section className="card">
          <header><h2>Voice (TTS)</h2></header>
          <div className="body table-wrap">
            <table>
              <thead><tr><th>Model</th><th className="num">Lines</th><th className="num">Failures</th><th className="num">First audio p50</th><th className="num">Complete p50</th></tr></thead>
              <tbody>
                {Object.entries(s.tts).map(([k, v]: [string, any]) => (
                  <tr key={k}><td className="mono small">{k}</td><td className="num">{v.lines}</td><td className="num">{v.failures}</td><td className="num">{ms(v.first_audio_ms)}</td><td className="num">{ms(v.complete_ms)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {s.e2e && (
        <section className="card">
          <header><h2>End to end</h2></header>
          <div className="body table-wrap">
            <table>
              <thead><tr><th>Stage</th><th className="num">p50 ms</th><th className="num">tail ms</th></tr></thead>
              <tbody>
                {(["stt_ms", "llm_ms", "tts_first_ms", "total_after_end_of_turn_ms"] as const).map((k) => (
                  <tr key={k}><td>{k.replace(/_ms$/, "").replace(/_/g, " ")}</td><td className="num">{ms(s.e2e[k])}</td><td className="num">{msTail(s.e2e[k])}</td></tr>
                ))}
              </tbody>
            </table>
            <p className="caveat" style={{ marginTop: 12 }}>{s.e2e.note}</p>
          </div>
        </section>
      )}

      {s.cost && s.cost.estimated_usd !== undefined && (
        <p className="meta-line">
          Estimated cost <span className="mono">${s.cost.estimated_usd}</span> at list prices read {s.cost.rates_date}. {s.cost.note}
        </p>
      )}
    </div>
  );
}

export function BenchView() {
  const [runs, setRuns] = useState<BenchEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pick, setPick] = useState(0);

  useEffect(() => {
    api.bench().then(setRuns, (e: Error) => setError(e.message));
  }, []);

  if (error) {
    return (
      <div className="notice bad" role="alert">
        <AlertTriangle size={16} />
        <div><b>Could not load benchmark results.</b>{error}</div>
      </div>
    );
  }
  if (!runs) {
    return <div className="small muted" style={{ display: "flex", gap: 8, alignItems: "center" }}><Spinner /> Loading results</div>;
  }
  if (runs.length === 0) {
    return (
      <div className="card">
        <div className="empty">
          <BarChart3 size={32} />
          <h3>No benchmark results yet</h3>
          <p className="small">Run <span className="mono">talkpilot bench</span>. It needs no key and writes evidence/bench/offline-seed42.json.</p>
        </div>
      </div>
    );
  }
  return (
    <div className="bench">
      <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
        <h1 style={{ fontSize: 22, margin: 0, fontWeight: 600 }}>TalkPilotBench</h1>
        <label className="small muted" htmlFor="run">Result file</label>
        <select id="run" className="select mono" value={pick} onChange={(e) => setPick(Number(e.target.value))}>
          {runs.map((r, i) => <option key={r.name} value={i}>{r.name}</option>)}
        </select>
      </div>
      <Run entry={runs[pick]} />
    </div>
  );
}
