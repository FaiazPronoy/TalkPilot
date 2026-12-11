import type { AgentState } from "./call";

/** What the robot is doing: the agent's state during a call, or the moments around it. */
export type Mood = AgentState | "greeting" | "ended";

/** The helpline robot. Its face follows the call: mouth moves while the agent speaks,
 * ear cups light while the caller speaks, eyes look up while it thinks. */
export function Robot({ mood, className }: { mood: Mood; className?: string }) {
  return (
    <svg viewBox="0 0 320 380" className={`bot ${className ?? ""}`} data-mood={mood} aria-hidden="true">
      <g className="bob">
        <g className="antenna">
          <path d="M160 58 V 26" stroke="var(--bot)" strokeWidth="6" strokeLinecap="round" />
          <circle className="lamp" cx="160" cy="20" r="11" />
        </g>
        <rect x="70" y="56" width="180" height="140" rx="38" fill="var(--bot)" />
        <rect x="90" y="76" width="140" height="100" rx="26" fill="var(--bot-face)" />
        <g className="eyes">
          <ellipse cx="130" cy="116" rx="11" ry="13" fill="var(--bot)" />
          <ellipse cx="190" cy="116" rx="11" ry="13" fill="var(--bot)" />
          <g className="glints">
            <circle cx="134" cy="111" r="3.5" fill="var(--bot-face)" />
            <circle cx="194" cy="111" r="3.5" fill="var(--bot-face)" />
          </g>
        </g>
        <circle cx="110" cy="142" r="8" fill="var(--bot-2)" opacity="0.35" />
        <circle cx="210" cy="142" r="8" fill="var(--bot-2)" opacity="0.35" />
        <rect className="mouth" x="146" y="146" width="28" height="14" rx="7" fill="var(--bot-2)" />
        <g className="dots">
          <circle cx="148" cy="153" r="3.5" fill="var(--bot-3)" />
          <circle cx="160" cy="153" r="3.5" fill="var(--bot-3)" />
          <circle cx="172" cy="153" r="3.5" fill="var(--bot-3)" />
        </g>
        <path d="M62 120 C 62 36, 258 36, 258 120" stroke="var(--bot-2)" strokeWidth="8" fill="none" strokeLinecap="round" />
        <rect className="ear" x="48" y="100" width="26" height="50" rx="11" />
        <rect className="ear" x="246" y="100" width="26" height="50" rx="11" />
        <path d="M60 148 C 60 186, 100 186, 130 172" stroke="var(--bot-2)" strokeWidth="5" fill="none" strokeLinecap="round" />
        <circle cx="134" cy="171" r="7" fill="var(--bot-3)" />
        <rect x="146" y="196" width="28" height="16" fill="var(--bot)" />
        <rect x="92" y="208" width="136" height="120" rx="30" fill="var(--bot)" />
        <rect x="114" y="230" width="92" height="56" rx="14" fill="var(--bot-face)" />
        <g className="bars">
          <rect x="126" y="244" width="10" height="28" rx="5" fill="var(--bot-2)" />
          <rect x="142" y="244" width="10" height="28" rx="5" fill="var(--bot-3)" />
          <rect x="158" y="244" width="10" height="28" rx="5" fill="var(--bot)" />
          <rect x="174" y="244" width="10" height="28" rx="5" fill="var(--bot-2)" />
          <rect x="190" y="244" width="10" height="28" rx="5" fill="var(--bot-3)" />
        </g>
        <rect x="66" y="222" width="24" height="70" rx="12" fill="var(--bot)" />
        <circle cx="78" cy="294" r="14" fill="var(--bot-3)" />
        <g className="arm">
          <rect x="230" y="222" width="24" height="70" rx="12" fill="var(--bot)" />
          <circle cx="242" cy="294" r="14" fill="var(--bot-3)" />
        </g>
      </g>
      <ellipse className="shadow" cx="160" cy="362" rx="90" ry="10" fill="var(--bot)" />
    </svg>
  );
}

const GREETINGS = [
  "আসসালামু আলাইকুম, আমি টকপাইলট",
  "জি, বলুন, কী সাহায্য করতে পারি?",
  "অর্ডার কোথায় আছে, আমি দেখে দিই",
  "ক্যানসেল করতে চাইলে 'হ্যাঁ' বলবেন",
];

const MOOD_LINE: Partial<Record<Mood, string>> = {
  listening: "জি, বলুন",
  hearing: "শুনছি",
  thinking: "এক মিনিট, দেখছি",
  ended: "কল শেষ, ধন্যবাদ",
};

function clip(text: string, max = 70): string {
  return text.length <= max ? text : `${text.slice(0, max).replace(/\s+\S*$/, "")} ...`;
}

/** The robot at the head of the instruments column, with what it is saying in a bubble. */
export function RobotStage({ mood, lastAgentLine }: { mood: Mood; lastAgentLine: string | null }) {
  const line = mood === "speaking" && lastAgentLine ? clip(lastAgentLine) : MOOD_LINE[mood];
  return (
    <div className="stage" aria-hidden="true">
      <div className="say-box">
        {mood === "greeting" ? (
          GREETINGS.map((g) => (
            <div key={g} className="bubble cycle">
              {g}
            </div>
          ))
        ) : line ? (
          <div key={`${mood}:${line}`} className={`bubble now ${mood}`}>
            {line}
          </div>
        ) : null}
      </div>
      <div className="stage-bot">
        <div className="stage-disc" />
        <Robot mood={mood} />
      </div>
    </div>
  );
}

type Floater = { x: number; y: number; s: number; rot: number; dur: number; delay: number; kind: number; tone: number };

function seeded(): Floater[] {
  let seed = 7;
  const r = () => (seed = (seed * 9301 + 49297) % 233280) / 233280;
  return Array.from({ length: 34 }, (_, i) => ({
    x: Math.round(r() * 1400),
    y: Math.round(r() * 900),
    s: 0.7 + r() * 0.8,
    rot: Math.round(r() * 30 - 15),
    dur: 14 + r() * 16,
    delay: -r() * 30,
    kind: i % 4,
    tone: i % 3,
  }));
}

const FLOATERS = seeded();
const TONES = ["var(--indigo)", "var(--madder)", "var(--turmeric)"];

function Shape({ kind, c }: { kind: number; c: string }) {
  if (kind === 0)
    return (
      <>
        <path
          d="M0 0 h34 a8 8 0 0 1 8 8 v16 a8 8 0 0 1 -8 8 h-20 l-10 9 v-9 h-4 a8 8 0 0 1 -8 -8 v-16 a8 8 0 0 1 8 -8z"
          fill="none"
          stroke={c}
          strokeWidth="2.5"
        />
        <circle cx="12" cy="16" r="2.5" fill={c} />
        <circle cx="21" cy="16" r="2.5" fill={c} />
        <circle cx="30" cy="16" r="2.5" fill={c} />
      </>
    );
  if (kind === 1)
    return (
      <g fill={c}>
        <rect x="0" y="10" width="5" height="12" rx="2.5" />
        <rect x="9" y="2" width="5" height="28" rx="2.5" />
        <rect x="18" y="7" width="5" height="18" rx="2.5" />
        <rect x="27" y="0" width="5" height="32" rx="2.5" />
        <rect x="36" y="11" width="5" height="10" rx="2.5" />
      </g>
    );
  if (kind === 2)
    return (
      <path
        d="M8 2 q -8 2 -6 12 q 6 14 20 20 q 10 2 12 -6 l -8 -6 l -5 4 q -8 -4 -12 -12 l 4 -5z"
        fill="none"
        stroke={c}
        strokeWidth="2.5"
        strokeLinejoin="round"
      />
    );
  return <path d="M0 16 q 8 -14 16 0 t 16 0 t 16 0" fill="none" stroke={c} strokeWidth="2.5" strokeLinecap="round" />;
}

/** Speech bubbles, sound bars and phones drifting up behind the cards. */
export function Floaters() {
  return (
    <div className="floaters" aria-hidden="true">
      <svg viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">
        {FLOATERS.map((f, i) => (
          <g key={i} transform={`translate(${f.x} ${f.y}) scale(${f.s.toFixed(2)}) rotate(${f.rot})`}>
            <g className="fl" style={{ animationDuration: `${f.dur.toFixed(1)}s`, animationDelay: `${f.delay.toFixed(1)}s` }}>
              <Shape kind={f.kind} c={TONES[f.tone]} />
            </g>
          </g>
        ))}
      </svg>
    </div>
  );
}
