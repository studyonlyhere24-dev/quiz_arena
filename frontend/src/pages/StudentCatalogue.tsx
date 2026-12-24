import poupee from "../assets/poupee.jpg";

const quizzes = [
  { id: 1, title: "Python : les bases", duration: 10, status: "Non commencé" },
  { id: 2, title: "Bases de données", duration: 15, status: "En cours" },
  { id: 3, title: "Génie logiciel", duration: 20, status: "Terminé" },
];

const statusColors: Record<string, string> = {
  "Non commencé": "text-night",
  "En cours": "text-lacquer",
  Terminé: "text-pine",
};

export default function StudentCatalogue() {
  return (
    <main className="mx-auto max-w-5xl p-4 sm:p-8">
      <img src={poupee} alt="Poupée russe" className="mb-4 w-32 rounded-3xl" />
      <h1 className="font-serif text-3xl font-bold sm:text-5xl">Catalogue des quiz</h1>
      <p className="mt-3 mb-8 text-muted">Choisissez une épreuve et ouvrez l’écrin.</p>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {quizzes.map((quiz) => (
          <article key={quiz.id} className="rounded-2xl border border-line bg-surface p-5">
            <h2 className="font-serif text-xl font-medium">{quiz.title}</h2>
            <p className="mt-2 text-sm text-muted">Durée : {quiz.duration} min</p>
            <p className={`mt-4 text-sm font-semibold ${statusColors[quiz.status]}`}>
              {quiz.status}
            </p>
          </article>
        ))}
      </div>
    </main>
  );
}