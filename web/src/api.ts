export type Config = {
  mode: string;
  live_available: boolean;
  phrases: number;
  clips: number;
  spend_today_usd: number;
  limits: Record<string, number>;
  [k: string]: unknown;
};

export type Customer = {
  name: string;
  name_bn: string;
  phone: string;
  order_id: string;
  status: string;
};

export type Clip = { id: string; text: string; kind?: string; file: string };

export type Demo = { customers: Customer[]; clips: Clip[] };

export type BenchEntry = {
  name: string;
  meta: Record<string, any>;
  summary: Record<string, any>;
};

async function get<T>(url: string): Promise<T> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return (await r.json()) as T;
}

export const api = {
  config: () => get<Config>("/api/config"),
  demo: () => get<Demo>("/api/demo"),
  bench: () => get<BenchEntry[]>("/api/bench"),
  reset: async () => {
    const r = await fetch("/api/reset", { method: "POST" });
    if (!r.ok) throw new Error(`reset: HTTP ${r.status}`);
    return r.json();
  },
};
