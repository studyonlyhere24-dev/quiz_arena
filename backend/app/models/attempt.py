from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    UniqueConstraint,
    text,
)
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.quiz import QuizLanguage

if TYPE_CHECKING:
    from app.models.question import Question
    from app.models.quiz import Quiz
    from app.models.user import User


class AttemptStatus(str, Enum):
    IN_PROGRESS = "IN_PROGRESS"
    SUBMITTED = "SUBMITTED"
    EXPIRED = "EXPIRED"


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (
        CheckConstraint("elapsed_seconds >= 0", name="ck_attempts_elapsed_nonneg"),
        Index("ix_attempts_quiz_status_score", "quiz_id", "status", "score"),
        Index("ix_attempts_student_submitted", "student_id", "submitted_at"),
        Index("ix_attempts_quiz_student", "quiz_id", "student_id"),
        # Enforce at most one active IN_PROGRESS attempt per (quiz, student).
        Index(
            "uq_attempts_one_in_progress",
            "quiz_id",
            "student_id",
            unique=True,
            postgresql_where=text("status = 'IN_PROGRESS'"),
            sqlite_where=text("status = 'IN_PROGRESS'"),
        ),
        # Enforce at most one OFFICIAL attempt per (quiz, student) atomically in DB.
        Index(
            "uq_attempts_one_official",
            "quiz_id",
            "student_id",
            unique=True,
            postgresql_where=text("is_official = true"),
            sqlite_where=text("is_official = 1"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    quiz_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("quizzes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    is_official: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    status: Mapped[AttemptStatus] = mapped_column(
        SqlEnum(AttemptStatus, name="attempt_status", native_enum=False, length=20),
        nullable=False,
        default=AttemptStatus.IN_PROGRESS,
        index=True,
    )
    language_used: Mapped[QuizLanguage] = mapped_column(
        SqlEnum(QuizLanguage, name="quiz_language", native_enum=False, length=8),
        nullable=False,
        default=QuizLanguage.FR,
        server_default=text("'FR'"),
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    elapsed_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wrong_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    empty_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    quiz: Mapped["Quiz"] = relationship(back_populates="attempts")
    student: Mapped["User"] = relationship(back_populates="attempts")
    items: Mapped[list["AttemptItem"]] = relationship(
        back_populates="attempt",
        cascade="all, delete-orphan",
        order_by="AttemptItem.position",
    )


class AttemptItem(Base):
    """Normalized drawn question and student answer for an attempt."""

    __tablename__ = "attempt_items"
    __table_args__ = (
        UniqueConstraint("attempt_id", "question_id", name="uq_attempt_items_attempt_question"),
        CheckConstraint(
            "selected_index IS NULL OR selected_index >= 1",
            name="ck_attempt_items_selected_idx",
        ),
        Index("ix_attempt_items_attempt_position", "attempt_id", "position"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    attempt_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("attempts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("questions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    selected_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    points_earned: Mapped[float | None] = mapped_column(Float, nullable=True)
    audio_plays_used: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    attempt: Mapped["Attempt"] = relationship(back_populates="items")
    question: Mapped["Question"] = relationship()
