// Small pieces shared by the pages.
import { useMutation, useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { download, FORMATS, get, percent, type Effect } from "./api";

export function Heading({ title, children, side }: { title: string; children: ReactNode; side?: ReactNode }) {
  return (
    <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
        <p className="mt-2 max-w-xl text-muted">{children}</p>
      </div>
      {side}
    </header>
  );
}

export function Button({ primary, className = "", ...rest }: React.ButtonHTMLAttributes<HTMLButtonElement> & { primary?: boolean }) {
  const look = primary ? "bg-ink text-page hover:opacity-85" : "border border-line bg-surface hover:bg-hover";
  return (
    <button
      type="button"
      className={`h-10 rounded-lg px-4 text-sm font-medium transition disabled:opacity-40 ${look} ${className}`}
      {...rest}
    />
  );
}

/** One choice out of a few, shown side by side. */
export function Tabs<T extends string>({ label, value, options, onChange }: {
  label: string; value: T; options: [T, string][]; onChange: (value: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="flex rounded-lg border border-line bg-surface p-1">
      {options.map(([id, name]) => (
        <button
          key={id} type="button" aria-pressed={value === id} onClick={() => onChange(id)}
          className={`rounded-md px-3 py-1 text-sm transition ${value === id ? "bg-ink font-medium text-page" : "text-muted hover:text-ink"}`}
        >
          {name}
        </button>
      ))}
    </div>
  );
}

/** "Download CSV JSON Excel". `file` gives the request for one format. */
export function Downloads({ label, name, file }: { label: string; name: string; file: (format: string) => [string, RequestInit?] }) {
  const save = useMutation({
    mutationFn: (format: string) => { const [path, init] = file(format); return download(path, `${name}.${format}`, init); },
  });
  return (
    <span className="inline-flex flex-wrap items-center gap-3 text-sm text-muted">
      {label}
      {Object.entries(FORMATS).map(([format, title]) => (
        <button key={format} type="button" disabled={save.isPending} className="text-accent hover:underline disabled:opacity-50" onClick={() => save.mutate(format)}>{title}</button>
      ))}
      {save.error && <span role="alert" className="text-danger">{save.error.message}</span>}
    </span>
  );
}

export function Loading() {
  return <p role="status" className="py-16 text-center text-muted">Loading…</p>;
}

export function Problem({ error, retry }: { error: Error; retry?: () => void }) {
  return (
    <div role="alert" className="panel flex flex-wrap items-center justify-between gap-4 p-5">
      <p><strong className="font-medium text-danger">Something went wrong.</strong> {error.message}</p>
      {retry && <Button onClick={retry}>Try again</Button>}
    </div>
  );
}

export function Flag({ flagged }: { flagged: boolean }) {
  return (
    <span className={`inline-flex items-center gap-1.5 text-sm font-medium ${flagged ? "text-danger" : "text-ok"}`}>
      <span aria-hidden>{flagged ? "▲" : "✓"}</span>
      {flagged ? "Flagged" : "Not flagged"}
    </span>
  );
}

/** The score on a line from 0 to 100%, with the point where flagging starts. */
export function ScoreMeter({ score, threshold }: { score: number; threshold: number }) {
  const flagged = score >= threshold;
  return (
    <div>
      <div className="flex items-end justify-between gap-4">
        <div>
          <p className="text-sm text-muted">Fraud score</p>
          <p className="text-5xl font-semibold tracking-tight">{percent(score)}</p>
        </div>
        <Flag flagged={flagged} />
      </div>
      <div className="relative mt-5 h-2 rounded-full bg-line" aria-hidden>
        <div
          className={`h-2 rounded-full transition-[width] duration-500 ${flagged ? "bg-raise" : "bg-mark"}`}
          style={{ width: `${Math.max(score * 100, 1)}%` }}
        />
        <div className="absolute -top-1.5 h-5 w-0.5 bg-ink" style={{ left: `${threshold * 100}%` }} />
      </div>
      <p className="mt-3 text-sm text-muted">
        Anything from {percent(threshold)} is flagged. The bar is low on purpose, because
        missing a fraud costs more than checking a genuine purchase.
      </p>
    </div>
  );
}

/** What pushed the score up (right) or down (left). */
export function Effects({ effects, limit = 7 }: { effects: Effect[]; limit?: number }) {
  const shown = effects.filter((e) => Math.abs(e.effect) >= 0.01).slice(0, limit);
  if (!shown.length) return <p className="text-muted">No reasons are stored for this alert.</p>;
  const largest = Math.max(...shown.map((e) => Math.abs(e.effect)), 0.01);
  return (
    <div>
      <div className="mb-3 flex gap-5 text-sm text-muted">
        <span className="flex items-center gap-2"><i className="size-2.5 rounded-sm bg-lower" /> Lowered the score</span>
        <span className="flex items-center gap-2"><i className="size-2.5 rounded-sm bg-raise" /> Raised the score</span>
      </div>
      <ul className="space-y-3">
        {shown.map((e) => {
          const up = e.effect > 0;
          return (
            <li key={e.feature} title={`${e.title}: ${up ? "+" : ""}${e.effect.toFixed(2)} (log-odds)`}>
              <p className="text-sm">
                {e.text}
                <span className="sr-only">{up ? ", raised the score" : ", lowered the score"}</span>
              </p>
              <div className="mt-1 grid grid-cols-2" aria-hidden>
                <div className="flex justify-end border-r border-muted">
                  {!up && <div className="h-2.5 rounded-l bg-lower transition-[width] duration-500" style={{ width: `${(-e.effect / largest) * 100}%` }} />}
                </div>
                <div>{up && <div className="h-2.5 rounded-r bg-raise transition-[width] duration-500" style={{ width: `${(e.effect / largest) * 100}%` }} />}</div>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function useCategories() {
  const { data = [] } = useQuery({
    queryKey: ["categories"], staleTime: Infinity,
    queryFn: () => get<{ id: string; name: string }[]>("/categories"),
  });
  const names = new Map(data.map((c) => [c.id, capital(c.name)]));
  return { list: data.map((c) => ({ ...c, name: capital(c.name) })), name: (id: string) => names.get(id) ?? id };
}
export const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
