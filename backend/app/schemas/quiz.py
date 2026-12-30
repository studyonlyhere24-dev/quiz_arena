from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.quiz import QuizKind, QuizLanguage, QuizStatus


def _validate_iso_date(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    cleaned = value.strip()
    if len(cleaned) != 10:
        raise ValueError("Format de date invalide (attendu : YYYY-MM-DD).")
    datetime.strptime(cleaned, "%Y-%m-%d")
    return cleaned


class QuizCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="Nouveau quiz", max_length=200)
    title_fr: str | None = Field(default=None, max_length=200)
    title_en: str | None = Field(default=None, max_length=200)
    description: str = Field(default="", max_length=4000)
    description_fr: str | None = Field(default=None, max_length=4000)
    description_en: str | None = Field(default=None, max_length=4000)
    category: str = Field(default="Général", max_length=100)
    quiz_kind: QuizKind = QuizKind.OFFICIAL
    scheduled_date: str | None = None
    exam_language: QuizLanguage = QuizLanguage.FR
    allow_student_language_choice: bool = False
    duration_seconds: int | None = Field(default=None, ge=60, le=14400)
    network_margin_seconds: int = Field(default=15, ge=0, le=300)
    points_correct: float = Field(default=2.0, ge=0, le=100)
    points_wrong: float = Field(default=-0.5, ge=-100, le=0)
    points_empty: float = Field(default=0.0, ge=-100, le=100)
    quota_easy: int = Field(default=1, ge=0, le=100)
    quota_medium: int = Field(default=1, ge=0, le=100)
    quota_hard: int = Field(default=1, ge=0, le=100)

    @field_validator("scheduled_date")
    @classmethod
    def check_date(cls, value: str | None) -> str | None:
        return _validate_iso_date(value)

    @field_validator(
        "title",
        "title_fr",
        "title_en",
        "description",
        "description_fr",
        "description_en",
        "category",
        mode="before",
    )
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class QuizUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    title_fr: str | None = Field(default=None, max_length=200)
    title_en: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    description_fr: str | None = Field(default=None, max_length=4000)
    description_en: str | None = Field(default=None, max_length=4000)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    quiz_kind: QuizKind | None = None
    scheduled_date: str | None = None
    exam_language: QuizLanguage | None = None
    allow_student_language_choice: bool | None = None
    duration_seconds: int | None = Field(default=None, ge=60, le=14400)
    network_margin_seconds: int | None = Field(default=None, ge=0, le=300)
    points_correct: float | None = Field(default=None, ge=0, le=100)
    points_wrong: float | None = Field(default=None, ge=-100, le=0)
    points_empty: float | None = Field(default=None, ge=-100, le=100)
    quota_easy: int | None = Field(default=None, ge=0, le=100)
    quota_medium: int | None = Field(default=None, ge=0, le=100)
    quota_hard: int | None = Field(default=None, ge=0, le=100)

    @field_validator("scheduled_date")
    @classmethod
    def check_date(cls, value: str | None) -> str | None:
        return _validate_iso_date(value)

    @field_validator(
        "title",
        "title_fr",
        "title_en",
        "description",
        "description_fr",
        "description_en",
        "category",
        mode="before",
    )
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class QuizOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: int
    title: str
    title_fr: str | None = None
    title_en: str | None = None
    description: str
    description_fr: str | None = None
    description_en: str | None = None
    category: str
    status: QuizStatus
    quiz_kind: QuizKind
    scheduled_date: str | None
    exam_language: QuizLanguage
    allow_student_language_choice: bool
    duration_seconds: int
    network_margin_seconds: int
    points_correct: float
    points_wrong: float
    points_empty: float
    quota_easy: int
    quota_medium: int
    quota_hard: int
    created_by: int
    created_at: datetime
    question_count: int = 0
    attempt_count: int = 0
    locked: bool = False
    untranslated_question_count: int = 0
    publish_warnings: list[str] = Field(default_factory=list)
    user_attempt_id: int | None = None
    user_attempt_status: str | None = None
    user_attempt_count: int = 0
    user_latest_score: float | None = None
