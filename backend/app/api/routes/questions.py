from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import require_teacher
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.user import User
from app.schemas.question import QuestionCreateIn, QuestionUpdateIn, TeacherQuestionOut
from app.services.quiz_service import QuizService

router = APIRouter(prefix="/api/quizzes/{quiz_id}/questions", tags=["Questions"])


@router.get("", response_model=list[TeacherQuestionOut])
def list_questions(
    quiz_id: int,
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
) -> list[TeacherQuestionOut]:
    return QuizService(db).list_questions(quiz_id, teacher)


@router.post("", response_model=TeacherQuestionOut, status_code=status.HTTP_201_CREATED)
def create_question(
    quiz_id: int,
    payload: QuestionCreateIn,
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
) -> TeacherQuestionOut:
    return QuizService(db).create_question(quiz_id, payload, teacher)


@router.patch("/{question_id}", response_model=TeacherQuestionOut)
def update_question(
    quiz_id: int,
    question_id: int,
    payload: QuestionUpdateIn,
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
) -> TeacherQuestionOut:
    return QuizService(db).update_question(quiz_id, question_id, payload, teacher)


@router.delete("/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_question(
    quiz_id: int,
    question_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    teacher: User = Depends(require_teacher),
) -> Response:
    QuizService(db, settings).delete_question(quiz_id, question_id, teacher)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
