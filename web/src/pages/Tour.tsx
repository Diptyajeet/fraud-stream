import { useEffect, useRef, useState } from "react";
import { Button } from "../ui";

const STEPS = [
  ["Welcome to fraud-stream", "This system scores card purchases as they happen and explains the suspicious ones. All of its data is simulated, so explore freely."],
  ["Start with Try it", "Choose a ready-made purchase, then move the sliders. You will see the score change, and why."],
  ["Then open Alerts", "These are purchases the model flagged. Read the reasons and mark each one as fraud or not. You can always undo."],
  ["Have your own data?", "Check a file accepts CSV, JSON and Excel. A sample is ready if you want to see how it works."],
];

export default function Tour({ close }: { close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [step, setStep] = useState(0);
  // A native dialog keeps the keyboard inside it and closes with Escape.
  useEffect(() => { if (!dialog.current?.open) dialog.current?.showModal?.(); }, []);
  const last = step === STEPS.length - 1;
  return (
    <dialog ref={dialog} onClose={close} aria-labelledby="tour-title" className="m-auto w-[min(26rem,calc(100vw-2rem))] rounded-2xl border border-line bg-surface p-7 text-ink backdrop:bg-black/50">
      <p className="text-sm text-muted">{step + 1} of {STEPS.length}</p>
      <h2 id="tour-title" className="mt-2 text-2xl font-semibold tracking-tight">{STEPS[step][0]}</h2>
      <p className="mt-2 min-h-24 text-muted">{STEPS[step][1]}</p>
      <div className="mt-4 flex justify-between">
        <button type="button" className="text-sm text-muted hover:text-ink" onClick={close}>Skip</button>
        <span className="flex gap-2">
          {step > 0 && <Button onClick={() => setStep(step - 1)}>Back</Button>}
          <Button primary onClick={() => (last ? close() : setStep(step + 1))}>{last ? "Start" : "Next"}</Button>
        </span>
      </div>
    </dialog>
  );
}
