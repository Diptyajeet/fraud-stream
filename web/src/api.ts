// The API's answers, and small helpers for asking and for showing values.

export type Verdict = "fraud" | "not_fraud";
export type Format = "csv" | "json" | "xlsx";
export const FORMATS: Record<Format, string> = { csv: "CSV", json: "JSON", xlsx: "Excel" };

export interface Alert {
  trans_num: string; time: string; card: string; category: string;
  amt: number; score: number; verdict: Verdict | null; reasons: string[];
}
export interface AlertPage {
  items: Alert[]; total: number; page_size: number;
  counts: { to_review: number; reviewed: number; all: number };
}
export interface Effect { feature: string; effect: number; title: string; text: string }
export interface AlertDetail extends Omit<Alert, "reasons"> {
  threshold: number; model_version: string; effects: Effect[]; all_effects: boolean;
  reviews: { verdict: Verdict | "cleared"; reviewed_at: string }[];
  activity: { trans_num: string; time: string; category: string; amt: number; flagged: boolean }[];
}
export interface Overview {
  scored: number; alerts: number; to_review: number; reviewed: number; marked_fraud: number;
  newest: string | null; last_saved: string | null; model_version: string; threshold: number;
  redis_up: boolean | null; // null in the demo, which has no Redis
  drift_status: string | null;
  days: { day: string; transactions: number; alerts: number }[];
  categories: { category: string; name: string; alerts: number }[];
}
export interface Drift {
  status: string; rows?: number; checked_at?: string; window_end?: string | null;
  alert_rate?: { value: number; low: number; high: number; unusual: boolean } | null;
  features: { feature: string; title: string; psi: number; limit: number; drifted: boolean }[];
}
export interface TryInput {
  amount: number; category: string; weekday: number; hour: number; usual_amount: number;
  per_week: number; recent_count: number; recent_amount: number; recent_hours: number;
}
export interface Example { id: string; title: string; story: string; input: TryInput }
export interface TryResult { score: number; flagged: boolean; threshold: number; effects: Effect[] }
export interface Checked {
  rows: {
    row: number; time: string; category: string; amount: number; score: number;
    flagged: boolean; first_on_card: boolean; reasons: string[];
  }[];
  problems: { row: number; problem: string }[];
  threshold: number;
}

/** True in the public demo, which has no server (see demo.ts). */
export const DEMO = import.meta.env.MODE === "demo";

/** Ask the API. Errors carry a sentence that can be shown to the user. */
export async function ask(path: string, init?: RequestInit): Promise<Response> {
  let reply: Response;
  try {
    if (import.meta.env.MODE === "demo") reply = await (await import("./demo")).answer(path, init);
    else reply = await fetch(`/api${path}`, init);
  } catch {
    throw new Error(DEMO ? "The demo files could not be loaded. Check your connection." : "The server is not answering. Is it running?");
  }
  if (!reply.ok) {
    const body = await reply.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : `The server answered with error ${reply.status}.`);
  }
  return reply;
}
export const get = async <T>(path: string): Promise<T> => (await ask(path)).json();
export const post = async <T>(path: string, body: unknown): Promise<T> =>
  (await ask(path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  })).json();

/** Ask for a file and save it. */
export async function download(path: string, name: string, init?: RequestInit): Promise<void> {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await (await ask(path, init)).blob());
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
}

export const money = (value: number) =>
  value.toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const count = (value: number) => value.toLocaleString("en-GB");

/** Never 0% or 100%: the model is not certain. */
export function percent(score: number): string {
  if (score > 0.999) return "over 99.9%";
  if (score < 0.001) return "under 0.1%";
  return `${(score * 100).toFixed(1)}%`;
}

/** Transaction times have no zone and mean UTC. */
export function when(time: string, style: "full" | "day" = "full"): string {
  const zoned = /Z|[+-]\d\d:\d\d$/.test(time) || time.length === 10 ? time : `${time}Z`;
  return new Date(zoned).toLocaleString("en-GB", {
    timeZone: "UTC", day: "numeric", month: "short",
    ...(style === "full" ? { year: "numeric", hour: "2-digit", minute: "2-digit" } : {}),
  });
}
