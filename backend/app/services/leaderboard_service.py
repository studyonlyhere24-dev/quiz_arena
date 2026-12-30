from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.quiz import QuizLanguage, QuizStatus
from app.models.user import User, UserRole
from app.repositories.attempt_repository import AttemptRepository
from app.repositories.quiz_repository import QuizRepository
from app.schemas.leaderboard import (
    LeaderboardEntryOut,
    LeaderboardResponseOut,
    LeaderboardStatsOut,
)
from app.services.bilingual import normalize_lang_code
from app.services.scoring import (
    RankableAttempt,
    compute_leaderboard_stats,
    ensure_utc,
    rank_entries,
)


class LeaderboardService:
    """Isolated per-quiz ranking and aggregate statistics computation."""

    def __init__(self, db: Session) -> None:
        self.quizzes = QuizRepository(db)
        self.attempts = AttemptRepository(db)

    def get_leaderboard(self, quiz_id: int, user: User) -> LeaderboardResponseOut:
        quiz = self.quizzes.get_by_id(quiz_id)
        if quiz is None:
            raise NotFoundError("Quiz introuvable.")
        if user.role == UserRole.STUDENT and quiz.status != QuizStatus.PUBLISHED:
            raise ForbiddenError("Ce classement n’est pas encore publié.")
        if user.role == UserRole.TEACHER and quiz.created_by != user.id:
            raise ForbiddenError("Accès interdit au classement de ce quiz.")

        finished_attempts = self.attempts.list_finished_by_quiz(quiz_id)
        rankable = [
            RankableAttempt(
                student_id=attempt.student_id,
                student_name=attempt.student.name if attempt.student else "Étudiant",
                score=attempt.score,
                correct_count=attempt.correct_count,
                wrong_count=attempt.wrong_count,
                empty_count=attempt.empty_count,
                elapsed_seconds=attempt.elapsed_seconds,
                submitted_at=ensure_utc(attempt.submitted_at or attempt.started_at),
                difficulty_results=[
                    (
                        item.question.difficulty.value,
                        item.selected_index == item.question.correct_index,
                    )
                    for item in attempt.items
                ],
                language_used=normalize_lang_code(
                    getattr(attempt, "language_used", quiz.exam_language),
                    default=normalize_lang_code(quiz.exam_language),
                ),
            )
            for attempt in finished_attempts
        ]

        stats = compute_leaderboard_stats(rankable)
        ranked = rank_entries(rankable)

        return LeaderboardResponseOut(
            quiz_id=quiz.id,
            quiz_title=quiz.title,
            stats=LeaderboardStatsOut(
                average=stats.average,
                median=stats.median,
                max_score=stats.max_score,
                min_score=stats.min_score,
                success_by_difficulty=stats.success_by_difficulty,
            ),
            entries=[
                LeaderboardEntryOut(
                    rank=entry.rank,
                    student_id=entry.student_id,
                    student_name=entry.student_name,
                    language_used=QuizLanguage(normalize_lang_code(entry.language_used)),
                    score=entry.score,
                    correct_count=entry.correct_count,
                    wrong_count=entry.wrong_count,
                    empty_count=entry.empty_count,
                    elapsed_seconds=entry.elapsed_seconds,
                    submitted_at=ensure_utc(entry.submitted_at),
                )
                for entry in ranked
            ],
        )
