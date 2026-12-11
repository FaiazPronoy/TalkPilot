import { useEffect, useState } from "react";
import { api, type Config } from "./api";
import { BenchView } from "./BenchView";
import { CallView } from "./CallView";
import { Floaters } from "./Robot";
import { savedTheme, storeTheme, type Theme } from "./theme";

export function Spinner({ label }: { label?: string }) {
  return <span className="spinner" role="status" aria-label={label ?? "Loading"} />;
}

export function Mark() {
  return (
    <svg width="28" height="28" viewBox="0 0 32 32" aria-hidden="true">
      <path d="M16 6 V 3" stroke="#F2A71B" strokeWidth="2" strokeLinecap="round" />
      <circle cx="16" cy="3" r="2.2" fill="#F2A71B" />
      <rect x="4" y="7" width="24" height="20" rx="7" fill="#FFFFFF" />
      <rect x="7" y="10" width="18" height="14" rx="4.5" fill="#2E43C4" />
      <circle cx="12.5" cy="16" r="2" fill="#FFFFFF" />
      <circle cx="19.5" cy="16" r="2" fill="#FFFFFF" />
      <rect x="13.5" y="19.5" width="5" height="2" rx="1" fill="#FF6B61" />
      <rect x="1" y="13" width="3.5" height="8" rx="1.75" fill="#FF6B61" />
      <rect x="27.5" y="13" width="3.5" height="8" rx="1.75" fill="#FF6B61" />
    </svg>
  );
}

type Tab = "call" | "bench";

export function App() {
  const [tab, setTab] = useState<Tab>(location.hash === "#bench" ? "bench" : "call");
  const [config, setConfig] = useState<Config | null>(null);
  const [configError, setConfigError] = useState<string | null>(null);
  const [theme, setTheme] = useState<Theme>(savedTheme());
  const flip = () => {
    const next: Theme = theme === "dark" ? "light" : "dark";
    storeTheme(next);
    setTheme(next);
  };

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
          <span className="status-text">
            <span className={`dot${config.live_available ? " on" : ""}`} aria-hidden="true" />
            {config.live_available ? "Gemini key found" : config.mode === "mock" ? "Offline mode" : "No key: offline rules"}
          </span>
        )}
      </div>
      <Floaters />
      <main>
        {tab === "call" ? (
          <CallView config={config} configError={configError} />
        ) : (
          <BenchView />
        )}
      </main>
      <footer className="foot">
        <span>Customers and orders here are synthetic. Call audio is never saved.</span>
        <button type="button" className="text-link" onClick={flip}>
          {theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
        </button>
      </footer>
    </>
  );
}
