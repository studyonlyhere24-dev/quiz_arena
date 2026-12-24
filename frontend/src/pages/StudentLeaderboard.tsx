const ranking = [
  { name: "Amine", score: 18 },
  { name: "Sara", score: 16 },
  { name: "Moi", score: 14 },
];

export default function StudentLeaderboard() {
  return (
    <main className="mx-auto max-w-2xl p-4 sm:p-8">
      <h1 className="mb-6 font-serif text-3xl font-bold">Classement : Python</h1>
      <ol className="overflow-hidden rounded-2xl border border-line bg-surface">
        {ranking.map((student, index) => (
          <li
            key={student.name}
            className={`flex items-center gap-4 border-b border-line p-4 last:border-0 ${
              student.name === "Moi" ? "bg-subtle" : ""
            }`}
          >
            <span className="w-6 font-serif text-xl font-bold text-gold">{index + 1}</span>
            <span className="flex-1 font-semibold">{student.name}</span>
            <span className="text-muted">{student.score} points</span>
          </li>
        ))}
      </ol>
    </main>
  );
}