import { useEffect, useState } from "react";
import { api, type Config } from "./api";
import { BenchView } from "./BenchView";
import { CallView } from "./CallView";
import { savedTheme, storeTheme, type Theme } from "./theme";

export function Spinner({ label }: { label?: string }) {
  return <span className="spinner" role="status" aria-label={label ?? "Loading"} />;
}

export function Mark() {
  return (
    <svg width="26" height="26" viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="6" fill="#EEEEE8" />
      <rect x="0" y="9" width="32" height="5" fill="#A6343C" />
      <rect x="9" y="0" width="5" height="32" fill="#2C3577" />
      <rect x="9" y="9" width="5" height="5" fill="#D49A1B" />
      <rect x="0" y="22" width="32" height="2" fill="#2C3577" opacity="0.5" />
      <rect x="22" y="0" width="2" height="32" fill="#A6343C" opacity="0.5" />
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
      <div className="weave" aria-hidden="true" />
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
