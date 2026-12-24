import { useState } from "react";
import StudentCatalogue from "./pages/StudentCatalogue";
import StudentLeaderboard from "./pages/StudentLeaderboard";
import StudentProfile from "./pages/StudentProfile";
import StudentExam from "./pages/StudentExam";
const pages = [
  { id: "catalogue", label: "Catalogue" },
  { id: "classement", label: "Classement" },
    { id: "profil", label: "Profil" },
      { id: "quiz", label: "Quiz" },
];

export default function App() {
  const [page, setPage] = useState("catalogue");

  return (
    <>
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 p-4">
          <span className="font-serif text-xl font-bold">QuizArena</span>
          <nav className="flex gap-2">
            {pages.map((item) => (
              <button
                key={item.id}
                onClick={() => setPage(item.id)}
                className={`cursor-pointer rounded-full px-4 py-2 text-sm font-semibold ${
                  page === item.id ? "bg-night text-surface" : "text-muted hover:bg-subtle"
                }`}
              >
                {item.label}
              </button>
            ))}
          </nav>
        </div>
      </header>
      {page === "catalogue" && <StudentCatalogue />}
      {page === "classement" && <StudentLeaderboard />}
      {page === "profil" && <StudentProfile />}
      {page === "quiz" && <StudentExam />}
    </>
  );
}