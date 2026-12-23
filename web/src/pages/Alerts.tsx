import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useDeferredValue, useEffect, useRef, useState } from "react";
import { count, FORMATS, get, money, percent, post, when, type AlertDetail, type AlertPage, type Verdict } from "../api";
import { Button, Effects, Heading, Loading, Problem, ScoreMeter, Tabs, useCategories } from "../ui";

type Show = "to_review" | "reviewed" | "all";
const NAMES = { fraud: "Fraud", not_fraud: "Not fraud", cleared: "Undone" };
// The amount is already in the row, so show the next reason if there is one.
const mainReason = (reasons: string[]) =>
  reasons.find((r) => !r.startsWith("Amount of ")) ?? reasons[0] ?? "No reasons stored";
const open = (id: string) => { window.location.hash = id ? `/alerts/${encodeURIComponent(id)}` : "/alerts"; };

export default function Alerts({ openId }: { openId: string }) {
  const [filters, setFilters] = useState({ show: "to_review" as Show, order: "score", category: "", min_amount: "", search: "" });
  const [page, setPage] = useState(1);
  const [last, setLast] = useState<{ id: string; verdict: Verdict } | null>(null);
  const searchBox = useRef<HTMLInputElement>(null);
  const categories = useCategories();
  const client = useQueryClient();

  const set = (change: Partial<typeof filters>) => { setFilters({ ...filters, ...change }); setPage(1); };
  // A deferred copy, so typing stays smooth while results load.
  const used = useDeferredValue(filters);
  const query = new URLSearchParams({ ...used, min_amount: String(Math.max(0, Number(used.min_amount) || 0)) }).toString();
  const list = useQuery({
    queryKey: ["alerts", query, page], placeholderData: keepPreviousData, refetchInterval: 5000,
    queryFn: () => get<AlertPage>(`/alerts?${query}&page=${page}`),
  });
  const items = list.data?.items ?? [];
  const pages = Math.max(1, Math.ceil((list.data?.total ?? 0) / (list.data?.page_size ?? 20)));
  useEffect(() => { if (list.data && !list.isPlaceholderData && page > pages) setPage(pages); }, [list.data, list.isPlaceholderData, page, pages]);

  const review = useMutation({
    mutationFn: ({ id, verdict }: { id: string; verdict: Verdict | "cleared" }) =>
      post(`/alerts/${encodeURIComponent(id)}/review`, { verdict }),
    onSuccess: (_, { id, verdict }) => {
      setLast(verdict === "cleared" ? null : { id, verdict });
      for (const key of ["alerts", "alert", "overview"]) client.invalidateQueries({ queryKey: [key] });
    },
  });
  const decide = (verdict: Verdict) => {
    if (!openId || review.isPending) return;
    // While working through the queue, move on to the next alert.
    const at = items.findIndex((a) => a.trans_num === openId);
    const next = items[at + 1] ?? items[at - 1];
    review.mutate({ id: openId, verdict }, {
      onSuccess: () => { if (filters.show === "to_review" && at >= 0) open(next?.trans_num ?? ""); },
    });
  };
  const undo = () => { if (last && !review.isPending) { review.mutate({ id: last.id, verdict: "cleared" }); open(last.id); } };

  const move = (step: number) => {
    const at = items.findIndex((a) => a.trans_num === openId);
    const target = items[at < 0 ? 0 : Math.min(items.length - 1, Math.max(0, at + step))];
    if (target) open(target.trans_num);
  };
  const keys = useRef<(event: KeyboardEvent) => void>(() => {});
  keys.current = (event) => {
    const typing = (event.target as HTMLElement).closest?.("input, select, textarea, dialog");
    if (typing || event.ctrlKey || event.metaKey || event.altKey) return;
    const actions: Record<string, () => void> = {
      j: () => move(1), k: () => move(-1), f: () => decide("fraud"), n: () => decide("not_fraud"),
      u: undo, "/": () => searchBox.current?.focus(), Escape: () => open(""),
    };
    if (actions[event.key]) { event.preventDefault(); actions[event.key](); }
  };
  useEffect(() => {
    const handler = (event: KeyboardEvent) => keys.current(event);
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  const counts = list.data?.counts;
  const tab = (name: string, n?: number) => (n === undefined ? name : `${name} ${count(n)}`);
  return (
    <>
      <div className={openId ? "hidden lg:block" : ""}>
        <Heading title="Alerts" side={<Download query={query} />}>
          Transactions the model flagged. A flag is a reason to look, not proof of fraud.
        </Heading>
        <div className="mb-4 flex flex-wrap gap-2">
          <Tabs<Show>
            label="Show" value={filters.show} onChange={(show) => set({ show })}
            options={[["to_review", tab("To review", counts?.to_review)], ["reviewed", tab("Reviewed", counts?.reviewed)], ["all", tab("All", counts?.all)]]}
          />
          <input
            ref={searchBox} type="search" value={filters.search} maxLength={64} onChange={(e) => set({ search: e.target.value.trim() })}
            placeholder="Start of card or transaction id" aria-label="Search by card or transaction id" className="control min-w-48 flex-1"
          />
          <select aria-label="Purchase type" value={filters.category} onChange={(e) => set({ category: e.target.value })} className="control">
            <option value="">All purchase types</option>
            {categories.list.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <input
            type="number" min="0" inputMode="decimal" value={filters.min_amount} onChange={(e) => set({ min_amount: e.target.value })}
            placeholder="Min. amount" aria-label="Minimum amount" className="control w-32"
          />
          <select aria-label="Sort by" value={filters.order} onChange={(e) => set({ order: e.target.value })} className="control">
            <option value="score">Highest score</option>
            <option value="newest">Newest</option>
            <option value="amount">Largest amount</option>
          </select>
        </div>
      </div>

      <div className={openId ? "grid items-start gap-4 lg:grid-cols-2" : ""}>
        <div className={openId ? "hidden lg:block" : ""}>
          {list.error && !list.data ? <Problem error={list.error} retry={list.refetch} /> : !list.data ? <Loading /> : (
            <>
              <ul className={`panel divide-y divide-line overflow-hidden transition-opacity ${list.isPlaceholderData ? "opacity-60" : ""}`}>
                {items.map((a) => (
                  <li key={a.trans_num}>
                    <a
                      href={`#/alerts/${encodeURIComponent(a.trans_num)}`} aria-current={a.trans_num === openId || undefined}
                      className={`grid grid-cols-[1fr_auto] items-center gap-x-4 px-5 py-3.5 transition hover:bg-hover ${a.trans_num === openId ? "bg-hover" : ""}`}
                    >
                      <span className="min-w-0">
                        <span className="font-medium tabular-nums">{money(a.amt)}</span>
                        <span className="ml-2 text-sm text-muted">{categories.name(a.category)}</span>
                        <span className="mt-0.5 block truncate text-sm text-muted">{mainReason(a.reasons)}</span>
                      </span>
                      <span className="text-right text-sm">
                        <span className="block font-medium tabular-nums">{percent(a.score)}</span>
                        <span className="text-muted">{a.verdict ? NAMES[a.verdict] : when(a.time)}</span>
                      </span>
                    </a>
                  </li>
                ))}
                {!items.length && <li className="p-10 text-center text-muted">No alerts match. Try fewer filters.</li>}
              </ul>
              <div className="mt-4 flex items-center justify-between text-sm text-muted">
                <span>Page {page} of {pages}</span>
                <span className="flex gap-2">
                  <Button disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
                  <Button disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</Button>
                </span>
              </div>
              <p className="mt-6 hidden text-sm text-muted lg:block">
                Keyboard: <Key>j</Key> <Key>k</Key> move, <Key>f</Key> fraud, <Key>n</Key> not fraud, <Key>u</Key> undo, <Key>/</Key> search, <Key>Esc</Key> close
              </p>
            </>
          )}
        </div>
        {openId && <Detail key={openId} id={openId} decide={decide} busy={review.isPending} />}
      </div>

      <div role="status" className="fixed inset-x-4 bottom-24 z-20 mx-auto max-w-sm md:bottom-8">
        {(last || review.error) && (
          <div className="enter flex items-center justify-between gap-4 rounded-xl bg-ink px-5 py-3 text-sm text-page shadow-xl">
            <span>{review.error ? review.error.message : `Marked as ${NAMES[last!.verdict].toLowerCase()}`}</span>
            <span className="flex gap-4">
              {last && !review.error && <button type="button" className="font-semibold underline" onClick={undo}>Undo</button>}
              <button type="button" aria-label="Close message" onClick={() => { setLast(null); review.reset(); }}>✕</button>
            </span>
          </div>
        )}
      </div>
    </>
  );
}

const Key = ({ children }: { children: string }) => (
  <kbd className="rounded border border-line bg-surface px-1.5 font-sans text-xs">{children}</kbd>
);

function Download({ query }: { query: string }) {
  return (
    <p className="flex items-center gap-3 text-sm text-muted">
      Download
      {Object.entries(FORMATS).map(([format, name]) => (
        <a key={format} href={`/api/alerts/export?${query}&format=${format}`} download className="text-accent hover:underline">{name}</a>
      ))}
    </p>
  );
}

function Detail({ id, decide, busy }: { id: string; decide: (v: Verdict) => void; busy: boolean }) {
  const { data, error, refetch } = useQuery({
    queryKey: ["alert", id], queryFn: () => get<AlertDetail>(`/alerts/${encodeURIComponent(id)}`),
  });
  const categories = useCategories();
  const back = <button type="button" className="mb-4 text-sm text-accent hover:underline" onClick={() => open("")}>← All alerts</button>;
  if (error) return <div>{back}<Problem error={error} retry={refetch} /></div>;
  if (!data) return <Loading />;
  return (
    <article aria-label="Alert details" className="enter lg:sticky lg:top-6 lg:max-h-[calc(100dvh-3rem)] lg:overflow-y-auto">
      {back}
      <div className="panel divide-y divide-line">
        <header className="p-5">
          <h2 className="text-2xl font-semibold tracking-tight">{money(data.amt)}</h2>
          <p className="text-muted">{categories.name(data.category)}, {when(data.time)} UTC</p>
          <p className="mt-1 text-sm text-muted">Card {data.card}… (hashed)</p>
          <div className="mt-5 flex flex-wrap items-center gap-2">
            <Button primary disabled={busy || data.verdict === "fraud"} onClick={() => decide("fraud")}>Fraud</Button>
            <Button disabled={busy || data.verdict === "not_fraud"} onClick={() => decide("not_fraud")}>Not fraud</Button>
            {data.verdict && <span className="ml-1 text-sm">Marked as <strong className="font-medium">{NAMES[data.verdict].toLowerCase()}</strong></span>}
          </div>
        </header>
        <section className="p-5"><ScoreMeter score={data.score} threshold={data.threshold} /></section>
        <section className="p-5">
          <h3 className="mb-1 font-medium">What moved the score</h3>
          <p className="mb-4 text-sm text-muted">
            {data.all_effects ? "The strongest effects first." : `Scored by an earlier model (${data.model_version}), so only the stored reasons are shown.`}
          </p>
          <Effects effects={data.effects} />
        </section>
        <section className="p-5">
          <h3 className="font-medium">This card's previous 7 days</h3>
          <p className="mb-3 text-sm text-muted">Up to this transaction, and only what this system has stored.</p>
          <table className="w-full text-sm">
            <thead className="sr-only"><tr><th>Time</th><th>Type</th><th>Amount</th></tr></thead>
            <tbody>
              {data.activity.map((t) => (
                <tr key={t.trans_num} className={`border-t border-line ${t.trans_num === data.trans_num ? "font-medium" : ""}`}>
                  <td className="py-2 text-muted">{when(t.time)}</td>
                  <td className="py-2">{categories.name(t.category)}</td>
                  <td className="py-2 text-right tabular-nums">{t.flagged && <span title="Flagged" aria-label="Flagged" className="mr-1.5 text-danger">▲</span>}{money(t.amt)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        {data.reviews.length > 0 && (
          <section className="p-5 text-sm">
            <h3 className="mb-2 text-base font-medium">Review history</h3>
            <ul>{data.reviews.map((r) => <li key={r.reviewed_at} className="flex justify-between py-1"><span>{NAMES[r.verdict]}</span><span className="text-muted">{when(r.reviewed_at)} UTC</span></li>)}</ul>
          </section>
        )}
      </div>
    </article>
  );
}
