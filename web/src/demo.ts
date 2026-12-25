// The public demo has no server. This file gives the same answers as the API, from a
// saved week and a model that runs in the browser. Only `build:demo` includes it.
import type { AlertDetail, AlertPage, Drift, Example, Overview, Verdict } from "./api";
import { setModelLoading } from "./loading";

type Saved = AlertDetail & { reasons: string[] };
interface Snapshot {
  overview: Overview; categories: unknown; drift: Drift; examples: Example[]; alerts: Saved[];
}
type Reviews = Record<string, { verdict: Verdict | "cleared"; reviewed_at: string }[]>; // newest first

const FILES = new URL(import.meta.env.BASE_URL, window.location.href).href;
const PAGE_SIZE = 20;
const KEY = "fraud-stream-demo-reviews";

const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status });

let saved: Promise<Snapshot> | undefined;
function snapshot(): Promise<Snapshot> {
  saved ??= fetch(`${FILES}snapshot.json`).then((reply) => {
    if (!reply.ok) throw new Error("not found");
    return reply.json();
  });
  saved.catch(() => { saved = undefined; }); // so that "Try again" works
  return saved;
}

function readReviews(): Reviews {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "{}");
  } catch {
    return {}; // someone edited it by hand
  }
}

/** The saved alerts with this visitor's own reviews. */
async function reviewedAlerts(): Promise<Saved[]> {
  const reviews = readReviews();
  return (await snapshot()).alerts.map((alert) => {
    const mine = reviews[alert.trans_num] ?? [];
    const newest = mine[0]?.verdict;
    return { ...alert, reviews: mine, verdict: newest && newest !== "cleared" ? newest : null };
  });
}

const down = (a: string | number, b: string | number) => (a < b ? 1 : a > b ? -1 : 0);
const ORDERS: Record<string, (a: Saved, b: Saved) => number> = {
  score: (a, b) => down(a.score, b.score),
  newest: (a, b) => down(a.time, b.time),
  amount: (a, b) => down(a.amt, b.amt),
};

async function findAlerts(q: URLSearchParams) {
  const text = q.get("search") ?? "";
  const found = (await reviewedAlerts()).filter((a) =>
    (a.trans_num.startsWith(text) || a.card.startsWith(text))
    && (!q.get("category") || a.category === q.get("category"))
    && a.amt >= Number(q.get("min_amount") ?? 0));
  const groups = {
    to_review: found.filter((a) => !a.verdict), reviewed: found.filter((a) => a.verdict), all: found,
  };
  const show = (q.get("show") ?? "to_review") as keyof typeof groups;
  const order = ORDERS[q.get("order") ?? "score"];
  const items = [...groups[show]].sort((a, b) => order(a, b) || -down(a.trans_num, b.trans_num));
  return { items, counts: { to_review: groups.to_review.length, reviewed: groups.reviewed.length, all: found.length } };
}

// The model runs in a worker, a separate thread, so the page never freezes.
let worker: Worker | undefined;
let lastId = 0;
const waiting = new Map<number, { done: (reply: Response) => void; failed: (error: Error) => void }>();

function stopWorker() {
  worker?.terminate();
  worker = undefined; // the next question starts a new one
  setModelLoading("");
  waiting.forEach(({ failed }) => failed(new Error("the model did not load")));
  waiting.clear();
}

function python(name: string, options: Record<string, string>, body: ArrayBuffer | string = ""): Promise<Response> {
  if (!worker) {
    worker = new Worker(new URL("./demo.worker.ts", import.meta.url), { type: "module" });
    worker.onerror = stopWorker;
    worker.onmessage = ({ data }) => {
      if ("loading" in data) return setModelLoading(data.loading);
      if ("failed" in data) { console.warn(data.failed); return stopWorker(); }
      waiting.get(data.id)?.done(new Response(data.content, { status: data.status }));
      waiting.delete(data.id);
    };
    worker.postMessage({ files: FILES });
  }
  const id = ++lastId;
  const bytes = typeof body === "string" ? new TextEncoder().encode(body) : new Uint8Array(body);
  return new Promise((done, failed) => {
    waiting.set(id, { done, failed });
    worker!.postMessage({ id, name, options, body: bytes });
  });
}

export async function answer(path: string, init?: RequestInit): Promise<Response> {
  const url = new URL(path, "http://demo");
  const options = Object.fromEntries(url.searchParams);
  const [, page, id, action] = url.pathname.split("/").map(decodeURIComponent);
  const body = init?.body;

  if (page === "try") return python("try", {}, body as string);
  if (page === "sample") return python("sample", options);
  if (page === "check") {
    const file = body as File;
    if (file.size > 5 * 2 ** 20) return json({ detail: "The file is larger than 5 MB." }, 413);
    return python("check", options, await file.arrayBuffer());
  }
  if (page === "alerts" && id === "export") {
    const { items } = await findAlerts(url.searchParams);
    const columns = ["trans_num", "time", "card", "category", "amt", "score", "verdict", "reasons"];
    return python("table", options, JSON.stringify({ rows: items, columns }));
  }
  if (page === "alerts" && action === "review") {
    const reviews = readReviews();
    const { verdict } = JSON.parse(body as string);
    reviews[id] = [{ verdict, reviewed_at: new Date().toISOString() }, ...(reviews[id] ?? [])];
    localStorage.setItem(KEY, JSON.stringify(reviews));
    return json({ saved: verdict });
  }
  if (page === "alerts" && id) {
    const alert = (await reviewedAlerts()).find((a) => a.trans_num === id);
    return alert ? json(alert) : json({ detail: "There is no alert with this id." }, 404);
  }
  if (page === "alerts") {
    const { items, counts } = await findAlerts(url.searchParams);
    const start = (Number(options.page ?? 1) - 1) * PAGE_SIZE;
    const result: AlertPage = {
      items: items.slice(start, start + PAGE_SIZE), total: items.length, page_size: PAGE_SIZE, counts,
    };
    return json(result);
  }
  const data = await snapshot();
  if (page === "overview") {
    const { counts, items } = await findAlerts(new URLSearchParams({ show: "reviewed" }));
    const marked_fraud = items.filter((a) => a.verdict === "fraud").length;
    return json({ ...data.overview, to_review: counts.to_review, reviewed: counts.reviewed, marked_fraud });
  }
  return json(data[page as "categories" | "drift" | "examples"]);
}
