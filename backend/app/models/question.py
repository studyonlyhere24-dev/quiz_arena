from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.quiz import Quiz


class Difficulty(str, Enum):
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (
        CheckConstraint(
            "correct_index >= 1 AND correct_index <= 4", name="ck_questions_correct_idx"
        ),
        Index("ix_questions_quiz_difficulty", "quiz_id", "difficulty"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    quiz_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("quizzes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_fr: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    code_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(100), nullable=False, default="Général")
    difficulty: Mapped[Difficulty] = mapped_column(
        SqlEnum(Difficulty, name="question_difficulty", native_enum=False, length=20),
        nullable=False,
        index=True,
    )
    options: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    options_fr: Mapped[list[dict[str, object]] | None] = mapped_column(JSON, nullable=True)
    options_en: Mapped[list[dict[str, object]] | None] = mapped_column(JSON, nullable=True)
    correct_index: Mapped[int] = mapped_column(Integer, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation_fr: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    audio_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    audio_public_id: Mapped[str | None] = mapped_column(String(500), nullable=True)
    audio_label: Mapped[str | None] = mapped_column(String(160), nullable=True)
    audio_max_plays: Mapped[int | None] = mapped_column(Integer, nullable=True)

    quiz: Mapped["Quiz"] = relationship(back_populates="questions")
