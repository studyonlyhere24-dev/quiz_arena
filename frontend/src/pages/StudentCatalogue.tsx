const quizzes = [
  { id: 1, title: "Python : les bases", duration: 10, status: "Non commencé" },
  { id: 2, title: "Bases de données", duration: 15, status: "En cours" },
  { id: 3, title: "Génie logiciel", duration: 20, status: "Terminé" },
];

export default function StudentCatalogue() {
  return (
    <main style={{ padding: 24 }}>
      <h1>Catalogue des quiz</h1>
      {quizzes.map((quiz) => (
        <div
          key={quiz.id}
          style={{ border: "1px solid #ccc", borderRadius: 8, padding: 16, marginBottom: 12 }}
        >
          <h2>{quiz.title}</h2>
          <p>Durée : {quiz.duration} min</p>
          <p>Statut : {quiz.status}</p>
        </div>
      ))}
    </main>
  );
}