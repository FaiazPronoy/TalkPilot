// Captures microphone audio, downsamples to 16 kHz and posts 20 ms Int16 frames.
class Capture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 16000;
    this.acc = 0;
    this.sum = 0;
    this.n = 0;
    this.frame = new Int16Array(320);
    this.pos = 0;
  }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    for (let i = 0; i < ch.length; i++) {
      this.sum += ch[i];
      this.n += 1;
      this.acc += 1;
      if (this.acc >= this.ratio) {
        this.acc -= this.ratio;
        const v = Math.max(-1, Math.min(1, this.sum / this.n));
        this.sum = 0;
        this.n = 0;
        this.frame[this.pos++] = v < 0 ? v * 0x8000 : v * 0x7fff;
        if (this.pos === 320) {
          this.port.postMessage(this.frame.buffer.slice(0));
          this.pos = 0;
        }
      }
    }
    return true;
  }
}
registerProcessor("talkpilot-capture", Capture);
