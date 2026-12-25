import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { count, DEMO, get, percent, when, type Overview as Data } from "../api";
import { capital, Heading, Loading, Problem } from "../ui";

const START = [
  ["#/try", "Try an example", "Pick a purchase and watch the score change."],
  ["#/alerts", "Review alerts", "See why a transaction was flagged, and decide."],
  ["#/learn", "Learn the basics", "What a fraud score is, in plain words."],
];

export default function Overview() {
  const { data, error, refetch } = useQuery({
    queryKey: ["overview"], queryFn: () => get<Data>("/overview"), refetchInterval: 5000,
  });
  return (
    <>
      <Heading title="Overview">{DEMO ? "One week of transactions, scored by the real system and saved for this demo." : "What the system has scored so far. This page updates by itself."}</Heading>
      <ul className="mb-10 grid gap-3 sm:grid-cols-3">
        {START.map(([href, name, text]) => (
          <li key={href}>
            <a href={href} className="panel group block h-full p-5 transition hover:border-muted">
              <p className="font-medium">{name} <span aria-hidden className="inline-block text-accent transition group-hover:translate-x-1">→</span></p>
              <p className="mt-1 text-sm text-muted">{text}</p>
            </a>
          </li>
        ))}
      </ul>
      {error && !data ? <Problem error={error} retry={refetch} /> : data ? <Content data={data} /> : <Loading />}
    </>
  );
}

function Content({ data }: { data: Data }) {
  if (!data.scored) {
    return (
      <div className="panel p-8 text-center">
        <p className="font-medium">No transactions yet</p>
        <p className="mt-1 text-muted">They appear here as soon as the stream sends some. You can still use Try it and Check a file.</p>
      </div>
    );
  }
  const top = data.categories.slice(0, 8);
  const most = top[0]?.alerts ?? 1;
  return (
    <>
      <dl className="mb-10 grid grid-cols-2 gap-y-6 border-y border-line py-6 lg:grid-cols-4">
        {[
          ["Transactions scored", count(data.scored), `up to ${when(data.newest!, "day")} ${data.newest!.slice(0, 4)}`],
          ["Flagged", count(data.alerts), `${((data.alerts / data.scored) * 100).toFixed(2)}% of all`],
          ["Waiting for review", count(data.to_review), `${count(data.reviewed)} reviewed`],
          ["Marked as fraud", count(data.marked_fraud), "by a reviewer"],
        ].map(([name, value, note]) => (
          <div key={name}>
            <dt className="text-sm text-muted">{name}</dt>
            <dd className="mt-1 text-3xl font-semibold tracking-tight">{value}</dd>
            <dd className="mt-1 text-sm text-muted">{note}</dd>
          </div>
        ))}
      </dl>

      <div className="grid gap-4 lg:grid-cols-5">
        <section className="panel p-5 lg:col-span-3">
          <h2 className="font-medium">Alerts per day</h2>
          <p className="mb-4 text-sm text-muted">By transaction date (UTC). The first and last day may be incomplete.</p>
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={data.days} margin={{ left: -18, right: 4 }} accessibilityLayer>
                <CartesianGrid vertical={false} stroke="var(--line)" />
                <XAxis dataKey="day" tickFormatter={(d) => when(d, "day")} stroke="var(--line)" tick={{ fill: "var(--muted)", fontSize: 12 }} tickLine={false} />
                <YAxis allowDecimals={false} stroke="none" tick={{ fill: "var(--muted)", fontSize: 12 }} />
                <Tooltip cursor={{ fill: "var(--hover)" }} content={<DayTip />} />
                {/* No animation: a half-grown bar shows a wrong number. */}
                <Bar isAnimationActive={false} dataKey="alerts" fill="var(--mark)" radius={[4, 4, 0, 0]} maxBarSize={24} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
        <section className="panel p-5 lg:col-span-2">
          <h2 className="font-medium">Alerts by purchase type</h2>
          <p className="mb-4 text-sm text-muted">{data.categories.length > top.length ? `The ${top.length} most common.` : "All types with alerts."}</p>
          <ul className="space-y-3">
            {top.map((c) => (
              <li key={c.category} className="text-sm">
                <div className="flex justify-between gap-3"><span>{capital(c.name)}</span><span className="tabular-nums">{count(c.alerts)}</span></div>
                <div className="mt-1 h-1.5 rounded-r bg-mark" style={{ width: `${(c.alerts / most) * 100}%` }} aria-hidden />
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="mt-10">
        <h2 className="mb-3 font-medium">System health</h2>
        <ul className="grid gap-x-8 gap-y-2 text-sm sm:grid-cols-2">
          {data.redis_up !== null && <Health name="Card history (Redis)" ok={data.redis_up} text={data.redis_up ? "Connected" : "Not reachable"} />}
          <Health name="Data drift" ok={data.drift_status === "normal"} text={data.drift_status ? capital(data.drift_status) : "Not checked yet"} />
          <Health name="Model" ok text={data.model_version} />
          <Health name="Flags from a score of" ok text={percent(data.threshold)} />
        </ul>
      </section>
    </>
  );
}

function Health({ name, ok, text }: { name: string; ok: boolean; text: string }) {
  return (
    <li className="flex justify-between gap-4 border-b border-line py-2">
      <span className="text-muted">{name}</span>
      <span className={ok ? "" : "font-medium text-danger"}>{!ok && <span aria-hidden>▲ </span>}{text}</span>
    </li>
  );
}

function DayTip({ active, payload }: { active?: boolean; payload?: { payload: Data["days"][number] }[] }) {
  const day = payload?.[0]?.payload;
  if (!active || !day) return null;
  return (
    <div className="panel px-3 py-2 text-sm shadow-lg">
      <p><strong className="font-semibold">{count(day.alerts)}</strong> <span className="text-muted">alerts</span></p>
      <p className="text-muted">of {count(day.transactions)} on {when(day.day, "day")}</p>
    </div>
  );
}
