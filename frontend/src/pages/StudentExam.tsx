import { useEffect, useState } from "react";

const questions = [
  { id: 1, text: "Quel mot-clé crée une fonction en Python ?", options: ["func", "def", "function", "lambda"] },
  { id: 2, text: "Quel type est immuable ?", options: ["list", "dict", "tuple", "set"] },
];

export default function StudentExam() {
  const [timeLeft, setTimeLeft] = useState(60);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [submitted, setSubmitted] = useState(false);
  const finished = submitted || timeLeft === 0;

  useEffect(() => {
    if (finished) return;
    const timer = setTimeout(() => setTimeLeft(timeLeft - 1), 1000);
    return () => clearTimeout(timer);
  }, [timeLeft, finished]);

  if (finished) {
    return (
      <main className="mx-auto max-w-2xl p-4 sm:p-8">
        <h1 className="mb-4 font-serif text-3xl font-bold">Résultat</h1>
        <p className="mb-4 text-muted">La note sera calculée par le serveur.</p>
        {questions.map((q) => (
          <p key={q.id} className="mb-2">{q.text} : {answers[q.id] ?? "sans réponse"}</p>
        ))}
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-2xl p-4 sm:p-8">
      <p className="mb-4 font-serif text-2xl font-bold text-lacquer">{timeLeft} s</p>
      {questions.map((q) => (
        <fieldset key={q.id} className="mb-4 rounded-2xl border border-line bg-surface p-4">
          <legend className="font-semibold">{q.text}</legend>
          {q.options.map((option) => (
            <label key={option} className="mt-2 block">
              <input
                type="radio"
                name={`q${q.id}`}
                checked={answers[q.id] === option}
                onChange={() => setAnswers({ ...answers, [q.id]: option })}
              />{" "}
              {option}
            </label>
          ))}
        </fieldset>
      ))}
      <button onClick={() => setSubmitted(true)} className="rounded-full bg-night px-5 py-2 font-semibold text-surface">
        Soumettre
      </button>
    </main>
  );
}