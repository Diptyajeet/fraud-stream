import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { get, money, post, type Example, type TryInput, type TryResult } from "../api";
import { Effects, Heading, Loading, Problem, ScoreMeter, useCategories } from "../ui";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const valid = (i: TryInput) => [i.amount, i.usual_amount, i.recent_amount].every((v) => v > 0 && v <= 100_000);

export default function TryIt() {
  const examples = useQuery({ queryKey: ["examples"], queryFn: () => get<Example[]>("/examples"), staleTime: Infinity });
  if (examples.error) return <Problem error={examples.error} retry={examples.refetch} />;
  if (!examples.data) return <Loading />;
  return <Playground examples={examples.data} />;
}

function Playground({ examples }: { examples: Example[] }) {
  const [input, setInput] = useState(examples[0].input);
  const [settled, setSettled] = useState(input);
  // Wait until the user pauses, instead of asking on every step of a slider.
  useEffect(() => {
    if (!valid(input)) return;
    const timer = setTimeout(() => setSettled(input), 200);
    return () => clearTimeout(timer);
  }, [input]);
  const result = useQuery({
    queryKey: ["try", settled], queryFn: () => post<TryResult>("/try", settled),
    placeholderData: keepPreviousData, staleTime: Infinity,
  });
  const categories = useCategories();
  const set = (change: Partial<TryInput>) => setInput({ ...input, ...change });
  const chosen = examples.find((e) => JSON.stringify(e.input) === JSON.stringify(input));

  return (
    <>
      <Heading title="Try it">Pick an example, then change anything. The real model scores it as you go, and nothing is saved.</Heading>
      {/* On a phone the examples are one row to swipe, so the score stays in view. */}
      <ul className="-mx-4 mb-6 flex snap-x scroll-px-4 gap-3 overflow-x-auto px-4 py-1 sm:mx-0 sm:mb-8 sm:grid sm:grid-cols-2 sm:overflow-visible sm:px-0 lg:grid-cols-3">
        {examples.map((e) => (
          <li key={e.id} className="w-60 shrink-0 snap-start sm:w-auto">
            <button
              type="button" aria-pressed={e === chosen} onClick={() => setInput(e.input)}
              className={`panel flex h-full w-full flex-col p-4 text-left transition hover:border-muted ${e === chosen ? "border-ink! ring-1 ring-ink" : ""}`}
            >
              <span className="block font-medium">{e.title}</span>
              <span className="mt-1 block text-sm text-muted">{e.story}</span>
            </button>
          </li>
        ))}
      </ul>

      <div className="grid items-start gap-4 lg:grid-cols-2">
        <form className="panel divide-y divide-line" onSubmit={(e) => e.preventDefault()}>
          <fieldset className="grid gap-5 p-5 sm:grid-cols-2">
            <legend className="float-left mb-1 font-medium sm:col-span-2">This purchase</legend>
            <Amount label="Amount" value={input.amount} onChange={(amount) => set({ amount })} />
            <Field label="Purchase type">
              <select className="control w-full" value={input.category} onChange={(e) => set({ category: e.target.value })}>
                {categories.list.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </Field>
            <Field label="Day">
              <select className="control w-full" value={input.weekday} onChange={(e) => set({ weekday: Number(e.target.value) })}>
                {DAYS.map((d, i) => <option key={d} value={i}>{d}</option>)}
              </select>
            </Field>
            <Slider label="Time" value={input.hour} max={23} text={`${String(input.hour).padStart(2, "0")}:00`} onChange={(hour) => set({ hour })} />
          </fieldset>
          <fieldset className="grid gap-5 p-5 sm:grid-cols-2">
            <legend className="float-left mb-1 font-medium sm:col-span-2">How the card is normally used</legend>
            <Amount label="Usual amount" value={input.usual_amount} onChange={(usual_amount) => set({ usual_amount })} />
            <Slider
              label="Purchases a week" value={input.per_week} max={40} onChange={(per_week) => set({ per_week })}
              text={input.per_week ? String(input.per_week) : "None: new card"}
            />
          </fieldset>
          <fieldset className="grid gap-5 p-5 sm:grid-cols-2">
            <legend className="float-left mb-1 font-medium sm:col-span-2">Just before this purchase</legend>
            <Slider
              label="Extra purchases" value={input.recent_count} max={20} onChange={(recent_count) => set({ recent_count })}
              text={input.recent_count ? `${input.recent_count} in ${input.recent_hours} hours` : "None"}
            />
            <Amount label="Amount of each" value={input.recent_amount} onChange={(recent_amount) => set({ recent_amount })} />
          </fieldset>
        </form>

        <div aria-live="polite" className="panel order-first divide-y divide-line lg:sticky lg:top-6 lg:order-none">
          {!valid(input) ? <p className="p-5">Amounts must be between 0.01 and {money(100_000)}.</p>
            : result.error ? <div className="p-5"><Problem error={result.error} retry={result.refetch} /></div>
            : !result.data ? <Loading /> : (
              <>
                <section className="p-5"><ScoreMeter score={result.data.score} threshold={result.data.threshold} /></section>
                <section className="p-5">
                  <h2 className="mb-3 font-medium">What moved the score</h2>
                  <Effects effects={result.data.effects} />
                </section>
              </>
            )}
        </div>
      </div>
    </>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="block text-sm"><span className="mb-1.5 block text-muted">{label}</span>{children}</label>;
}

function Amount({ label, value, onChange }: { label: string; value: number; onChange: (value: number) => void }) {
  // Keep the text the user typed: turning "12." into 12 would delete the dot.
  const [text, setText] = useState(String(value));
  useEffect(() => { if (Number(text) !== value) setText(String(value)); }, [value]); // eslint-disable-line
  return (
    <Field label={label}>
      <input
        type="number" min="0.01" step="any" inputMode="decimal" className="control w-full" value={text}
        onChange={(e) => { setText(e.target.value); onChange(Number(e.target.value)); }}
      />
    </Field>
  );
}

function Slider({ label, value, max, text, onChange }: {
  label: string; value: number; max: number; text: string; onChange: (value: number) => void;
}) {
  return (
    <label className="block text-sm">
      <span className="mb-1.5 flex justify-between"><span className="text-muted">{label}</span><span className="tabular-nums">{text}</span></span>
      <input
        type="range" min={0} max={max} value={value} aria-valuetext={text} onChange={(e) => onChange(Number(e.target.value))}
        className="h-10 w-full accent-(--mark)"
      />
    </label>
  );
}
