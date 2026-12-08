import { useEffect, useState } from "react";
import { api, type Config } from "./api";
import { BenchView } from "./BenchView";
import { CallView } from "./CallView";

export function Spinner({ label }: { label?: string }) {
  return <span className="spinner" role="status" aria-label={label ?? "Loading"} />;
}

export function Mark() {
  return (
    <svg width="26" height="26" viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="#1C1B18" />
      <path d="M9 20c2-6 4-9 7-9s5 3 7 9" fill="none" stroke="#C2410C" strokeWidth="2.5" strokeLinecap="round" />
      <circle cx="16" cy="22" r="2" fill="#F3EFE6" />
    </svg>
  );
}

type Tab = "call" | "bench";

export function App() {
  const [tab, setTab] = useState<Tab>(location.hash === "#bench" ? "bench" : "call");
  const [config, setConfig] = useState<Config | null>(null);
  const [configError, setConfigError] = useState<string | null>(null);

  useEffect(() => {
    api.config().then(setConfig, (e: Error) => setConfigError(e.message));
  }, []);

  const go = (t: Tab) => {
    setTab(t);
    history.replaceState(null, "", t === "bench" ? "#bench" : "#");
  };

  return (
    <>
      <div className="top">
        <div className="brand">
          <Mark />
          TalkPilot
        </div>
        <div className="tabs" role="tablist" aria-label="Views">
          <button className="tab" role="tab" aria-selected={tab === "call"} onClick={() => go("call")}>
            Call
          </button>
          <button className="tab" role="tab" aria-selected={tab === "bench"} onClick={() => go("bench")}>
            TalkPilotBench
          </button>
        </div>
        <div className="spacer" />
        {config && (
          <span className={`pill ${config.live_available ? "live" : ""}`}>
            <span className="dot" />
            {config.live_available ? "Gemini key found" : "No key: mock voice"}
          </span>
        )}
        <span className="pill">Synthetic shop data</span>
      </div>
      <main>
        {tab === "call" ? (
          <CallView config={config} configError={configError} />
        ) : (
          <BenchView />
        )}
      </main>
    </>
  );
}
