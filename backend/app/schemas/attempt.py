from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.attempt import AttemptStatus
from app.models.question import Difficulty
from app.models.quiz import QuizKind, QuizLanguage
from app.schemas.question import QuestionOptionOut


class ExamQuestionOut(BaseModel):
    """Anti-cheat sealed question payload sent while an attempt is active.

    Structurally omits ``correct_index`` and ``explanation`` (in both FR and EN)
    so answers can never leak before server-side finalization.
    """

    model_config = ConfigDict(extra="forbid")

    id: int
    prompt: str
    prompt_fr: str | None = None
    prompt_en: str | None = None
    code_snippet: str | None = None
    audio_url: str | None = None
    audio_label: str | None = None
    audio_max_plays: int | None = None
    audio_plays_used: int = 0
    category: str
    difficulty: Difficulty
    options: list[QuestionOptionOut]
    options_fr: list[QuestionOptionOut] | None = None
    options_en: list[QuestionOptionOut] | None = None
    selected_index: int | None = None


class AttemptSessionOut(BaseModel):
    """Active or inspected attempt state without disclosing answer keys."""

    model_config = ConfigDict(extra="forbid")

    id: int
    quiz_id: int
    quiz_title: str
    quiz_title_fr: str | None = None
    quiz_title_en: str | None = None
    quiz_kind: QuizKind
    exam_language: QuizLanguage
    language_used: QuizLanguage = QuizLanguage.FR
    allow_student_language_choice: bool
    status: AttemptStatus
    started_at: datetime
    deadline_at: datetime
    duration_seconds: int
    questions: list[ExamQuestionOut]


class DraftAnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: int = Field(ge=1)
    # 1-based index matching frontend contract (ResultPage / TeacherCopyPage / scoring.ts).
    # Upper bound (<= len(question.options)) is validated in AttemptService.save_draft_answer.
    selected_index: int | None = Field(default=None, ge=1)


class AudioPlayOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plays_used: int
    max_plays: int | None = None
    remaining: int | None = None


class CorrectionItemOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: int
    prompt: str
    prompt_fr: str | None = None
    prompt_en: str | None = None
    audio_url: str | None = None
    audio_label: str | None = None
    audio_max_plays: int | None = None
    difficulty: Difficulty
    options: list[QuestionOptionOut]
    options_fr: list[QuestionOptionOut] | None = None
    options_en: list[QuestionOptionOut] | None = None
    selected_index: int | None
    correct_index: int
    points_earned: float
    explanation: str | None = None
    explanation_fr: str | None = None
    explanation_en: str | None = None


class AttemptResultOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    quiz_id: int
    quiz_title: str
    quiz_title_fr: str | None = None
    quiz_title_en: str | None = None
    quiz_kind: QuizKind
    scheduled_date: str | None = None
    exam_language: QuizLanguage = QuizLanguage.FR
    language_used: QuizLanguage = QuizLanguage.FR
    allow_student_language_choice: bool = False
    student_name: str
    status: AttemptStatus
    started_at: datetime
    submitted_at: datetime | None
    elapsed_seconds: int
    score: float
    correct_count: int
    wrong_count: int
    empty_count: int
    points_correct: float
    points_wrong: float
    points_empty: float
    corrections: list[CorrectionItemOut]
