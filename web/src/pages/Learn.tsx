import { Heading } from "../ui";

const STEPS = [
  ["Watch", "Each transaction is read the moment it arrives."],
  ["Remember", "The system knows how the card was used before: how often, how much, and how recently."],
  ["Score", "A model compares the purchase with that history and gives a fraud score."],
  ["Explain", "If the score is high enough, the main reasons are saved with it."],
  ["Decide", "A person looks at the alert and marks it as fraud or not."],
];
const TERMS = [
  ["What is a fraud score?", "The model's estimate that a transaction is fraud, from 0 to 100%. It was learned from past examples in simulated data. It is an estimate, never a certainty."],
  ["Why is something with a 10% score flagged?", "Because missing a fraud usually costs more than checking a genuine purchase. The flagging point was set by comparing those two costs, and it came out low."],
  ["Does flagged mean fraud?", "No. It means the transaction is worth a look. Many flagged transactions are genuine."],
  ["What do the red and blue bars mean?", "Red bars raised the score and blue bars lowered it. Longer bars mattered more. They show what the model reacted to, not what caused a fraud."],
  ["What are recall and precision?", "Recall is the share of all fraud that gets flagged. Precision is the share of flagged transactions that really are fraud. Flagging more raises recall but usually lowers precision."],
  ["Why not just report accuracy?", "Fraud is rare. A system that calls everything genuine is right over 99% of the time and catches nothing."],
  ["What is drift?", "Shoppers, prices and fraudsters change. When new data stops looking like the data the model learned from, that is drift, and the scores may become less reliable."],
  ["Is any of this real?", "No. The transactions come from a public simulated dataset, and the examples on Try it are made up. The software and the model are real."],
];

export default function Learn() {
  return (
    <>
      <Heading title="Learn">The ideas behind this system in a few minutes. No background needed.</Heading>
      <ol className="mb-12 grid gap-6 border-y border-line py-8 sm:grid-cols-2 lg:grid-cols-5">
        {STEPS.map(([name, text], i) => (
          <li key={name}>
            <p className="text-sm text-muted tabular-nums">{i + 1}</p>
            <p className="mt-1 font-medium">{name}</p>
            <p className="mt-1 text-sm text-muted">{text}</p>
          </li>
        ))}
      </ol>
      <h2 className="mb-2 text-xl font-semibold tracking-tight">Common questions</h2>
      <div className="max-w-3xl divide-y divide-line">
        {TERMS.map(([question, answer], i) => (
          <details key={question} open={i === 0} className="group py-4">
            <summary className="flex list-none justify-between gap-4 font-medium [&::-webkit-details-marker]:hidden">
              {question}<span aria-hidden className="text-muted transition group-open:rotate-45">+</span>
            </summary>
            <p className="mt-2 text-muted">{answer}</p>
          </details>
        ))}
      </div>
      <p className="mt-8"><a href="#/try" className="font-medium text-accent hover:underline">Now try an example →</a></p>
    </>
  );
}
