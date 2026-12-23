import { useQuery } from "@tanstack/react-query";
import { count, get, when, type Drift } from "../api";
import { Heading, Loading, Problem } from "../ui";

const MESSAGES: Record<string, [string, string]> = {
  normal: ["The data looks normal", "The latest week is close to what the model learned from."],
  drift: ["The data has changed", "Something differs from what the model learned from. Look for a cause before trusting the scores."],
  "not enough data": ["Not enough data yet", "A check needs a full week and at least 1,000 transactions."],
  "never checked": ["Not checked yet", "Start the drift monitor to see results here."],
};

export default function Monitoring() {
  const { data, error, refetch } = useQuery({ queryKey: ["drift"], queryFn: () => get<Drift>("/drift"), refetchInterval: 15_000 });
  return (
    <>
      <Heading title="Monitoring">Is the newest data still like the data the model learned from? If not, its scores may be less reliable.</Heading>
      {error && !data ? <Problem error={error} retry={refetch} /> : data ? <Content data={data} /> : <Loading />}
    </>
  );
}

function Content({ data }: { data: Drift }) {
  const [title, text] = MESSAGES[data.status] ?? [data.status, ""];
  const bad = data.status === "drift";
  const rate = data.alert_rate;
  // The limit sits at two thirds, so values above it still fit.
  const width = (share: number) => `${Math.min(100, (share / 1.5) * 100)}%`;
  return (
    <>
      <section className="border-y border-line py-6">
        <h2 className={`text-2xl font-semibold tracking-tight ${bad ? "text-danger" : ""}`}><span aria-hidden>{bad ? "▲ " : data.status === "normal" ? "✓ " : ""}</span>{title}</h2>
        <p className="mt-1 text-muted">{text}</p>
        {data.window_end && <p className="mt-3 text-sm text-muted">{count(data.rows!)} transactions in the 7 days to {when(data.window_end)} UTC. Checked {when(data.checked_at!)} UTC.</p>}
      </section>
      {data.features.length > 0 && (
        <section className="mt-8">
          <h2 className="font-medium">Change in each input</h2>
          <p className="mb-6 max-w-2xl text-sm text-muted">Measured with PSI: 0 means no change. Each input has its own limit, marked by the line, based on how much it moved in normal weeks.</p>
          <ul className="grid gap-x-12 gap-y-5 md:grid-cols-2">
            {data.features.map((f) => (
              <li key={f.feature} className="text-sm">
                <div className="flex justify-between gap-3">
                  <span>{f.title}{f.drifted && <strong className="ml-2 font-medium text-danger">▲ Changed</strong>}</span>
                  <span className="text-muted tabular-nums">{f.psi.toFixed(3)} of {f.limit.toFixed(3)}</span>
                </div>
                <div className="relative mt-2 h-1.5 rounded-full bg-line" aria-hidden>
                  <div className={`h-1.5 rounded-full ${f.drifted ? "bg-raise" : "bg-mark"}`} style={{ width: width(f.psi / f.limit) }} />
                  <div className="absolute -top-1 h-3.5 w-0.5 bg-ink" style={{ left: width(1) }} />
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
      {rate && (
        <section className="mt-10">
          <h2 className="font-medium">Share of transactions flagged</h2>
          <p className={`mt-1 ${rate.unusual ? "font-medium text-danger" : ""}`}>
            {(rate.value * 100).toFixed(2)}%, {rate.unusual ? "outside" : "inside"} the usual range of {(rate.low * 100).toFixed(2)}% to {(rate.high * 100).toFixed(2)}%
          </p>
        </section>
      )}
    </>
  );
}
