const history = [
  { id: 1, title: "Génie logiciel", date: "20/12/2026", score: "16 / 20" },
  { id: 2, title: "Python : les bases", date: "18/12/2026", score: "14 / 20" },
];

export default function StudentProfile() {
  return (
    <main className="mx-auto max-w-2xl p-4 sm:p-8">
      <h1 className="mb-6 font-serif text-3xl font-bold">Mon profil</h1>
      <ul className="space-y-3">
        {history.map((item) => (
          <li key={item.id} className="flex justify-between rounded-2xl border border-line bg-surface p-4">
            <div>
              <p className="font-semibold">{item.title}</p>
              <p className="text-sm text-muted">{item.date}</p>
            </div>
            <span className="font-serif text-xl font-bold text-pine">{item.score}</span>
          </li>
        ))}
      </ul>
    </main>
  );
}