// Usage: build fake-mic.wav next to this file (4 s of silence, data/audio/tierA/a000.wav,
// then 8 s of silence, 16 kHz mono 16 bit), start the server, then run
//   PW_CORE=<path to playwright-core> PW_CHROME=<chromium or headless shell exe> node scripts/fake_mic_call.cjs
// The microphone button needs live speech to text since 9d67a32, so run it against a
// server with live mode on, or at commit 4106582 or earlier as recorded in evidence/probes.
// Microphone call with Chromium's fake audio device: the WAV plays as the caller's mic.
// Measures, in the browser: speech onset in captured audio, arrival of the server's stop
// event, and when the page actually stops the agent's audio sources.
const { chromium } = require(process.env.PW_CORE);
const path = require("path");

const URL = process.env.TP_URL || "http://127.0.0.1:8765/";
const WAV = path.join(__dirname, "fake-mic.wav");
const OUT = process.env.TP_SHOT || path.join(__dirname, "fake-mic.png");

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.PW_CHROME,
    args: [
      "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream",
      `--use-file-for-fake-audio-capture=${WAV}`,
      "--autoplay-policy=no-user-gesture-required",
    ],
  });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  await page.addInitScript(() => {
    const log = (window.__tp = { t0: performance.now(), ev: [], stops: [], onset: null, levels: 0 });
    const origStop = AudioBufferSourceNode.prototype.stop;
    AudioBufferSourceNode.prototype.stop = function (...a) {
      log.stops.push(performance.now());
      return origStop.apply(this, a);
    };
    const WS = window.WebSocket;
    window.WebSocket = function (...a) {
      const ws = new WS(...a);
      ws.addEventListener("message", (m) => {
        if (typeof m.data !== "string") return;
        try {
          const e = JSON.parse(m.data);
          log.ev.push({ t: performance.now(), type: e.type, phase: e.phase, state: e.state, text: e.text, id: e.id, error: e.error });
        } catch {}
      });
      return ws;
    };
    window.WebSocket.prototype = WS.prototype;
    Object.assign(window.WebSocket, { OPEN: WS.OPEN, CLOSED: WS.CLOSED, CONNECTING: WS.CONNECTING, CLOSING: WS.CLOSING });
    const AWN = window.AudioWorkletNode;
    window.AudioWorkletNode = function (...a) {
      const node = new AWN(...a);
      node.port.addEventListener("message", (e) => {
        const s = new Int16Array(e.data);
        let sum = 0;
        for (let i = 0; i < s.length; i++) sum += (s[i] / 32768) ** 2;
        const db = 10 * Math.log10(sum / s.length + 1e-10);
        log.levels++;
        if (log.onset === null && db > -45) log.onset = performance.now();
      });
      return node;
    };
    window.AudioWorkletNode.prototype = AWN.prototype;
  });
  await page.goto(URL);
  await page.getByRole("button", { name: "Call with microphone" }).click();
  await page.waitForTimeout(19000);
  await page.screenshot({ path: OUT });
  const r = await page.evaluate(() => window.__tp);
  await page.getByRole("button", { name: /End call/ }).click().catch(() => {});
  await page.waitForTimeout(1200);
  const after = await page.evaluate(() => window.__tp.ev.slice(-3));
  await browser.close();

  const rel = (t) => (t === null || t === undefined ? null : Math.round(t - r.t0));
  const stopEv = r.ev.find((e) => e.type === "stop");
  const firstStopCall = stopEv ? r.stops.find((t) => t >= stopEv.t) : undefined;
  console.log(JSON.stringify({
    audio_frames_sent: r.levels,
    speech_onset_ms: rel(r.onset),
    stop_event_ms: rel(stopEv && stopEv.t),
    sources_stopped_ms: rel(firstStopCall),
    onset_to_stop_event_ms: stopEv && r.onset ? Math.round(stopEv.t - r.onset) : null,
    stop_event_to_source_stop_ms: stopEv && firstStopCall ? +(firstStopCall - stopEv.t).toFixed(2) : null,
    events: r.ev.map((e) => `${rel(e.t)} ${e.type}${e.phase ? ":" + e.phase : ""}${e.state ? ":" + e.state : ""}${e.error ? " " + e.error : ""}${e.text ? " " + String(e.text).slice(0, 40) : ""}`),
    end: after.map((e) => e.type),
  }, null, 1));
})().catch((e) => { console.error(e); process.exit(1); });
