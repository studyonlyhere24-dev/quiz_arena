from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_teacher
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.user import User
from app.schemas.quiz import QuizCreateIn, QuizOut, QuizUpdateIn
from app.services.quiz_service import QuizService

router = APIRouter(prefix="/api/quizzes", tags=["Quizzes"])


@router.get("", response_model=list[QuizOut])
def list_quizzes(
    lang: Literal["fr", "en"] | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[QuizOut]:
    return QuizService(db).list_quizzes(current_user, lang=lang)


@router.get("/{quiz_id}", response_model=QuizOut)
def get_quiz(
    quiz_id: int,
    lang: Literal["fr", "en"] | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> QuizOut:
    return QuizService(db).get_quiz(quiz_id, current_user, lang=lang)


@router.post("", response_model=QuizOut, status_code=status.HTTP_201_CREATED)
def create_quiz(
    payload: QuizCreateIn,
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
) -> QuizOut:
    return QuizService(db).create_quiz(payload, teacher)


@router.patch("/{quiz_id}", response_model=QuizOut)
def update_quiz(
    quiz_id: int,
    payload: QuizUpdateIn,
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
) -> QuizOut:
    return QuizService(db).update_quiz(quiz_id, payload, teacher)


@router.post("/{quiz_id}/duplicate", response_model=QuizOut, status_code=status.HTTP_201_CREATED)
def duplicate_quiz(
    quiz_id: int,
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
) -> QuizOut:
    return QuizService(db).duplicate_quiz(quiz_id, teacher)


@router.post("/{quiz_id}/publish", response_model=QuizOut)
def publish_quiz(
    quiz_id: int,
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
) -> QuizOut:
    return QuizService(db).publish_quiz(quiz_id, teacher)


@router.delete("/{quiz_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_quiz(
    quiz_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    teacher: User = Depends(require_teacher),
) -> Response:
    QuizService(db, settings).delete_quiz(quiz_id, teacher)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
