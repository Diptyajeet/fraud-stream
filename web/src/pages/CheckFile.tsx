import { useMutation } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { ask, count, FORMATS, money, percent, when, type Checked, type Format } from "../api";
import { Button, Flag, Heading, Problem, Tabs, useCategories } from "../ui";

const STEP = 100;
const formatOf = (file: File) => file.name.split(".").pop()!.toLowerCase() as Format;

export default function CheckFile() {
  const picker = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [over, setOver] = useState(false);
  const check = useMutation({
    mutationFn: async (chosen: File): Promise<Checked> => {
      const format = formatOf(chosen);
      if (!(format in FORMATS)) throw new Error("Please choose a CSV, JSON or Excel (.xlsx) file.");
      return (await ask(`/check?format=${format}`, { method: "POST", body: chosen })).json();
    },
  });
  const start = (chosen?: File) => { if (chosen) { setFile(chosen); check.mutate(chosen); } };
  const trySample = async () => {
    const data = await (await ask("/sample?format=csv")).blob();
    start(new File([data], "sample.csv"));
  };

  return (
    <>
      <Heading title="Check a file">Score many transactions at once. The file is read, scored and forgotten.</Heading>
      <div
        onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); start(e.dataTransfer.files[0]); }}
        className={`rounded-2xl border-2 border-dashed p-8 text-center transition sm:p-12 ${over ? "border-accent bg-hover" : "border-line"}`}
      >
        <p className="text-lg font-medium">{check.isPending ? `Scoring ${file?.name}…` : "Drop a CSV, JSON or Excel file here"}</p>
        <p className="mt-1 text-sm text-muted">Up to 5,000 transactions and 5 MB</p>
        <div className="mt-5 flex flex-wrap justify-center gap-2">
          <Button primary disabled={check.isPending} onClick={() => picker.current?.click()}>Choose a file</Button>
          <Button disabled={check.isPending} onClick={trySample}>Use the sample</Button>
        </div>
        <input
          ref={picker} type="file" accept=".csv,.json,.xlsx" className="hidden" aria-label="File to check"
          onChange={(e) => { start(e.target.files?.[0]); e.target.value = ""; }}
        />
      </div>

      <details className="mt-4 text-sm">
        <summary className="text-accent">What should the file contain?</summary>
        <div className="mt-3 max-w-2xl space-y-3">
          <p>One transaction per row, with these columns. Rows from the same card build up its history, so include earlier purchases too.</p>
          <table className="w-full"><tbody>
            {[["time", "2013-07-15 22:00:00, in UTC"], ["category", "A purchase type the model knows, such as grocery_pos"], ["amount", "899.00"], ["card", "Optional. Any text that is the same for the same card. It is hashed at once and never shown."]].map(([name, text]) => (
              <tr key={name} className="border-t border-line align-top"><th scope="row" className="py-2 pr-6 text-left font-medium">{name}</th><td className="py-2 text-muted">{text}</td></tr>
            ))}
          </tbody></table>
          <p>Download the sample: {Object.entries(FORMATS).map(([f, name]) => <a key={f} href={`/api/sample?format=${f}`} download className="mr-3 text-accent hover:underline">{name}</a>)}</p>
        </div>
      </details>

      <div className="mt-8" aria-live="polite">
        {check.error && <Problem error={check.error} />}
        {check.data && file && <Results key={check.submittedAt} data={check.data} file={file} />}
      </div>
    </>
  );
}

function Results({ data, file }: { data: Checked; file: File }) {
  const flagged = data.rows.filter((r) => r.flagged);
  const [show, setShow] = useState<"flagged" | "all">(flagged.length ? "flagged" : "all");
  const [limit, setLimit] = useState(STEP);
  const categories = useCategories();
  const rows = show === "flagged" ? flagged : data.rows;
  const save = useMutation({
    mutationFn: async (format: Format) => {
      const reply = await ask(`/check?format=${formatOf(file)}&save_as=${format}`, { method: "POST", body: file });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(await reply.blob());
      link.download = `scored.${format}`;
      link.click();
      URL.revokeObjectURL(link.href);
    },
  });
  const isNew = flagged.some((r) => r.first_on_card);
  return (
    <section className="enter">
      <h2 className="text-xl font-semibold tracking-tight">{count(flagged.length)} of {count(data.rows.length)} transactions flagged</h2>
      <p className="mt-1 text-sm text-muted">{file.name}</p>
      {isNew && <p className="mt-3 max-w-2xl text-sm">Some flagged rows are the first on their card. The model has no history for those, so treat their scores with care.</p>}
      {data.problems.length > 0 && (
        <details className="panel mt-4 p-4 text-sm" open>
          <summary className="font-medium text-danger">{count(data.problems.length)} rows could not be scored</summary>
          <ul className="mt-2 max-h-48 overflow-y-auto">{data.problems.map((p) => <li key={p.row}>Row {p.row}: {p.problem}</li>)}</ul>
        </details>
      )}
      {data.rows.length > 0 && (
        <>
          <div className="my-4 flex flex-wrap items-center justify-between gap-3">
            <Tabs label="Show" value={show} onChange={(v) => { setShow(v); setLimit(STEP); }} options={[["flagged", "Flagged"], ["all", "All"]]} />
            <p className="flex items-center gap-3 text-sm text-muted">Download results
              {Object.entries(FORMATS).map(([f, name]) => <button key={f} type="button" disabled={save.isPending} className="text-accent hover:underline" onClick={() => save.mutate(f as Format)}>{name}</button>)}
            </p>
          </div>
          {save.error && <Problem error={save.error} />}
          <div className="panel overflow-x-auto">
            <table className="w-full min-w-2xl text-sm">
              <thead className="text-left text-muted"><tr>{["Row", "Result", "Score", "Amount", "Type", "Time", "Main reasons"].map((h) => <th key={h} className="px-4 py-3 font-normal">{h}</th>)}</tr></thead>
              <tbody>
                {rows.slice(0, limit).map((r) => (
                  <tr key={r.row} className="border-t border-line align-top">
                    <td className="px-4 py-3 text-muted tabular-nums">{r.row}</td>
                    <td className="px-4 py-3 whitespace-nowrap"><Flag flagged={r.flagged} /></td>
                    <td className="px-4 py-3 whitespace-nowrap tabular-nums">{percent(r.score)}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{money(r.amount)}</td>
                    <td className="px-4 py-3">{categories.name(r.category)}</td>
                    <td className="px-4 py-3 whitespace-nowrap">{when(r.time)}</td>
                    <td className="px-4 py-3 text-muted">{r.reasons.map((text) => <span key={text} className="block">{text}</span>)}</td>
                  </tr>
                ))}
                {!rows.length && <tr><td colSpan={7} className="p-8 text-center text-muted">Nothing was flagged.</td></tr>}
              </tbody>
            </table>
          </div>
          {rows.length > limit && <Button className="mt-4" onClick={() => setLimit(limit + STEP)}>Show more ({count(rows.length - limit)} left)</Button>}
        </>
      )}
    </section>
  );
}
