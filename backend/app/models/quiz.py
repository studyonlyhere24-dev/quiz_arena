from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.attempt import Attempt
    from app.models.question import Question
    from app.models.user import User


class QuizStatus(str, Enum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class QuizKind(str, Enum):
    OFFICIAL = "OFFICIAL"
    DAILY = "DAILY"


class QuizLanguage(str, Enum):
    FR = "fr"
    EN = "en"


class Quiz(Base, TimestampMixin):
    __tablename__ = "quizzes"
    __table_args__ = (
        CheckConstraint("duration_seconds >= 60", name="ck_quizzes_duration_min"),
        CheckConstraint("network_margin_seconds >= 0", name="ck_quizzes_margin_nonneg"),
        CheckConstraint("quota_easy >= 0", name="ck_quizzes_quota_easy_nonneg"),
        CheckConstraint("quota_medium >= 0", name="ck_quizzes_quota_medium_nonneg"),
        CheckConstraint("quota_hard >= 0", name="ck_quizzes_quota_hard_nonneg"),
        Index("ix_quizzes_status_kind", "status", "quiz_kind"),
        Index("ix_quizzes_author_created", "created_by", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    title_fr: Mapped[str | None] = mapped_column(String(200), nullable=True)
    title_en: Mapped[str | None] = mapped_column(String(200), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    description_fr: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(
        String(100), nullable=False, default="Général", index=True
    )
    status: Mapped[QuizStatus] = mapped_column(
        SqlEnum(QuizStatus, name="quiz_status", native_enum=False, length=20),
        nullable=False,
        default=QuizStatus.DRAFT,
        index=True,
    )
    quiz_kind: Mapped[QuizKind] = mapped_column(
        SqlEnum(QuizKind, name="quiz_kind", native_enum=False, length=20),
        nullable=False,
        default=QuizKind.OFFICIAL,
        index=True,
    )
    scheduled_date: Mapped[str | None] = mapped_column(String(10), nullable=True, index=True)
    exam_language: Mapped[QuizLanguage] = mapped_column(
        SqlEnum(QuizLanguage, name="quiz_language", native_enum=False, length=8),
        nullable=False,
        default=QuizLanguage.FR,
    )
    allow_student_language_choice: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=600)
    network_margin_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    points_correct: Mapped[float] = mapped_column(Float, nullable=False, default=2.0)
    points_wrong: Mapped[float] = mapped_column(Float, nullable=False, default=-0.5)
    points_empty: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    quota_easy: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    quota_medium: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    quota_hard: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    author: Mapped["User"] = relationship(back_populates="created_quizzes")
    questions: Mapped[list["Question"]] = relationship(
        back_populates="quiz",
        cascade="all, delete-orphan",
        order_by="Question.id",
    )
    attempts: Mapped[list["Attempt"]] = relationship(
        back_populates="quiz",
        passive_deletes=True,
    )
