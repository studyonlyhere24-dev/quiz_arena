from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_student, require_teacher
from app.core.database import get_db
from app.models.user import User
from app.schemas.attempt import AttemptResultOut, AttemptSessionOut, AudioPlayOut, DraftAnswerIn
from app.services.attempt_service import AttemptService

router = APIRouter(tags=["Attempts"])


@router.post(
    "/api/quizzes/{quiz_id}/attempts",
    response_model=AttemptSessionOut,
    status_code=status.HTTP_201_CREATED,
)
def start_attempt(
    quiz_id: int,
    response: Response,
    lang: Literal["fr", "en"] | None = Query(default=None),
    db: Session = Depends(get_db),
    student: User = Depends(require_student),
) -> AttemptSessionOut:
    session_out, created = AttemptService(db).start_or_resume(quiz_id, student, lang=lang)
    if not created:
        response.status_code = status.HTTP_200_OK
    return session_out


@router.get("/api/attempts/me", response_model=list[AttemptResultOut])
def my_attempts(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[AttemptResultOut]:
    return AttemptService(db).list_my_history(current_user)


@router.get("/api/attempts/{attempt_id}", response_model=AttemptSessionOut)
def get_attempt(
    attempt_id: int,
    lang: Literal["fr", "en"] | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttemptSessionOut:
    return AttemptService(db).get_attempt(attempt_id, current_user, lang=lang)


@router.put("/api/attempts/{attempt_id}/answers", status_code=status.HTTP_204_NO_CONTENT)
def save_draft_answer(
    attempt_id: int,
    payload: DraftAnswerIn,
    db: Session = Depends(get_db),
    student: User = Depends(require_student),
) -> Response:
    AttemptService(db).save_draft_answer(attempt_id, payload, student)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/attempts/{attempt_id}/questions/{question_id}/audio-play",
    response_model=AudioPlayOut,
)
def record_audio_play(
    attempt_id: int,
    question_id: int,
    db: Session = Depends(get_db),
    student: User = Depends(require_student),
) -> AudioPlayOut:
    return AttemptService(db).record_audio_play(attempt_id, question_id, student)


@router.post("/api/attempts/{attempt_id}/submit", response_model=AttemptResultOut)
def submit_attempt(
    attempt_id: int,
    db: Session = Depends(get_db),
    student: User = Depends(require_student),
) -> AttemptResultOut:
    return AttemptService(db).submit_attempt(attempt_id, student)


@router.get("/api/attempts/{attempt_id}/result", response_model=AttemptResultOut)
def get_attempt_result(
    attempt_id: int,
    lang: Literal["fr", "en"] | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttemptResultOut:
    return AttemptService(db).get_result(attempt_id, current_user, lang=lang)


@router.get("/api/quizzes/{quiz_id}/attempts", response_model=list[AttemptResultOut])
def quiz_attempts(
    quiz_id: int,
    include_in_progress: bool = Query(default=False),
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
) -> list[AttemptResultOut]:
    return AttemptService(db).list_quiz_attempts(
        quiz_id, teacher, include_in_progress=include_in_progress
    )


@router.get("/api/teacher/attempts", response_model=list[AttemptResultOut])
def teacher_attempts(
    kind: Literal["OFFICIAL", "DAILY", "ALL"] = Query(default="ALL"),
    include_in_progress: bool = Query(default=False),
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
) -> list[AttemptResultOut]:
    return AttemptService(db).list_teacher_attempts(
        teacher, kind=kind, include_in_progress=include_in_progress
    )
