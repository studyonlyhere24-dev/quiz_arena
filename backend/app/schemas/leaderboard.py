from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.question import Difficulty
from app.models.quiz import QuizLanguage


class LeaderboardEntryOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rank: int
    student_id: int
    student_name: str
    language_used: QuizLanguage = QuizLanguage.FR
    score: float
    correct_count: int
    wrong_count: int
    empty_count: int
    elapsed_seconds: int
    submitted_at: datetime


class LeaderboardStatsOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    average: float
    median: float
    max_score: float
    min_score: float
    success_by_difficulty: dict[Difficulty, float]


class LeaderboardResponseOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quiz_id: int
    quiz_title: str
    stats: LeaderboardStatsOut
    entries: list[LeaderboardEntryOut]
