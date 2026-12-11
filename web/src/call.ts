// One call: the WebSocket, microphone capture and agent audio playback.

export type AgentState = "idle" | "listening" | "hearing" | "thinking" | "speaking";

export type ServerEvent = { type: string; [k: string]: any };

type Handlers = {
  onEvent: (ev: ServerEvent) => void;
  onLevel: (db: number) => void;
  onClose: (reason: string) => void;
};

export class MicDenied extends Error {}

export class CallClient {
  private ws: WebSocket | null = null;
  private mic: MediaStream | null = null;
  private capCtx: AudioContext | null = null;
  private node: AudioWorkletNode | null = null;
  private play: AudioContext | null = null;
  private nextAt = 0;
  private sources = new Map<number, AudioBufferSourceNode[]>();
  private replyStart = new Map<number, number>();
  private replyQueued = new Map<number, number>();
  private current = 0;
  private stoppedUpTo = 0; // replies cut by barge-in: late chunks of these are dropped
  private timer: number | null = null;
  private ended = false;

  constructor(private h: Handlers) {}

  async open(opts: { live: boolean; storeTranscript: boolean; mic: boolean }): Promise<ServerEvent> {
    // Ask for the microphone first so a denial never leaves a half open call.
    if (opts.mic) {
      if (!navigator.mediaDevices?.getUserMedia) throw new MicDenied("no microphone API");
      try {
        this.mic = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        });
      } catch {
        throw new MicDenied("microphone permission denied");
      }
    }
    this.play = new AudioContext({ sampleRate: 24000 });
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/call`);
    ws.binaryType = "arraybuffer";
    this.ws = ws;
    const hello = await new Promise<ServerEvent>((resolve, reject) => {
      const fail = () => reject(new Error("could not reach the call server"));
      ws.onerror = fail;
      ws.onclose = fail;
      ws.onopen = () =>
        ws.send(JSON.stringify({ type: "start", live: opts.live, store_transcript: opts.storeTranscript }));
      ws.onmessage = (m) => {
        if (typeof m.data !== "string") return;
        const ev = JSON.parse(m.data) as ServerEvent;
        if (ev.type === "hello") resolve(ev);
        else if (ev.type === "error") reject(new Error(String(ev.error)));
      };
    });
    ws.onerror = null;
    ws.onclose = () => this.close("server closed the call");
    ws.onmessage = (m) => this.receive(m.data);
    if (this.mic) await this.startMic();
    this.timer = window.setInterval(() => this.reportPlayback(), 100);
    return hello;
  }

  private async startMic() {
    const ctx = new AudioContext();
    this.capCtx = ctx;
    await ctx.audioWorklet.addModule("/capture-worklet.js");
    const src = ctx.createMediaStreamSource(this.mic!);
    const node = new AudioWorkletNode(ctx, "talkpilot-capture");
    node.port.onmessage = (e: MessageEvent<ArrayBuffer>) => {
      if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(e.data);
      const s = new Int16Array(e.data);
      let sum = 0;
      for (let i = 0; i < s.length; i++) sum += (s[i] / 32768) ** 2;
      this.h.onLevel(10 * Math.log10(sum / s.length + 1e-10));
    };
    src.connect(node);
    this.node = node;
  }

  private receive(data: string | ArrayBuffer) {
    if (typeof data === "string") {
      const ev = JSON.parse(data) as ServerEvent;
      if (ev.type === "stop") this.stopReply(Number(ev.id));
      if (ev.type === "reply") this.current = Number(ev.id);
      this.h.onEvent(ev);
      return;
    }
    const view = new DataView(data);
    const id = view.getUint32(0, true);
    if (id < this.current || id <= this.stoppedUpTo) return; // an older or stopped reply
    this.current = id;
    this.enqueue(id, new Int16Array(data.slice(8)));
  }

  private enqueue(id: number, pcm: Int16Array) {
    const ctx = this.play;
    if (!ctx || pcm.length === 0) return;
    const buf = ctx.createBuffer(1, pcm.length, 24000);
    const ch = buf.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768;
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(ctx.destination);
    const at = Math.max(ctx.currentTime + 0.03, this.nextAt);
    src.start(at);
    this.nextAt = at + buf.duration;
    if (!this.replyStart.has(id)) this.replyStart.set(id, at);
    this.replyQueued.set(id, (this.replyQueued.get(id) ?? 0) + buf.duration * 1000);
    const list = this.sources.get(id) ?? [];
    list.push(src);
    this.sources.set(id, list);
  }

  private stopReply(id: number) {
    this.stoppedUpTo = Math.max(this.stoppedUpTo, id);
    for (const s of this.sources.get(id) ?? []) {
      try {
        s.stop();
      } catch {
        /* already ended */
      }
    }
    this.sources.delete(id);
    this.nextAt = 0;
  }

  private reportPlayback() {
    const ctx = this.play;
    const start = this.replyStart.get(this.current);
    if (!ctx || start === undefined || this.ws?.readyState !== WebSocket.OPEN) return;
    const queued = this.replyQueued.get(this.current) ?? 0;
    const played = Math.min(queued, Math.max(0, (ctx.currentTime - start) * 1000));
    this.ws.send(JSON.stringify({ type: "playback", id: this.current, played_ms: Math.round(played) }));
  }

  sendText(text: string) {
    this.ws?.send(JSON.stringify({ type: "text", text }));
  }

  sendClip(id: string) {
    this.ws?.send(JSON.stringify({ type: "sim_clip", clip: id }));
  }

  /** The server ended the call (handoff or goodbye): stop the microphone at once, let the
   *  last reply finish playing, then close. */
  finish() {
    if (this.ended) return;
    this.node?.disconnect();
    this.node = null;
    this.mic?.getTracks().forEach((t) => t.stop());
    const left = this.play ? Math.max(0, this.nextAt - this.play.currentTime) : 0;
    window.setTimeout(() => this.close(), left * 1000 + 300);
  }

  /** Ask the server to end the call, wait briefly for its summary, then close. */
  hangUp() {
    const ws = this.ws;
    if (this.ended || !ws || ws.readyState !== WebSocket.OPEN) return this.close();
    ws.onclose = () => this.close();
    ws.send(JSON.stringify({ type: "end" }));
    window.setTimeout(() => this.close(), 800);
  }

  close(reason = "call ended") {
    if (this.ended) return;
    this.ended = true;
    if (this.timer) window.clearInterval(this.timer);
    try {
      this.ws?.close();
    } catch {
      /* ignore */
    }
    this.node?.disconnect();
    this.mic?.getTracks().forEach((t) => t.stop());
    void this.capCtx?.close();
    void this.play?.close();
    this.h.onClose(reason);
  }
}
